"""Entrar com a conta que a pessoa já tem em outro lugar (OpenID Connect, código com PKCE).

O provedor só responde quem é a pessoa. Qual conta do Prescripta é dela foi ela mesma quem disse,
já dentro e com a senha. O e-mail que o provedor conhece não é pedido nem usado: bastaria criar lá
uma conta com o e-mail de outra pessoa para entrar na dela.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

import httpx
import jwt
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import digest, seal, unseal
from app.database.models import IdentityLoginModel, IdentityModel, UserModel
from app.database.tenancy import declare
from app.services.audit_service import AuditService
from app.services.outbound_http import SafeOutboundHTTPClient, SafeOutboundHTTPError
from app.services.safe_url import UnsafeOutboundURLError

STATE_SECONDS = 600
# Só assinatura com chave pública: com HS256 a chave que todos podem ler serviria para assinar.
_ALGORITHMS = {"RS256", "PS256", "ES256"}
_LOOPBACK = {"localhost", "127.0.0.1", "::1"}
_REMEMBER = 600
_known: dict[str, tuple[float, dict[str, Any]]] = {}


class ProviderProblem(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Trip:
    """O que precisa voltar igual. Vai cifrado num cookie que o navegador não lê."""

    purpose: str  # enter, link ou mfa
    state: str = ""
    nonce: str = ""
    verifier: str = ""
    user_id: int | None = None
    login: str = ""


def provider_name() -> str | None:
    """O nome que aparece no botão, ou `None` quando a instalação não usa provedor."""

    return (settings.oidc_name or "OpenID Connect") if settings.oidc_issuer else None


def forget_provider() -> None:
    _known.clear()


def redirect_uri() -> str:
    root = settings.public_url or settings.cors_origins[0]
    return f"{root.rstrip('/')}/connect/login"


def returning(
    cookie: str | None, purpose: str, state: str = "", user_id: int | None = None
) -> Trip:
    """A volta só vale no mesmo navegador, para o mesmo pedido e dentro do prazo."""

    refused = ProviderProblem("trip_invalid", "A entrada venceu ou começou em outra aba.")
    try:
        trip = Trip(**json.loads(unseal(cookie or "", STATE_SECONDS)))
    except (ValueError, TypeError):
        raise refused from None
    same = secrets.compare_digest(trip.state.encode(), state.encode())
    if not same or (trip.purpose, trip.user_id) != (purpose, user_id):
        raise refused
    return trip


def seal_trip(trip: Trip) -> str:
    return seal(json.dumps(asdict(trip)))


class IdentityProvider:
    def __init__(self) -> None:
        if not settings.oidc_issuer:
            raise ProviderProblem("provider_off", "Esta instalação não usa conta externa.")
        self.issuer = settings.oidc_issuer
        self.local = (urlsplit(self.issuer).hostname or "") in _LOOPBACK

    def start(self, purpose: str, user_id: int | None = None) -> tuple[str, Trip]:
        found = self._describe()
        trip = Trip(
            purpose=purpose,
            state=f"{purpose}.{secrets.token_urlsafe(32)}",
            nonce=secrets.token_urlsafe(32),
            verifier=secrets.token_urlsafe(64),
            user_id=user_id,
        )
        challenge = hashlib.sha256(trip.verifier.encode()).digest()
        query = {
            "response_type": "code",
            "client_id": settings.oidc_client_id,
            "redirect_uri": redirect_uri(),
            # Nem e-mail nem perfil: o que não é pedido não chega.
            "scope": "openid",
            "state": trip.state,
            "nonce": trip.nonce,
            "code_challenge": base64.urlsafe_b64encode(challenge).rstrip(b"=").decode(),
            "code_challenge_method": "S256",
        }
        address = found["authorization_endpoint"]
        return f"{address}{'&' if '?' in address else '?'}{urlencode(query)}", trip

    def finish(self, trip: Trip, code: str) -> str:
        """Quem o provedor diz que é, como hash: o identificador de fora não é guardado."""

        found = self._describe()
        address = found["token_endpoint"]
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri(),
            "client_id": settings.oidc_client_id,
            "code_verifier": trip.verifier,
        }
        headers = {}
        if settings.oidc_client_secret:
            ways = found.get("token_endpoint_auth_methods_supported") or ["client_secret_basic"]
            if "client_secret_basic" in ways:
                pair = f"{quote(settings.oidc_client_id)}:{quote(settings.oidc_client_secret)}"
                headers["Authorization"] = f"Basic {base64.b64encode(pair.encode()).decode()}"
            else:
                form["client_secret"] = settings.oidc_client_secret
        answer = self._json(
            "POST",
            address,
            form_body=form,
            headers=headers,
            credential_hosts={urlsplit(address).hostname or ""},
        )
        claims = self._verified(str(answer.get("id_token") or ""), found["jwks_uri"])
        nonce = str(claims.get("nonce") or "")
        audience = claims["aud"]
        by = claims.get("azp", settings.oidc_client_id if isinstance(audience, str) else None)
        if (
            not claims["sub"]
            or not secrets.compare_digest(nonce.encode(), trip.nonce.encode())
            or by != settings.oidc_client_id
        ):
            raise self._refused()
        return digest(json.dumps([self.issuer, claims["sub"]]))

    def _verified(self, token: str, keys_url: str) -> dict[str, Any]:
        try:
            header = jwt.get_unverified_header(token)
            algorithm = header.get("alg")
            if algorithm not in _ALGORITHMS:
                raise self._refused()
            key = self._key(keys_url, header.get("kid"))
            return jwt.decode(
                token,
                key=key,
                algorithms=[algorithm],
                audience=settings.oidc_client_id,
                issuer=self.issuer,
                leeway=60,
                options={"require": ["iss", "aud", "sub", "exp", "iat"]},
            )
        except (jwt.PyJWTError, TypeError, ValueError) as exc:
            if isinstance(exc, ProviderProblem):
                raise
            raise self._refused() from None

    def _key(self, url: str, kid: str | None) -> Any:
        # O provedor troca de chave sem avisar: a que falta é procurada mais uma vez.
        for fresh in (False, True):
            keys = [
                item
                for item in self._remembered(url, fresh=fresh).get("keys") or []
                if item.get("use", "sig") == "sig" and (kid is None or item.get("kid") == kid)
            ]
            if len(keys) == 1:
                return jwt.PyJWK(keys[0]).key
        raise self._refused()

    def _describe(self) -> dict[str, Any]:
        found = self._remembered(f"{self.issuer.rstrip('/')}/.well-known/openid-configuration")
        needed = [
            found.get(name) for name in ("authorization_endpoint", "token_endpoint", "jwks_uri")
        ]
        # O campo é opcional, e a Microsoft não o publica. O código vai com PKCE de todo jeito.
        pkce = found.get("code_challenge_methods_supported")
        if (
            found.get("issuer") != self.issuer
            or (pkce is not None and "S256" not in pkce)
            or not all(isinstance(item, str) and self._allowed(item) for item in needed)
        ):
            raise self._refused()
        return found

    def _allowed(self, address: str) -> bool:
        """Endereços em outro servidor são comuns, mas só com https. Os de rede interna, nunca."""

        parts, ours = urlsplit(address), urlsplit(self.issuer)
        if self.local:
            return (parts.scheme, parts.netloc) == (ours.scheme, ours.netloc)
        return parts.scheme == "https" and bool(parts.hostname)

    def _remembered(self, url: str, *, fresh: bool = False) -> dict[str, Any]:
        until, body = _known.get(url, (0.0, {}))
        if fresh or until < time.monotonic():
            body = self._json("GET", url)
            _known[url] = (time.monotonic() + _REMEMBER, body)
        return body

    def _json(self, method: str, url: str, **options: Any) -> dict[str, Any]:
        parts = urlsplit(url)
        http = SafeOutboundHTTPClient(
            environment=settings.environment,
            allowed_hosts=[parts.hostname or ""],
            allow_local_development=self.local,
            allowed_ports={parts.port} if parts.port else None,
        )
        try:
            answer = http.request(method, url, **options)
            answer.raise_for_status()
            body = answer.json()
        except (httpx.HTTPError, SafeOutboundHTTPError, UnsafeOutboundURLError, ValueError):
            # Sem o detalhe: a mensagem original pode repetir o código de acesso.
            raise self._refused() from None
        if not isinstance(body, dict):
            raise self._refused()
        return body

    @staticmethod
    def _refused() -> ProviderProblem:
        return ProviderProblem("provider_refused", "A conta externa não confirmou quem é você.")


class LinkedLogins:
    def __init__(self, db: Session) -> None:
        self.db = db

    def owner(self, login: str) -> IdentityModel:
        declare(self.db, token_sha256=login)
        found = self._by_login(login)
        if found is None:
            raise ProviderProblem(
                "login_not_linked",
                "Esta conta ainda não está ligada. Entre com a senha e ligue em Minha conta.",
            )
        declare(self.db, identity_id=found.identity_id, token_sha256=None)
        found.last_used_at = datetime.now(UTC)
        self.db.flush()
        return self.db.get_one(IdentityModel, found.identity_id)

    def of(self, user: UserModel) -> IdentityLoginModel | None:
        declare(self.db, identity_id=user.identity_id)
        return self.db.scalar(
            select(IdentityLoginModel).where(
                IdentityLoginModel.identity_id == user.identity_id,
                IdentityLoginModel.issuer == settings.oidc_issuer,
            )
        )

    def link(self, user: UserModel, login: str) -> None:
        taken = ProviderProblem("login_taken", "Esta conta externa já está ligada a outra pessoa.")
        declare(self.db, identity_id=user.identity_id, token_sha256=login)
        found = self._by_login(login)
        if found is not None and found.identity_id != user.identity_id:
            raise taken
        if found is None:
            self._forget(user)
            try:
                with self.db.begin_nested():
                    self.db.add(
                        IdentityLoginModel(
                            identity_id=user.identity_id,
                            issuer=settings.oidc_issuer,
                            login_sha256=login,
                        )
                    )
            except IntegrityError:
                raise taken from None
        declare(self.db, token_sha256=None)
        self._audit(user, "auth.provider_linked")

    def remove(self, user: UserModel) -> None:
        if self._forget(user):
            self._audit(user, "auth.provider_unlinked")

    def _forget(self, user: UserModel) -> bool:
        declare(self.db, identity_id=user.identity_id)
        found = self.db.execute(
            delete(IdentityLoginModel).where(IdentityLoginModel.identity_id == user.identity_id)
        )
        return bool(found.rowcount)

    def _by_login(self, login: str) -> IdentityLoginModel | None:
        return self.db.scalar(
            select(IdentityLoginModel).where(IdentityLoginModel.login_sha256 == login)
        )

    def _audit(self, user: UserModel, action: str) -> None:
        AuditService(self.db).record_action(
            user=user, action=action, resource_type="user", resource_id=str(user.id), details={}
        )
