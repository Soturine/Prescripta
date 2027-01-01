"""Entrada de outros sistemas. Sessão de pessoa não serve aqui, nem este código serve no resto."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import HTTPException, Request, status

from app.core.auth import BearerToken, check_organization
from app.database.models import UserModel
from app.database.session import DbSession
from app.database.tenancy import declare
from app.domain.connection import NEEDS, ConnectionScope
from app.domain.organization import Module
from app.services.connection_service import find_by_token
from app.services.organization_service import modules_of


@dataclass(frozen=True)
class Caller:
    connection_id: int
    user: UserModel


def _refuse(code: int, reason: str, message: str) -> HTTPException:
    headers = {"WWW-Authenticate": "Bearer"} if code == status.HTTP_401_UNAUTHORIZED else None
    return HTTPException(code, detail={"code": reason, "message": message}, headers=headers)


def connection_with(scope: ConnectionScope, module: Module) -> Callable[..., Caller]:
    def dependency(request: Request, credentials: BearerToken, db: DbSession) -> Caller:
        connection = find_by_token(db, credentials.credentials) if credentials else None
        if connection is None or not connection.user.is_active:
            raise _refuse(
                status.HTTP_401_UNAUTHORIZED, "connection_invalid", "Conexão inválida ou encerrada."
            )
        user = connection.user
        db.info["current_user"] = user
        declare(db, user_id=None, platform=None)
        check_organization(user, request)
        # O escopo foi dado no passado; a capacidade é conferida agora.
        if scope not in connection.scopes or NEEDS[scope] not in (user.capabilities or []):
            raise _refuse(
                status.HTTP_403_FORBIDDEN, "scope_missing", f"A conexão não tem o escopo {scope}."
            )
        if module not in modules_of(user.institution):
            raise _refuse(
                status.HTTP_403_FORBIDDEN, "module_disabled", "Módulo desligado na organização."
            )
        return Caller(connection.id, user)

    return dependency
