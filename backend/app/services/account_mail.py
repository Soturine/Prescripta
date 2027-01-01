"""E-mails de conta: convite, senha nova e confirmação de endereço.

A mensagem entra na caixa junto com o pedido e sai depois, em outro processo. Cada passo é
confirmado sozinho, e nenhuma transação espera o servidor de e-mail.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import digest, hash_password, seal, unseal
from app.database.message_models import AccountMailModel
from app.database.models import (
    IdentityModel,
    IdentityTokenModel,
    InstitutionModel,
    UserModel,
)
from app.database.tenancy import act_for_institution, declare
from app.domain.account_mail import TOKEN_VALID_FOR, AccountMailKind, TokenPurpose, compose_mail
from app.domain.instant import as_utc
from app.domain.messaging import Channel, MessageStatus, retry_at
from app.domain.organization import OrganizationError
from app.services.account_security import AccountSecurityService
from app.services.audit_service import AuditService
from app.services.identity_provider import LinkedLogins
from app.services.message_channels import (
    InvalidAddress,
    Outgoing,
    TemporaryFailure,
    adapter_for,
    mail_is_on,
    public_link,
)

logger = logging.getLogger("prescripta.mail")
ASK_AGAIN_AFTER = timedelta(minutes=5)


def proof_of_mail(token: str) -> str:
    """Só vai no e-mail. Quem copia o endereço da tela e manda por outro meio não o tem."""

    key = settings.secret_key.encode()
    return hmac.new(key, b"prescripta:mail-proof:" + token.encode(), hashlib.sha256).hexdigest()


def came_by_mail(token: str, proof: str | None) -> bool:
    return proof is not None and hmac.compare_digest(
        proof_of_mail(token).encode(), proof.encode()
    )


@dataclass(frozen=True)
class AccountNotice:
    """O que sai da máquina, já fora do banco."""

    mail_id: int
    attempt: int
    outgoing: Outgoing


class AccountMailer:
    """Age sobre a organização já declarada na sessão."""

    def __init__(self, db: Session, institution_id: str) -> None:
        self.db = db
        self.institution_id = institution_id

    def put(
        self,
        kind: AccountMailKind,
        address: str,
        *,
        link: str,
        reference: str,
        expires_at: datetime,
        locale: str | None = None,
    ) -> bool:
        """`False` sem servidor de e-mail: quem pediu precisa saber que nada vai sair."""

        if not mail_is_on():
            return False
        institution = self.db.get_one(InstitutionModel, self.institution_id)
        self.db.add(
            AccountMailModel(
                institution_id=self.institution_id,
                kind=kind.value,
                address=address,
                locale=locale or institution.locale,
                reference=reference,
                link_encrypted=seal(link),
                expires_at=expires_at,
            )
        )
        self.db.flush()
        return True

    def invite(
        self, kind: AccountMailKind, address: str, path: str, token: str, *,
        reference: str, expires_at: datetime,
    ) -> bool:  # fmt: skip
        link = public_link(path, f"{token}.{proof_of_mail(token)}")
        return self.put(kind, address, link=link, reference=reference, expires_at=expires_at)

    def withdraw(self, kind: AccountMailKind, reference: str) -> None:
        self.db.execute(
            update(AccountMailModel)
            .where(
                AccountMailModel.institution_id == self.institution_id,
                AccountMailModel.kind == kind.value,
                AccountMailModel.reference == reference,
                AccountMailModel.status == MessageStatus.PENDING.value,
            )
            .values(
                status=MessageStatus.CANCELLED.value,
                problem="no_longer_needed",
                link_encrypted=None,
            )
        )

    def last_states(self, kind: AccountMailKind, references: list[str]) -> dict[str, str]:
        rows = self.db.execute(
            select(AccountMailModel.reference, AccountMailModel.status)
            .where(
                AccountMailModel.institution_id == self.institution_id,
                AccountMailModel.kind == kind.value,
                AccountMailModel.reference.in_(references),
            )
            .order_by(AccountMailModel.id)
        )
        return {reference: status for reference, status in rows}

    # Saída --------------------------------------------------------------------------------

    def claim(self) -> AccountNotice | str | None:
        """O próximo, com a tentativa já contada. Texto: o que foi decidido sem enviar."""

        now = datetime.now(UTC)
        mail = self.db.scalar(
            select(AccountMailModel)
            .where(
                AccountMailModel.institution_id == self.institution_id,
                AccountMailModel.status == MessageStatus.PENDING.value,
                AccountMailModel.due_at <= now,
            )
            .order_by(AccountMailModel.due_at, AccountMailModel.id)
            .limit(1)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if mail is None:
            return None
        if as_utc(mail.expires_at) <= now or mail.link_encrypted is None:
            return self._close(mail, MessageStatus.CANCELLED, "expired")
        try:
            link = unseal(mail.link_encrypted, None)
        except ValueError:
            # A chave da instalação mudou. Quem pediu precisa pedir de novo.
            return self._close(mail, MessageStatus.DEAD, "secret_unreadable")
        mail.attempts += 1
        # Se o processo cair durante o envio, a próxima tentativa espera este horário.
        mail.due_at = retry_at(mail.attempts, now) or as_utc(mail.expires_at)
        institution = self.db.get_one(InstitutionModel, self.institution_id)
        subject, text = compose_mail(
            AccountMailKind(mail.kind),
            mail.locale,
            sender=institution.name,
            link=link,
            days=max((as_utc(mail.expires_at) - now).days, 1),
        )
        self.db.flush()
        key = f"account-mail:{mail.id}"
        return AccountNotice(
            mail.id, mail.attempts, Outgoing(Channel.EMAIL, mail.address, text, key, subject)
        )

    def settle(self, notice: AccountNotice, problem: str | None) -> str:
        mail = self.db.scalar(
            select(AccountMailModel)
            .where(
                AccountMailModel.id == notice.mail_id,
                AccountMailModel.institution_id == self.institution_id,
                AccountMailModel.status == MessageStatus.PENDING.value,
                AccountMailModel.attempts == notice.attempt,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if mail is None:
            return "cancelled"
        if problem is None:
            mail.sent_at = datetime.now(UTC)
            return self._close(mail, MessageStatus.SENT, None)
        if problem == "invalid_address" or retry_at(notice.attempt, datetime.now(UTC)) is None:
            return self._close(mail, MessageStatus.DEAD, problem)
        mail.problem = problem
        self.db.flush()
        return "postponed"

    def _close(self, mail: AccountMailModel, status: MessageStatus, problem: str | None) -> str:
        mail.status, mail.problem, mail.link_encrypted = status.value, problem, None
        self.db.flush()
        return "failed" if status is MessageStatus.DEAD else status.value


def deliver(outgoing: Outgoing) -> tuple[str | None, str | None]:
    """Referência do fornecedor ou o problema. Não toca no banco.

    Uma resposta que ninguém previu conta como falha desta mensagem e não para as outras.
    """

    try:
        return adapter_for(outgoing.channel).send(outgoing), None
    except InvalidAddress:
        return None, "invalid_address"
    except TemporaryFailure:
        return None, "channel_unavailable"
    except Exception:
        logger.exception("Falha inesperada ao enviar")
        return None, "channel_unavailable"


def send_account_mail(
    db: Session, institution_id: str, checkpoint: Callable[[], None], limit: int
) -> list[str]:
    """`checkpoint` confirma a transação: é de quem chama, como em todo serviço."""

    mailer, done = AccountMailer(db, institution_id), []
    while len(done) < limit:
        step = mailer.claim()
        checkpoint()
        if step is None:
            break
        if isinstance(step, AccountNotice):
            _reference, problem = deliver(step.outgoing)
            step = mailer.settle(step, problem)
            checkpoint()
        done.append(step)
    return done


class AccountTokens:
    """Endereços de uso único de quem já tem conta na equipe."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def ask(self, member: UserModel, purpose: TokenPurpose) -> None:
        """`member` é o vínculo cuja organização assina o e-mail."""

        if not mail_is_on():
            raise OrganizationError("mail_off", "Esta instalação não envia e-mail.")
        identity = member.identity
        kind, path = {
            TokenPurpose.PASSWORD: (AccountMailKind.PASSWORD_RESET, "/password"),
            TokenPurpose.EMAIL: (AccountMailKind.EMAIL_CONFIRMATION, "/confirm-email"),
        }[purpose]
        now = datetime.now(UTC)
        declare(self.db, identity_id=identity.id)
        recent = self.db.scalar(
            select(IdentityTokenModel.id).where(
                IdentityTokenModel.identity_id == identity.id,
                IdentityTokenModel.purpose == purpose.value,
                IdentityTokenModel.created_at > now - ASK_AGAIN_AFTER,
            )
        )
        if recent is not None:
            return
        self._close(identity.id, purpose, now)
        token, expires_at = secrets.token_urlsafe(32), now + TOKEN_VALID_FOR[purpose]
        self.db.add(
            IdentityTokenModel(
                identity_id=identity.id,
                purpose=purpose.value,
                token_sha256=digest(token),
                expires_at=expires_at,
            )
        )
        mailer = AccountMailer(self.db, member.institution_id)
        mailer.withdraw(kind, str(identity.id))
        mailer.put(
            kind,
            identity.email,
            link=public_link(path, token),
            reference=str(identity.id),
            expires_at=expires_at,
        )
        self._audit(member, f"auth.{purpose}_link_requested")

    def reset_password(self, token: str, password: str) -> None:
        member = self._spend(token, TokenPurpose.PASSWORD)
        identity = member.identity
        identity.hashed_password = hash_password(password)
        identity.password_set_by_other = False
        identity.email_confirmed_at = identity.email_confirmed_at or datetime.now(UTC)
        # O segundo fator continua: quem só tem acesso à caixa de entrada não entra na conta.
        AccountSecurityService(self.db).end_sessions(member)
        # Quem recupera a conta pode estar tirando dela quem entrou e ligou a própria entrada.
        LinkedLogins(self.db).remove(member)
        # Importado aqui: a agenda depende das organizações, que dependem deste módulo.
        from app.services.calendar_feed import CalendarFeed

        CalendarFeed(self.db).remove_everywhere(member.identity_id)
        self._audit(member, "auth.password_reset")

    def confirm_email(self, token: str) -> None:
        member = self._spend(token, TokenPurpose.EMAIL)
        member.identity.email_confirmed_at = datetime.now(UTC)
        self._audit(member, "auth.email_confirmed")

    def _spend(self, token: str, purpose: TokenPurpose) -> UserModel:
        hashed, now = digest(token), datetime.now(UTC)
        declare(self.db, token_sha256=hashed)
        found = self.db.scalar(
            select(IdentityTokenModel).where(
                IdentityTokenModel.token_sha256 == hashed,
                IdentityTokenModel.purpose == purpose.value,
            )
        )
        invalid = OrganizationError(
            "reset_invalid", "Endereço inválido, usado ou vencido. Peça outro."
        )
        if found is None:
            raise invalid
        declare(self.db, identity_id=found.identity_id)
        # A condição no UPDATE impede que dois pedidos simultâneos usem o mesmo endereço.
        spent = self.db.execute(
            update(IdentityTokenModel)
            .where(
                IdentityTokenModel.id == found.id,
                IdentityTokenModel.used_at.is_(None),
                IdentityTokenModel.expires_at > now,
            )
            .values(used_at=now)
        )
        member = self.db.scalar(
            select(UserModel)
            .where(UserModel.identity_id == found.identity_id, UserModel.is_active)
            .order_by(UserModel.id)
        )
        if spent.rowcount != 1 or member is None:
            raise invalid
        self._close(found.identity_id, purpose, now)
        act_for_institution(self.db, member.institution_id)
        declare(self.db, token_sha256=None)
        return member

    def _close(self, identity_id: int, purpose: TokenPurpose, now: datetime) -> None:
        self.db.execute(
            update(IdentityTokenModel)
            .where(
                IdentityTokenModel.identity_id == identity_id,
                IdentityTokenModel.purpose == purpose.value,
                IdentityTokenModel.used_at.is_(None),
            )
            .values(used_at=now)
        )

    def _audit(self, member: UserModel, action: str) -> None:
        AuditService(self.db).record_action(
            user=member,
            action=action,
            resource_type="user",
            resource_id=str(member.id),
            details={},
        )


def confirm_identity_by_mail(identity: IdentityModel, token: str, proof: str | None) -> None:
    if came_by_mail(token, proof):
        identity.email_confirmed_at = identity.email_confirmed_at or datetime.now(UTC)
