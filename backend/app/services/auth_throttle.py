from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import case, or_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import AuditEventModel, LoginThrottleModel

LOGIN_WINDOW = timedelta(minutes=15)
LOGIN_LOCKOUT = timedelta(minutes=15)
LOGIN_FAILURE_LIMIT = 5


class LoginThrottle:
    def __init__(self, db: Session) -> None:
        self.db = db

    def identifier(self, email: str) -> str:
        return hashlib.sha256(email.strip().casefold().encode("utf-8")).hexdigest()

    def locked(self, email: str) -> bool:
        row = self.db.get(LoginThrottleModel, self.identifier(email))
        if row is None or row.locked_until is None:
            return False
        locked_until = self._aware(row.locked_until)
        return locked_until > datetime.now(UTC)

    def failure(
        self,
        email: str,
        *,
        reason: str,
        action: str = "auth.login_failed",
        institution_id: str | None = None,
    ) -> None:
        """`institution_id` leva a tentativa à auditoria da organização da conta, se existir."""

        identifier = self.identifier(email)
        now = datetime.now(UTC)
        if self.db.get(LoginThrottleModel, identifier) is None:
            try:
                with self.db.begin_nested():
                    self.db.add(
                        LoginThrottleModel(
                            identifier_hash=identifier, failure_count=0, window_started_at=now
                        )
                    )
            except IntegrityError:
                pass  # Outra tentativa simultânea criou a linha; a contagem abaixo vale para ela.
        # Tudo num único UPDATE: tentativas paralelas somam em vez de sobrescrever a contagem.
        expired = or_(
            LoginThrottleModel.window_started_at < now - LOGIN_WINDOW,
            LoginThrottleModel.locked_until <= now,
        )
        count = case((expired, 1), else_=LoginThrottleModel.failure_count + 1)
        self.db.execute(
            update(LoginThrottleModel)
            .where(LoginThrottleModel.identifier_hash == identifier)
            .values(
                failure_count=count,
                window_started_at=case((expired, now), else_=LoginThrottleModel.window_started_at),
                locked_until=case(
                    (count >= LOGIN_FAILURE_LIMIT, now + LOGIN_LOCKOUT), else_=None
                ),
            )
            .execution_options(synchronize_session=False)
        )
        row = self.db.get_one(LoginThrottleModel, identifier, populate_existing=True)
        self.db.add(
            AuditEventModel(
                institution_id=institution_id,
                action=action,
                resource_type="authentication",
                status="locked" if row.locked_until else "denied",
                details={"identifier_hash": identifier, "reason": reason},
            )
        )
        self.db.flush()

    def success(self, email: str, *, user_id: int, user_role: str) -> None:
        self.clear(email)
        self.db.add(
            AuditEventModel(
                user_id=user_id,
                user_role=user_role,
                action="auth.login_succeeded",
                resource_type="authentication",
                status="success",
                details={"identifier_hash": self.identifier(email)},
            )
        )
        self.db.flush()

    def clear(self, email: str) -> None:
        row = self.db.get(LoginThrottleModel, self.identifier(email))
        if row is not None:
            self.db.delete(row)

    @staticmethod
    def _aware(value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value
