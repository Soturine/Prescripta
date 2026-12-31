"""Assinatura do Prescripta pela organização. Nada aqui conhece paciente, cobrança da clínica nem
quem entra no sistema: o financeiro da clínica é outro domínio (`finance`).

O aviso do fornecedor só diz o que consultar. O estado vem sempre da consulta, então aviso
repetido, atrasado ou fora de ordem não muda o resultado.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Any

# Tolerância padrão das bibliotecas da Stripe.
TOLERANCE_SECONDS = 300
# Dias em que a organização ainda grava depois de um pagamento recusado.
GRACE_DAYS = 10


class BillingError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class Status(StrEnum):
    INCOMPLETE = "incomplete"
    INCOMPLETE_EXPIRED = "incomplete_expired"
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    UNPAID = "unpaid"
    PAUSED = "paused"
    CANCELED = "canceled"


# Ainda vale: dá para trocar de plano ou cancelar, e não se contrata outra por cima.
LIVE = frozenset({Status.TRIALING, Status.ACTIVE, Status.PAST_DUE, Status.UNPAID, Status.PAUSED})
# Nunca chegou a valer: não mexe no plano que a organização já tinha.
NEVER_STARTED = frozenset({Status.INCOMPLETE, Status.INCOMPLETE_EXPIRED})
# Há fatura em aberto.
LATE = frozenset({Status.PAST_DUE, Status.UNPAID})


class Interval(StrEnum):
    MONTH = "month"
    YEAR = "year"


@dataclass(frozen=True)
class Notice:
    event_id: str
    kind: str
    subscription_ref: str | None


# Aviso do fornecedor --------------------------------------------------------------------------


def _mac(secret: str, moment: int | str, body: bytes) -> str:
    return hmac.new(secret.encode(), f"{moment}.".encode() + body, hashlib.sha256).hexdigest()


def stripe_signature(secret: str, moment: int, body: bytes) -> str:
    return f"t={moment},v1={_mac(secret, moment, body)}"


def signed_by_stripe(header: str, body: bytes, secret: str, now: float) -> bool:
    parts = [part.partition("=")[::2] for part in header.split(",")]
    moments = [value for name, value in parts if name.strip() == "t"]
    if not secret or len(moments) != 1:
        return False
    moment = moments[0]
    if not (moment.isascii() and moment.isdecimal() and len(moment) <= 12):
        return False
    if abs(now - int(moment)) > TOLERANCE_SECONDS:
        return False
    expected = _mac(secret, moment, body).encode()
    # Durante a troca do segredo chegam duas assinaturas; uma certa basta.
    return any(
        hmac.compare_digest(expected, value.encode()) for name, value in parts if name == "v1"
    )


def signed_by_asaas(token: str, secret: str) -> bool:
    """O Asaas não assina o corpo: devolve o token combinado no cabeçalho `asaas-access-token`."""

    return bool(secret) and hmac.compare_digest(token.encode(), secret.encode())


def _object(body: bytes) -> dict[str, Any]:
    try:
        value = json.loads(body)
    except ValueError as exc:
        raise BillingError("notice_format", "Aviso em formato desconhecido.") from exc
    return _dict(value)


def _dict(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise BillingError("notice_format", "Aviso em formato desconhecido.")
    return value


def _word(value: Any) -> str:
    if not isinstance(value, str) or not 0 < len(value) <= 255:
        raise BillingError("notice_format", "Aviso em formato desconhecido.")
    return value


def read_stripe(body: bytes) -> Notice:
    event = _object(body)
    event_id, kind = _word(event.get("id")), _word(event.get("type"))
    item = _dict(_dict(event.get("data")).get("object"))
    known = item.get("object") == "subscription"
    return Notice(event_id, kind, _word(item.get("id")) if known else None)


def read_asaas(body: bytes) -> Notice:
    event = _object(body)
    event_id, kind = _word(event.get("id")), _word(event.get("event"))
    if "subscription" in event:
        reference = _dict(event["subscription"]).get("id")
    else:
        # Só a cobrança que nasceu de uma assinatura traz este campo.
        reference = _dict(event.get("payment", {})).get("subscription")
    return Notice(event_id, kind, _word(reference) if reference else None)


# Acesso e período -----------------------------------------------------------------------------


def access_until(
    status: Status, *, period_end: date, late_since: date | None, cancelling: bool
) -> date:
    """Último dia em que a organização grava. Depois dele ela continua lendo e exportando tudo."""

    grace = timedelta(days=GRACE_DAYS)
    if status in {Status.ACTIVE, Status.TRIALING}:
        # Sem cancelamento a renovação empurra esta data. Se ela não vier, o acesso não fica aberto.
        return period_end if cancelling else period_end + grace
    if status in LATE:
        return (late_since or period_end) + grace
    # Quem saiu devendo não ganha o período que não pagou.
    return min(period_end, late_since + grace) if late_since else period_end


def next_period(start: date, interval: str, anchor: int) -> date:
    """`anchor` é o dia combinado: 31 vira 28 em fevereiro e volta a 31 em março."""

    months = start.month + (12 if interval == Interval.YEAR else 1)
    year, month = start.year + (months - 1) // 12, (months - 1) % 12 + 1
    return date(year, month, min(anchor, monthrange(year, month)[1]))


def prorated(old: int, new: int, *, days_left: int, days: int) -> int:
    share = Decimal(new - old) * days_left / days
    return int(share.quantize(Decimal(1), rounding=ROUND_HALF_UP))
