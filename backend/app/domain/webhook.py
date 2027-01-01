"""Aviso a outro sistema de que algo mudou. Diz onde olhar; o conteúdo só sai pela conexão."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from enum import StrEnum

from app.domain.connection import ConnectionScope

SECRET_PREFIX = "whsec_"
BACKOFF = tuple(
    timedelta(minutes=minutes) for minutes in (1, 5, 30, 2 * 60, 6 * 60, 12 * 60, 24 * 60)
)
# Depois disto o aviso perdeu o sentido: quem recebe já deve ter relido tudo.
KEEP_FOR = timedelta(days=7)
# O histórico serve para entender uma falha recente. Depois, só ocuparia espaço.
HISTORY_FOR = timedelta(days=30)


class WebhookEvent(StrEnum):
    PATIENT_CHANGED = "patient.changed"
    IMPORT_REVIEWED = "import.reviewed"
    TEST = "connection.test"


# O aviso só sai para quem pode ir buscar o que mudou.
SCOPE_FOR = {
    WebhookEvent.PATIENT_CHANGED: ConnectionScope.PATIENT,
    WebhookEvent.IMPORT_REVIEWED: ConnectionScope.IMPORT,
}


class DeliveryStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    # Não saiu de propósito: o motivo está em `problem`.
    DROPPED = "dropped"


def retry_after(attempts: int, now: datetime) -> datetime | None:
    """`None` quando não vale mais tentar."""

    return now + BACKOFF[attempts - 1] if attempts <= len(BACKOFF) else None


def new_secret() -> str:
    return SECRET_PREFIX + base64.b64encode(secrets.token_bytes(32)).decode("ascii")


def sign(secret: str, message_id: str, timestamp: int, body: bytes) -> str:
    """Assinatura v1 do Standard Webhooks: id, hora e corpo, nesta ordem."""

    key = base64.b64decode(secret.removeprefix(SECRET_PREFIX))
    signed = f"{message_id}.{timestamp}.".encode() + body
    return "v1," + base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode("ascii")
