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
from app.core.security import encrypt_mfa_secret, matching_totp_counter
from app.database.models import MfaRecoveryCodeModel, UserModel
from app.services.audit_service import AuditService

RECOVERY_CODE_COUNT = 10


RECOVERY_CODE = re.compile(r"[A-Z2-7]{16}")


def _digest(user_id: int, code: str) -> str | None:
    """Derivação lenta com sal por usuário; `None` se o texto não tem forma de código."""

    normalized = code.replace("-", "").strip().upper()
    if not RECOVERY_CODE.fullmatch(normalized):
        return None
    salt = f"prescripta:mfa-recovery:v1:{user_id}".encode()
    return hashlib.scrypt(normalized.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32).hex()


class AccountSecurityService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def start_enrollment(self, user: UserModel) -> tuple[str, str]:
        secret = base64.b32encode(secrets.token_bytes(20)).decode("ascii")
        user.mfa_secret_encrypted = encrypt_mfa_secret(secret)
        user.mfa_last_counter = None
        self.db.flush()
        label = quote(f"{settings.app_name}:{user.email}")
        query = urlencode({"secret": secret, "issuer": settings.app_name})
        return secret, f"otpauth://totp/{label}?{query}"

    def accept_code(self, user: UserModel, code: str | None, *, recovery: bool = True) -> bool:
        """Consome o código: um TOTP não serve duas vezes e um de recuperação só uma."""

        if not code:
            return False
        counter = matching_totp_counter(code, user.mfa_secret_encrypted)
        if counter is not None:
            # A condição no UPDATE impede que duas requisições simultâneas usem o mesmo código.
            claimed = self.db.execute(
                update(UserModel)
                .where(
                    UserModel.id == user.id,
                    func.coalesce(UserModel.mfa_last_counter, -1) < counter,
                )
                .values(mfa_last_counter=counter)
            )
            return claimed.rowcount == 1
        digest = _digest(user.id, code) if recovery else None
        if digest is None:
            return False
        spent = self.db.execute(
            update(MfaRecoveryCodeModel)
            .where(
                MfaRecoveryCodeModel.user_id == user.id,
                MfaRecoveryCodeModel.code_hash == digest,
                MfaRecoveryCodeModel.used_at.is_(None),
            )
            .values(used_at=datetime.now(UTC))
        )
        if spent.rowcount != 1:
            return False
        self._audit(user, "auth.mfa_recovery_code_used", {"remaining": self.remaining(user)})
        return True

    def enable(self, user: UserModel) -> list[str]:
        user.mfa_enabled = True
        codes = self.issue_recovery_codes(user)
        self._audit(user, "auth.mfa_enabled")
        return codes

    def issue_recovery_codes(self, user: UserModel) -> list[str]:
        self._drop_codes(user)
        codes = []
        for _ in range(RECOVERY_CODE_COUNT):
            raw = base64.b32encode(secrets.token_bytes(10)).decode("ascii")
            codes.append("-".join(raw[index : index + 4] for index in range(0, 16, 4)))
        self.db.add_all(
            MfaRecoveryCodeModel(user_id=user.id, code_hash=_digest(user.id, code))
            for code in codes
        )
        self.db.flush()
        return codes

    def disable(self, user: UserModel, *, actor: UserModel) -> None:
        user.mfa_enabled = False
        user.mfa_secret_encrypted = None
        user.mfa_last_counter = None
        self._drop_codes(user)
        self.end_sessions(user)
        AuditService(self.db).record_action(
            user=actor,
            action="auth.mfa_disabled" if actor.id == user.id else "user.mfa_reset",
            resource_type="user",
            resource_id=str(user.id),
            details={},
        )

    def end_sessions(self, user: UserModel) -> None:
        # Somar no banco: dois encerramentos simultâneos precisam gerar versões diferentes.
        self.db.flush()
        user.session_version = self.db.scalar(
            update(UserModel)
            .where(UserModel.id == user.id)
            .values(session_version=UserModel.session_version + 1)
            .returning(UserModel.session_version)
            .execution_options(synchronize_session=False)
        )

    def remaining(self, user: UserModel) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(MfaRecoveryCodeModel)
                .where(
                    MfaRecoveryCodeModel.user_id == user.id,
                    MfaRecoveryCodeModel.used_at.is_(None),
                )
            )
            or 0
        )

    def _drop_codes(self, user: UserModel) -> None:
        self.db.execute(delete(MfaRecoveryCodeModel).where(MfaRecoveryCodeModel.user_id == user.id))

    def _audit(self, user: UserModel, action: str, details: dict | None = None) -> None:
        AuditService(self.db).record_action(
            user=user,
            action=action,
            resource_type="user",
            resource_id=str(user.id),
            details=details or {},
        )
