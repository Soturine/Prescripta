"""Pedir, aprovar e encerrar a conexão de outro sistema."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.auth import CurrentUser, require_capabilities
from app.database.models import UserModel
from app.database.session import DbSession
from app.domain.user import Capability
from app.schemas.connection_schema import ConnectionIssued, ConnectionRead, ConnectionRequest
from app.services.connection_service import ConnectionService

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
