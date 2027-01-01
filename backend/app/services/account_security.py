"""Segundo fator e sessões da própria conta.

O segredo TOTP fica cifrado e só vale depois de um código correto. Os códigos de recuperação são
mostrados uma vez e guardados como hash. Mudar o segundo fator encerra as outras sessões.
"""

from __future__ import annotations

import base64
import hashlib
import re
import secrets
from datetime import UTC, datetime
from urllib.parse import quote, urlencode

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    encrypt_mfa_secret,
    hash_password,
    matching_totp_counter,
    verify_password,
)
from app.database.models import IdentityModel, MfaRecoveryCodeModel, UserModel
from app.domain.organization import OrganizationError
from app.services.audit_service import AuditService
from app.services.identity_provider import LinkedLogins

RECOVERY_CODE_COUNT = 10


RECOVERY_CODE = re.compile(r"[A-Z2-7]{16}")


def _digest(identity_id: int, code: str) -> str | None:
    """Derivação lenta com sal por identidade; `None` se o texto não tem forma de código."""

    normalized = code.replace("-", "").strip().upper()
    if not RECOVERY_CODE.fullmatch(normalized):
        return None
    salt = f"prescripta:mfa-recovery:v1:{identity_id}".encode()
    return hashlib.scrypt(normalized.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32).hex()


class AccountSecurityService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def start_enrollment(self, user: UserModel) -> tuple[str, str]:
        secret = base64.b32encode(secrets.token_bytes(20)).decode("ascii")
        user.identity.mfa_secret_encrypted = encrypt_mfa_secret(secret)
        user.identity.mfa_last_counter = None
        self.db.flush()
        label = quote(f"{settings.app_name}:{user.email}")
        query = urlencode({"secret": secret, "issuer": settings.app_name})
        return secret, f"otpauth://totp/{label}?{query}"

    def accept_code(
        self, account: UserModel | IdentityModel, code: str | None, *, recovery: bool = True
    ) -> bool:
        """Consome o código: um TOTP não serve duas vezes e um de recuperação só uma."""

        if not code:
            return False
        identity = account.identity if isinstance(account, UserModel) else account
        counter = matching_totp_counter(code, identity.mfa_secret_encrypted)
        if counter is not None:
            # A condição no UPDATE impede que duas requisições simultâneas usem o mesmo código.
            claimed = self.db.execute(
                update(IdentityModel)
                .where(
                    IdentityModel.id == identity.id,
                    func.coalesce(IdentityModel.mfa_last_counter, -1) < counter,
                )
                .values(mfa_last_counter=counter)
            )
            return claimed.rowcount == 1
        digest = _digest(identity.id, code) if recovery else None
        if digest is None:
            return False
        spent = self.db.execute(
            update(MfaRecoveryCodeModel)
            .where(
                MfaRecoveryCodeModel.identity_id == identity.id,
                MfaRecoveryCodeModel.code_hash == digest,
                MfaRecoveryCodeModel.used_at.is_(None),
            )
            .values(used_at=datetime.now(UTC))
        )
        if spent.rowcount != 1:
            return False
        AuditService(self.db).record_action(
            user=account if isinstance(account, UserModel) else None,
            action="auth.mfa_recovery_code_used",
            resource_type="identity",
            resource_id=str(identity.id),
            details={"remaining": self._remaining(identity.id)},
        )
        return True

    def enable(self, user: UserModel) -> list[str]:
        user.identity.mfa_enabled = True
        codes = self.issue_recovery_codes(user)
        self._audit(user, "auth.mfa_enabled")
        return codes

    def issue_recovery_codes(self, user: UserModel) -> list[str]:
        identity_id = user.identity_id
        self._drop_codes(identity_id)
        codes = []
        for _ in range(RECOVERY_CODE_COUNT):
            raw = base64.b32encode(secrets.token_bytes(10)).decode("ascii")
            codes.append("-".join(raw[index : index + 4] for index in range(0, 16, 4)))
        self.db.add_all(
            MfaRecoveryCodeModel(identity_id=identity_id, code_hash=_digest(identity_id, code))
            for code in codes
        )
        self.db.flush()
        return codes

    def disable(self, user: UserModel, *, actor: UserModel) -> None:
        self.remove_second_factor(user)
        AuditService(self.db).record_action(
            user=actor,
            action="auth.mfa_disabled" if actor.id == user.id else "user.mfa_reset",
            resource_type="user",
            resource_id=str(user.id),
            details={},
        )

    def remove_second_factor(self, user: UserModel) -> None:
        user.identity.mfa_enabled = False
        user.identity.mfa_secret_encrypted = None
        user.identity.mfa_last_counter = None
        self._drop_codes(user.identity_id)
        self.end_sessions(user)

    def change_password(self, user: UserModel, new_password: str) -> None:
        """Quem sabia a senha anterior perde o acesso."""

        identity = user.identity
        if verify_password(new_password, identity.hashed_password):
            raise OrganizationError("same_password", "Escolha uma senha diferente da atual.")
        identity.hashed_password = hash_password(new_password)
        identity.password_set_by_other = False
        self.close_entries(user)
        self._audit(user, "auth.password_changed")

    def close_entries(self, user: UserModel) -> None:
        """Fecha tudo por onde alguém com a senha anterior continuaria entrando ou lendo."""

        # Importado aqui: a agenda depende das organizações, que dependem deste módulo.
        from app.services.calendar_feed import CalendarFeed

        self.end_sessions(user)
        LinkedLogins(self.db).remove(user)
        CalendarFeed(self.db).remove_everywhere(user.identity_id)

    def end_sessions(self, user: UserModel) -> None:
        """Encerra as sessões da pessoa em todas as organizações."""

        self._next_version(IdentityModel, user.identity)

    def end_membership_sessions(self, user: UserModel) -> None:
        """Encerra só as sessões deste vínculo: é o que a administração de uma organização pode."""

        self._next_version(UserModel, user)

    def _next_version(
        self, model: type[UserModel | IdentityModel], record: UserModel | IdentityModel
    ) -> None:
        # Somar no banco: dois encerramentos simultâneos precisam gerar versões diferentes.
        self.db.flush()
        record.session_version = self.db.scalar(
            update(model)
            .where(model.id == record.id)
            .values(session_version=model.session_version + 1)
            .returning(model.session_version)
            .execution_options(synchronize_session=False)
        )

    def remaining(self, user: UserModel) -> int:
        return self._remaining(user.identity_id)

    def _remaining(self, identity_id: int) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(MfaRecoveryCodeModel)
                .where(
                    MfaRecoveryCodeModel.identity_id == identity_id,
                    MfaRecoveryCodeModel.used_at.is_(None),
                )
            )
            or 0
        )

    def _drop_codes(self, identity_id: int) -> None:
        self.db.execute(
            delete(MfaRecoveryCodeModel).where(MfaRecoveryCodeModel.identity_id == identity_id)
        )

    def _audit(self, user: UserModel, action: str, details: dict | None = None) -> None:
        AuditService(self.db).record_action(
            user=user,
            action=action,
            resource_type="user",
            resource_id=str(user.id),
            details=details or {},
        )
