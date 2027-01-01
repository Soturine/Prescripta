"""Pedir, aprovar e encerrar a conexão de outro sistema, e avisá-lo do que mudou."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.auth import CurrentUser, require_capabilities
from app.core.config import settings
from app.database.models import UserModel
from app.database.session import DbSession
from app.domain.user import Capability
from app.schemas.connection_schema import ConnectionIssued, ConnectionRead, ConnectionRequest
from app.schemas.webhook_schema import (
    WebhookDeliveryRead,
    WebhookIssued,
    WebhookOverview,
    WebhookRead,
    WebhookWrite,
)
from app.services.connection_service import ConnectionService
from app.services.webhook_service import WebhookService

router = APIRouter(prefix="/connections", tags=["connections"])
Manager = Annotated[UserModel, Depends(require_capabilities(Capability.ORGANIZATION_MANAGE))]


@router.get("")
def list_connections(db: DbSession, user: CurrentUser) -> list[ConnectionRead]:
    return ConnectionService(db, user).list()


@router.post("", status_code=status.HTTP_201_CREATED)
def request_connection(
    payload: ConnectionRequest, db: DbSession, user: CurrentUser, response: Response
) -> ConnectionIssued:
    response.headers["Cache-Control"] = "no-store"
    return ConnectionService(db, user).request(payload)


@router.post("/{connection_id}/approve")
def approve_connection(connection_id: int, db: DbSession, user: Manager) -> ConnectionRead:
    return ConnectionService(db, user).approve(connection_id)


@router.delete("/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_connection(connection_id: int, db: DbSession, user: CurrentUser) -> None:
    ConnectionService(db, user).revoke(connection_id)


@router.get("/webhooks")
def list_webhooks(db: DbSession, user: Manager) -> WebhookOverview:
    return WebhookOverview(
        hosts=sorted(settings.webhook_hosts), webhooks=WebhookService(db, user).list()
    )


@router.put("/{connection_id}/webhook")
def save_webhook(
    connection_id: int, payload: WebhookWrite, db: DbSession, user: Manager, response: Response
) -> WebhookIssued:
    response.headers["Cache-Control"] = "no-store"
    return WebhookService(db, user).save(connection_id, payload)


@router.delete("/{connection_id}/webhook", status_code=status.HTTP_204_NO_CONTENT)
def remove_webhook(connection_id: int, db: DbSession, user: Manager) -> None:
    WebhookService(db, user).remove(connection_id)


@router.post("/{connection_id}/webhook/resume")
def resume_webhook(connection_id: int, db: DbSession, user: Manager) -> WebhookRead:
    return WebhookService(db, user).resume(connection_id)


@router.post("/{connection_id}/webhook/test", status_code=status.HTTP_202_ACCEPTED)
def test_webhook(connection_id: int, db: DbSession, user: Manager) -> WebhookDeliveryRead:
    """Entra na fila como qualquer outro; o envio acontece no processo de entrega."""

    return WebhookService(db, user).test(connection_id)


@router.get("/{connection_id}/webhook/deliveries")
def list_webhook_deliveries(
    connection_id: int, db: DbSession, user: Manager
) -> list[WebhookDeliveryRead]:
    return WebhookService(db, user).deliveries(connection_id)
