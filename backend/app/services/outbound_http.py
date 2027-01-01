from __future__ import annotations

import http.client
import json
import socket
import ssl
import threading
import time
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.version import APP_VERSION
from app.services.safe_url import ResolvedOutboundTarget, resolve_outbound_url

MAX_OUTBOUND_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_OUTBOUND_REQUEST_BYTES = 1024 * 1024
MAX_OUTBOUND_TIMEOUT_SECONDS = 30
_SENSITIVE_HEADERS = {"authorization", "proxy-authorization", "x-api-key", "x-goog-api-key"}
_SENSITIVE_QUERY_KEYS = {"key", "api_key", "apikey", "access_token", "token"}


class SafeOutboundHTTPError(RuntimeError):
    pass


class OutboundRedirectBlocked(SafeOutboundHTTPError):
    pass


class OutboundResponseTooLarge(SafeOutboundHTTPError):
    pass


class OutboundCredentialScopeError(SafeOutboundHTTPError):
    pass


class SafeOutboundHTTPClient:
    """Cliente sem proxy/redirect e com conexão fixada no IP validado."""

    def __init__(
        self,
        *,
        environment: str,
        allowed_hosts: list[str],
        allow_local_development: bool = False,
        allowed_ports: set[int] | None = None,
        max_response_bytes: int = MAX_OUTBOUND_RESPONSE_BYTES,
    ) -> None:
        self.environment = environment
        self.allowed_hosts = list(allowed_hosts)
        self.allow_local_development = allow_local_development
        self.allowed_ports = allowed_ports
        self.max_response_bytes = max_response_bytes

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        content: bytes | None = None,
        form_body: Mapping[str, str] | None = None,
        params: Mapping[str, Any] | None = None,
        timeout_seconds: int | float = 10,
        credential_hosts: set[str] | None = None,
        status_only: bool = False,
    ) -> httpx.Response:
        """Com `status_only`, o prazo vale para a chamada inteira e o corpo nem é lido."""

        target = resolve_outbound_url(
            url,
            environment=self.environment,
            allowed_hosts=self.allowed_hosts,
            allow_local_development=self.allow_local_development,
            allowed_ports=self.allowed_ports,
        )
        normalized_headers = {str(key): str(value) for key, value in (headers or {}).items()}
        self._validate_credential_scope(
            target,
            normalized_headers,
            params or {},
            credential_hosts or set(),
        )
        timeout = max(1.0, min(float(timeout_seconds), MAX_OUTBOUND_TIMEOUT_SECONDS))
        response = self._send(
            method.upper(),
            target,
            headers=normalized_headers,
            json_body=json_body,
            content=content,
            form_body=form_body,
            params=params or {},
            timeout=timeout,
            status_only=status_only,
        )
        if 300 <= response.status_code < 400:
            raise OutboundRedirectBlocked("Redirect externo bloqueado pela política de saída.")
        if len(response.content) > self.max_response_bytes:
            raise OutboundResponseTooLarge("Resposta externa excede o limite permitido.")
        return response

    def _send(
        self,
        method: str,
        target: ResolvedOutboundTarget,
        *,
        headers: dict[str, str],
        json_body: dict[str, Any] | None,
        params: Mapping[str, Any],
        timeout: float,
        content: bytes | None = None,
        form_body: Mapping[str, str] | None = None,
        status_only: bool = False,
    ) -> httpx.Response:
        # `content` já vem pronto quando a assinatura vale para os bytes exatos.
        body = content
        if json_body is not None:
            body = json.dumps(json_body, ensure_ascii=False, separators=(",", ":")).encode(
                "utf-8"
            )
        if json_body is not None or content is not None:
            if len(body) > MAX_OUTBOUND_REQUEST_BYTES:
                raise SafeOutboundHTTPError("Payload externo excede o limite permitido.")
            headers.setdefault("Content-Type", "application/json")
        elif form_body is not None:
            body = urlencode(form_body).encode("ascii")
            headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
        headers.setdefault("Accept", "application/json")
        headers.setdefault("User-Agent", f"Prescripta/{APP_VERSION}")
        headers.setdefault("Connection", "close")
        rendered_host = f"[{target.host}]" if ":" in target.host else target.host
        default_port = 443 if target.scheme == "https" else 80
        headers["Host"] = (
            rendered_host
            if target.port == default_port
            else f"{rendered_host}:{target.port}"
        )
        request_target = target.path
        if params:
            request_target += "?" + urlencode(params, doseq=True)

        request = httpx.Request(method, target.url)
        last_error: Exception | None = None
        deadline = time.monotonic() + timeout
        for address in target.addresses:
            if status_only:
                timeout = max(0.001, deadline - time.monotonic())
            connection: http.client.HTTPConnection
            if target.scheme == "https":
                connection = _PinnedHTTPSConnection(
                    target.host,
                    address,
                    target.port,
                    timeout=timeout,
                )
            else:
                connection = _PinnedHTTPConnection(
                    target.host,
                    address,
                    target.port,
                    timeout=timeout,
                )
            limit = _TotalLimit(connection, timeout) if status_only else None
            try:
                connection.request(method, request_target, body=body, headers=headers)
                raw_response = connection.getresponse()
                if status_only:
                    return httpx.Response(raw_response.status, request=request)
                content_length = raw_response.getheader("Content-Length")
                if content_length and int(content_length) > self.max_response_bytes:
                    raise OutboundResponseTooLarge(
                        "Resposta externa excede o limite permitido."
                    )
                content = raw_response.read(self.max_response_bytes + 1)
                if len(content) > self.max_response_bytes:
                    raise OutboundResponseTooLarge(
                        "Resposta externa excede o limite permitido."
                    )
                return httpx.Response(
                    raw_response.status,
                    # Cabeçalho com acento chega em latin-1. Como texto, o httpx o recusaria.
                    headers=[
                        (name.encode("latin-1"), value.encode("latin-1"))
                        for name, value in raw_response.getheaders()
                    ],
                    content=content,
                    request=request,
                )
            except TimeoutError:
                last_error = httpx.TimeoutException(
                    "Tempo limite da chamada externa excedido.", request=request
                )
                break
            except OutboundResponseTooLarge:
                raise
            except (OSError, ssl.SSLError, http.client.HTTPException, ValueError):
                if limit is not None and limit.reached:
                    last_error = httpx.TimeoutException(
                        "Tempo limite da chamada externa excedido.", request=request
                    )
                    break
                last_error = httpx.ConnectError(
                    "Falha na conexão externa validada.", request=request
                )
            finally:
                if limit is not None:
                    limit.cancel()
                connection.close()
        if last_error is not None:
            raise last_error
        raise SafeOutboundHTTPError("Nenhum destino externo validado ficou disponível.")

    @staticmethod
    def _validate_credential_scope(
        target: ResolvedOutboundTarget,
        headers: Mapping[str, str],
        params: Mapping[str, Any],
        credential_hosts: set[str],
    ) -> None:
        has_sensitive_header = any(key.casefold() in _SENSITIVE_HEADERS for key in headers)
        has_sensitive_query = any(str(key).casefold() in _SENSITIVE_QUERY_KEYS for key in params)
        if not has_sensitive_header and not has_sensitive_query:
            return
        normalized_hosts = {host.casefold().rstrip(".") for host in credential_hosts}
        if target.host not in normalized_hosts:
            raise OutboundCredentialScopeError(
                "Credencial externa não pode ser enviada a este host."
            )


class _TotalLimit:
    """O prazo do socket recomeça a cada byte. Este corta a conexão na hora marcada."""

    def __init__(self, connection: http.client.HTTPConnection, seconds: float) -> None:
        self.reached = False
        self._connection = connection
        self._over = threading.Event()
        threading.Thread(target=self._watch, args=(seconds,), daemon=True).start()

    def _watch(self, seconds: float) -> None:
        # Na hora marcada a conexão pode ainda não existir. Insiste até a chamada acabar.
        while not self._over.wait(seconds):
            self.reached, seconds = True, 0.05
            opened = self._connection.sock
            if opened is not None:
                try:
                    socket.socket.shutdown(opened, socket.SHUT_RDWR)
                except OSError:
                    pass

    def cancel(self) -> None:
        self._over.set()


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(
        self,
        host: str,
        pinned_address: str,
        port: int,
        *,
        timeout: float,
    ) -> None:
        super().__init__(host, port=port, timeout=timeout)
        self._pinned_address = pinned_address

    def connect(self) -> None:
        self.sock = socket.create_connection(
            (self._pinned_address, self.port),
            self.timeout,
            self.source_address,
        )


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(
        self,
        host: str,
        pinned_address: str,
        port: int,
        *,
        timeout: float,
    ) -> None:
        super().__init__(
            host,
            port=port,
            timeout=timeout,
            context=ssl.create_default_context(),
        )
        self._pinned_address = pinned_address

    def connect(self) -> None:
        raw_socket = socket.create_connection(
            (self._pinned_address, self.port),
            self.timeout,
            self.source_address,
        )
        # Guardado antes do aperto de mão, para o prazo total alcançar também essa parte.
        self.sock = self._context.wrap_socket(
            raw_socket, server_hostname=self.host, do_handshake_on_connect=False
        )
        self.sock.do_handshake()
