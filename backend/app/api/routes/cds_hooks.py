"""CDS Hooks 2.0 em modo de demonstração, para um prontuário simulado chamar."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Body, Depends, HTTPException, status

from app.api.routes.cds import cds_prescription_check
from app.core.connection_auth import Caller, connection_with
from app.database.session import DbSession
from app.domain.connection import ConnectionScope
from app.domain.organization import Module
from app.integrations.adapters.fhir.cds_hooks import (
    DISCOVERY,
    SERVICE_ID,
    HookProblem,
    HookReader,
    Order,
)
from app.schemas.cds_hooks_schema import HookAnswer, HookCard, HookFeedback, HookSource
from app.services.audit_service import AuditService
from app.services.canonical_json import canonical_sha256

router = APIRouter(prefix="/cds-services", tags=["cds-hooks"])
Signer = Annotated[
    Caller, Depends(connection_with(ConnectionScope.ORDER_SIGN, Module.MEDICATION_SAFETY))
]
SOURCE = HookSource(label="Prescripta, demonstração com catálogo brasileiro")
_NOT_CHECKED = "Não conferido. A falta de alerta não quer dizer que o pedido é seguro."
_PARTS = {
    "allergies": "alergias",
    "conditions": "condições",
    "current_medications": "medicamentos em uso",
}


def _card(summary: str, detail: str, indicator: str) -> HookCard:
    # A especificação pede menos de 140 caracteres no resumo.
    short = summary if len(summary) < 140 else f"{summary[:136]}..."
    return HookCard(
        uuid=str(uuid4()), summary=short, detail=detail, indicator=indicator, source=SOURCE
    )


@router.get("")
def discover_services() -> dict[str, Any]:
    return DISCOVERY


@router.post(f"/{SERVICE_ID}")
def check_order(
    body: Annotated[dict[str, Any], Body()], db: DbSession, caller: Signer
) -> HookAnswer:
    instance = str(body.get("hookInstance") or "")
    if not 8 <= len(instance) <= 64:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Falta hookInstance.")
    today = datetime.now(ZoneInfo(caller.user.institution.timezone)).date()
    try:
        reading = HookReader(today).read(body)
    except HookProblem as exc:
        raise HTTPException(exc.code, str(exc)) from exc
    cards = [card for order in reading.orders for card in _answer(order, instance, db, caller)]
    if reading.unclear:
        parts = ", ".join(_PARTS[name] for name in dict.fromkeys(reading.unclear))
        cards.insert(
            0, _card(f"Parte do histórico não foi entendida: {parts}", _NOT_CHECKED, "warning")
        )
    return HookAnswer(cards=cards)


def _answer(order: Order, instance: str, db: DbSession, caller: Caller) -> list[HookCard]:
    if order.check is None:
        title = f"{order.text or 'Pedido'}: não conferido"
        return [_card(title, f"{order.problem} {_NOT_CHECKED}", "warning")]
    # Repetir a mesma chamada devolve a mesma resposta; uma chamada nova confere de novo.
    fingerprint = canonical_sha256([instance, order.check.model_dump(mode="json")])
    try:
        answer = cds_prescription_check(order.check, db, caller.user, f"hook-{fingerprint}")
    except HTTPException as exc:
        detail = exc.detail["message"] if isinstance(exc.detail, dict) else str(exc.detail)
        return [_card(f"{order.text}: não conferido", f"{detail} {_NOT_CHECKED}", "warning")]
    decision = answer.decision
    level = {"bloqueado": "critical", "atencao": "warning"}.get(answer.status, "info")
    actions = [f"- {action}" for action in dict.fromkeys(decision.required_actions)]
    cards = [_card(f"{order.text}: {decision.recommendation}", "\n".join(actions), level)]
    cards += [
        _card(f"{order.text}: {card.summary}", card.detail, card.indicator) for card in answer.cards
    ]
    return cards


@router.post(f"/{SERVICE_ID}/feedback")
def receive_feedback(payload: HookFeedback, db: DbSession, caller: Signer) -> dict[str, Any]:
    AuditService(db).record_action(
        user=caller.user,
        action="connection.feedback",
        resource_type="api_connection",
        resource_id=str(caller.connection_id),
        details={
            "items": [
                {
                    "card": item.card,
                    "outcome": item.outcome,
                    "reason": item.overrideReason.reason.code
                    if item.overrideReason and item.overrideReason.reason
                    else None,
                }
                for item in payload.feedback
            ]
        },
    )
    return {}
