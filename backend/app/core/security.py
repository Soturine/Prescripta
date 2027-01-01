import base64
import hashlib
import hmac
import struct
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
from cryptography.fernet import Fernet, InvalidToken
from jwt import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import settings

password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def digest(token: str) -> str:
    """Códigos sorteados são guardados assim: quem lê o banco não consegue usá-los."""

    return hashlib.sha256(token.encode()).hexdigest()


_ABSENT_USER_HASH = password_hash.hash(uuid4().hex)


def burn_password_check(password: str) -> None:
    password_hash.verify(password, _ABSENT_USER_HASH)


def create_access_token(
    subject: str,
    expires_delta: timedelta | None = None,
    *,
    session_version: int = 1,
    identity_version: int = 1,
) -> str:
    expires_at = datetime.now(UTC) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload: dict[str, Any] = {
        "sub": subject,
        "exp": expires_at,
        "iat": datetime.now(UTC),
        # Identificador da sessão: permite revogar este token no logout (PRE-05).
        "jti": uuid4().hex,
        # Aumentar o número encerra as sessões abertas antes: do vínculo (`sv`) ou da pessoa (`iv`).
        "sv": session_version,
        "iv": identity_version,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            # Tokens sem jti (emitidos antes da revogação) não podem ser revogados: falha fechada.
            options={"require": ["exp", "sub", "jti"]},
        )
    except InvalidTokenError as exc:
        raise ValueError("Token inválido.") from exc


def _sensitive_fernet() -> Fernet:
    digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_mfa_secret(secret: str) -> str:
    return _sensitive_fernet().encrypt(secret.encode("ascii")).decode("ascii")


def verify_totp(code: str | None, encrypted_secret: str | None) -> bool:
    return matching_totp_counter(code, encrypted_secret) is not None


def matching_totp_counter(code: str | None, encrypted_secret: str | None) -> int | None:
    """Janela de 30 s que gerou o código; permite recusar o mesmo código duas vezes."""

    # `\d` aceita algarismos de outros alfabetos, que `compare_digest` recusa com exceção.
    if not code or not code.isascii() or not encrypted_secret:
        return None
    try:
        secret = _sensitive_fernet().decrypt(encrypted_secret.encode("ascii")).decode("ascii")
        key = base64.b32decode(secret.upper(), casefold=True)
    except Exception:
        return None
    counter = int(time.time() // 30)
    for offset in (-1, 0, 1):
        digest = hmac.new(key, struct.pack(">Q", counter + offset), hashlib.sha1).digest()
        index = digest[-1] & 0x0F
        value = (struct.unpack(">I", digest[index : index + 4])[0] & 0x7FFFFFFF) % 1_000_000
        if hmac.compare_digest(f"{value:06d}", code):
            return counter + offset
    return None


def secret_fingerprint() -> str:
    """Diz se duas instalações usam a mesma chave, sem mostrar a chave."""

    return hmac.new(settings.secret_key.encode(), b"installation", hashlib.sha256).hexdigest()


def seal(text: str) -> str:
    """Cifra o que o navegador só transporta. A hora vai junto, para poder vencer."""

    return _sensitive_fernet().encrypt(text.encode()).decode("ascii")


def unseal(sealed: str, max_age_seconds: int | None) -> str:
    """Sem prazo só para segredo guardado aqui, nunca para o que foi e voltou pelo navegador."""

    try:
        return _sensitive_fernet().decrypt(sealed.encode(), ttl=max_age_seconds).decode()
    except InvalidToken as exc:
        raise ValueError("Conteúdo inválido ou vencido.") from exc
