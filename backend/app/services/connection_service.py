"""Conexões: a pessoa pede, a administração aprova, e qualquer uma das duas encerra."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database.connection_models import ApiConnectionModel
from app.database.models import UserModel
from app.database.tenancy import act_for_institution, declare
from app.domain.connection import NEEDS, ConnectionProblem, ConnectionScope, ConnectionStatus
from app.domain.instant import as_utc
from app.domain.user import Capability
from app.schemas.connection_schema import ConnectionIssued, ConnectionRead, ConnectionRequest
from app.services.audit_service import AuditService
from app.services.organization_service import digest

PREFIX = "pcx_"
# Evita uma gravação por leitura.
SEEN_EVERY = timedelta(minutes=5)


def status_of(connection: ApiConnectionModel, now: datetime) -> ConnectionStatus:
    if connection.revoked_at is not None:
        return ConnectionStatus.REVOKED
    if as_utc(connection.expires_at) <= now:
        return ConnectionStatus.EXPIRED
    return ConnectionStatus.ACTIVE if connection.approved_at else ConnectionStatus.WAITING


def find_by_token(db: Session, token: str) -> ApiConnectionModel | None:
    """A conexão válida deste código, já com a organização declarada. Recusa não diz o motivo."""

    if not token.startswith(PREFIX):
        return None
    hashed = digest(token)
    declare(db, token_sha256=hashed)
    connection = db.scalar(
        select(ApiConnectionModel).where(ApiConnectionModel.token_sha256 == hashed)
    )
    declare(db, token_sha256=None)
    now = datetime.now(UTC)
    if connection is None or status_of(connection, now) is not ConnectionStatus.ACTIVE:
        return None
    act_for_institution(db, connection.institution_id)
    if connection.last_used_at is None or now - as_utc(connection.last_used_at) > SEEN_EVERY:
        connection.last_used_at = now
        db.flush()
    return connection


class ConnectionService:
    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user
        self.manages = Capability.ORGANIZATION_MANAGE.value in (user.capabilities or [])

    def list(self) -> list[ConnectionRead]:
        """Quem administra vê todas; os demais, só as próprias."""

        statement = select(ApiConnectionModel).where(
            ApiConnectionModel.institution_id == self.user.institution_id
        )
        if not self.manages:
            statement = statement.where(ApiConnectionModel.user_id == self.user.id)
        return [self.read(item) for item in self.db.scalars(
            statement.options(joinedload(ApiConnectionModel.user))
            .order_by(ApiConnectionModel.id.desc())
        )]  # fmt: skip

    def read(self, connection: ApiConnectionModel) -> ConnectionRead:
        return ConnectionRead(
            id=connection.id,
            name=connection.name,
            purpose=connection.purpose,
            scopes=[ConnectionScope(scope) for scope in connection.scopes],
            status=status_of(connection, datetime.now(UTC)),
            owner=connection.user.name,
            mine=connection.user_id == self.user.id,
            created_at=connection.created_at,
            expires_at=connection.expires_at,
            last_used_at=connection.last_used_at,
        )

    def request(self, payload: ConnectionRequest) -> ConnectionIssued:
        held = set(self.user.capabilities or [])
        if any(NEEDS[scope].value not in held for scope in payload.scopes):
            raise ConnectionProblem(
                "scope_above_person", "A conexão não pode fazer o que você mesmo não pode."
            )
        token = PREFIX + secrets.token_urlsafe(32)
        now = datetime.now(UTC)
        connection = ApiConnectionModel(
            institution_id=self.user.institution_id,
            user_id=self.user.id,
            name=payload.name.strip(),
            purpose=payload.purpose.strip(),
            scopes=[scope.value for scope in payload.scopes],
            token_sha256=digest(token),
            created_at=now,
            expires_at=now + timedelta(days=payload.days),
        )
        self.db.add(connection)
        self.db.flush()
        self._audit("connection.requested", connection)
        return ConnectionIssued(connection=self.read(connection), token=token)

    def approve(self, connection_id: int) -> ConnectionRead:
        connection = self._find(connection_id)
        if status_of(connection, datetime.now(UTC)) is not ConnectionStatus.WAITING:
            raise ConnectionProblem("not_waiting", "Esta conexão não está esperando aprovação.")
        connection.approved_at = datetime.now(UTC)
        connection.approved_by_user_id = self.user.id
        self._audit("connection.approved", connection)
        self.db.flush()
        return self.read(connection)

    def revoke(self, connection_id: int) -> None:
        connection = self._find(connection_id)
        if connection.user_id != self.user.id and not self.manages:
            raise ConnectionProblem("not_found", "Conexão não encontrada.")
        if connection.revoked_at is None:
            connection.revoked_at = datetime.now(UTC)
            self._audit("connection.revoked", connection)
            self.db.flush()

    def _find(self, connection_id: int) -> ApiConnectionModel:
        connection = self.db.scalar(
            select(ApiConnectionModel)
            .where(
                ApiConnectionModel.id == connection_id,
                ApiConnectionModel.institution_id == self.user.institution_id,
            )
            .with_for_update()
        )
        if connection is None:
            raise ConnectionProblem("not_found", "Conexão não encontrada.")
        return connection

    def _audit(self, action: str, connection: ApiConnectionModel) -> None:
        AuditService(self.db).record_action(
            user=self.user,
            action=action,
            resource_type="api_connection",
            resource_id=str(connection.id),
            details={"scopes": connection.scopes, "owner_id": connection.user_id},
        )
