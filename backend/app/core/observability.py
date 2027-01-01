from __future__ import annotations

import json
import logging
import re
from collections import Counter
from contextvars import ContextVar
from threading import Lock
from time import perf_counter
from uuid import uuid4

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id_context: ContextVar[str | None] = ContextVar("request_id", default=None)
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
# O cliente escolhe o método. Sem esta lista, cada invenção dele viraria um contador novo.
_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
_metrics_lock = Lock()
_requests: Counter[tuple[str, str, str]] = Counter()
_duration_ms: Counter[tuple[str, str]] = Counter()
_logger = logging.getLogger("prescripta.http")


def show_own_log() -> None:
    """Sem isto o registro próprio se perde: o Uvicorn só configura o dele.

    O dele traz o endereço inteiro, com o número do paciente. Por isso a imagem o desliga.
    """

    if not (_logger.hasHandlers() or _logger.isEnabledFor(logging.INFO)):
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        _logger.addHandler(handler)
        _logger.setLevel(logging.INFO)


class SafeObservabilityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        supplied = request.headers.get("x-request-id", "")
        request_id = supplied if _SAFE_REQUEST_ID.fullmatch(supplied) else str(uuid4())
        token = request_id_context.set(request_id)
        started = perf_counter()
        response: Response | None = None
        try:
            response = await call_next(request)
            return response
        finally:
            elapsed_ms = max(0, round((perf_counter() - started) * 1000))
            route = request.scope.get("route")
            route_label = getattr(route, "path", "unmatched")
            method = request.method if request.method in _METHODS else "other"
            status_code = response.status_code if response is not None else 500
            status_family = f"{status_code // 100}xx"
            with _metrics_lock:
                _requests[(method, route_label, status_family)] += 1
                _duration_ms[(method, route_label)] += elapsed_ms
            if response is not None:
                response.headers["X-Request-ID"] = request_id
            _logger.info(
                json.dumps(
                    {
                        "event": "http_request_complete",
                        "request_id": request_id,
                        "method": method,
                        "route": route_label,
                        "status_family": status_family,
                        "duration_ms": elapsed_ms,
                    },
                    separators=(",", ":"),
                )
            )
            request_id_context.reset(token)


class ReadableErrorMiddleware:
    """Responde ao erro inesperado por dentro do CORS, senão o navegador só vê "falha de rede".

    O erro segue adiante: o servidor continua a registrá-lo.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        started = False

        async def watch(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, watch)
        except Exception:
            if scope["type"] == "http" and not started:
                detail = {"code": "internal_error", "message": "Erro inesperado no servidor."}
                await JSONResponse({"detail": detail}, status_code=500)(scope, receive, send)
            raise


def metrics_snapshot() -> dict:
    with _metrics_lock:
        requests = [
            {"method": method, "route": route, "status": status, "count": count}
            for (method, route, status), count in sorted(_requests.items())
        ]
        durations = [
            {"method": method, "route": route, "total_ms": total}
            for (method, route), total in sorted(_duration_ms.items())
        ]
    return {
        "schema": "bounded-http-metrics-v1",
        "requests": requests,
        "durations": durations,
        "labels": ["method", "route_template", "status_family"],
        "tracing": "optional_not_configured",
    }


def prometheus_text(*, ready: bool) -> str:
    """As mesmas medidas no formato do Prometheus: rota modelo, nunca o endereço pedido."""

    lines = [
        "# HELP prescripta_ready Banco no ar e migrations aplicadas.",
        "# TYPE prescripta_ready gauge",
        f"prescripta_ready {int(ready)}",
        "# HELP prescripta_http_requests_total Pedidos respondidos.",
        "# TYPE prescripta_http_requests_total counter",
    ]
    with _metrics_lock:
        for (method, route, family), count in sorted(_requests.items()):
            labels = f'method="{method}",route="{route}",status="{family}"'
            lines.append(f"prescripta_http_requests_total{{{labels}}} {count}")
        lines += [
            "# HELP prescripta_http_duration_milliseconds_total Tempo somado das respostas.",
            "# TYPE prescripta_http_duration_milliseconds_total counter",
        ]
        for (method, route), total in sorted(_duration_ms.items()):
            labels = f'method="{method}",route="{route}"'
            lines.append(f"prescripta_http_duration_milliseconds_total{{{labels}}} {total}")
    return "\n".join(lines) + "\n"
