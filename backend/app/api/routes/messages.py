"""Avisos de entrega que o fornecedor do canal envia. Sem sessão: vale a assinatura."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.raw_body import signed_body
from app.database.session import get_db
from app.schemas.portal_schema import MessageReceipt
from app.services.message_outbox import receipt_is_authentic, record_receipt

router = APIRouter(prefix="/messages", tags=["messages"])


@router.post("/receipts", status_code=status.HTTP_202_ACCEPTED)
def receive_receipt(
    body: Annotated[bytes, Depends(signed_body(10_000))],
    db: Annotated[Session, Depends(get_db)],
    timestamp: Annotated[str, Header(alias="X-Message-Timestamp", max_length=20)] = "",
    signature: Annotated[str, Header(alias="X-Message-Signature", max_length=100)] = "",
) -> dict[str, bool]:
    if not receipt_is_authentic(timestamp, signature, body, datetime.now(UTC)):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Assinatura inválida ou vencida.")
    try:
        receipt = MessageReceipt.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Aviso em formato desconhecido."
        ) from exc
    return {"recorded": record_receipt(db, receipt.event_id, receipt.message_ref, receipt.status)}
