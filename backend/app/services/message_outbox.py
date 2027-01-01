"""Caixa de saída: o que avisar, a quem, por onde, e o que fazer quando não chega.

Avisar é escolha de quem recebe: sem preferência ligada no portal, nada entra na caixa. O envio
relê o vínculo, a preferência e o agendamento na hora de sair, porque tudo pode ter mudado.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.database.clinic_models import ClinicAppointmentModel, ClinicReminderModel
from app.database.message_models import (
    MessageReceiptModel,
    OutboundMessageModel,
    PortalPasswordResetModel,
    PortalPreferenceModel,
)
from app.database.models import InstitutionModel, UserModel
from app.database.portal_models import (
    PortalAccountModel,
    PortalLinkModel,
    PortalSessionModel,
    PortalSettingsModel,
)
from app.database.tenancy import act_for_institution, declare
from app.domain.clinic import RESCHEDULABLE
from app.domain.instant import as_utc
from app.domain.messaging import (
    KEEP_TRYING_FOR,
    RESET_VALID_FOR,
    STAFF_RESET_VALID_FOR,
    Channel,
    ChannelState,
    MessageKind,
    MessageStatus,
    after_quiet_hours,
    compose,
    retry_at,
    subject_for,
)
from app.domain.organization import Module
from app.domain.portal import PortalError, Relation, Scope, link_is_active
from app.schemas.portal_schema import PortalPreferencesWrite
from app.services.account_mail import deliver
from app.services.audit_service import AuditService
from app.services.message_channels import Outgoing, channel_state, public_link
from app.services.organization_service import digest, modules_of
from app.services.portal_access import PortalEntry, active_links, audit_portal

BATCH = 500
QUIET = (21, 8)
RESET_EVERY = timedelta(minutes=5)
RECEIPT_TOLERANCE = timedelta(minutes=5)
_SCOPES = {
    MessageKind.APPOINTMENT_REMINDER: Scope.APPOINTMENTS,
    MessageKind.APPOINTMENT_CHANGED: Scope.APPOINTMENTS,
    MessageKind.CONTENT_RELEASED: Scope.DOCUMENTS,
}


def preferences(db: Session, account: PortalAccountModel) -> PortalPreferenceModel:
    """O que vale agora. Enquanto a pessoa não escolhe, tudo desligado e nada gravado."""

    return db.get(PortalPreferenceModel, account.id) or PortalPreferenceModel(
        account_id=account.id,
        institution_id=account.institution_id,
        by_email=False,
        by_sms=False,
        by_whatsapp=False,
        phone=None,
        timezone=db.get_one(InstitutionModel, account.institution_id).timezone,
        quiet_start=QUIET[0],
        quiet_end=QUIET[1],
    )


def channels_offered() -> dict[str, ChannelState]:
    """O que a tela pode prometer: entrega de verdade, simulação do ambiente local ou nada."""

    return {channel.value: channel_state(channel) for channel in Channel}


def save_preferences(
    db: Session, account: PortalAccountModel, payload: PortalPreferencesWrite
) -> PortalPreferenceModel:
    chosen = preferences(db, account)
    for channel, wanted in (
        (Channel.EMAIL, payload.by_email),
        (Channel.SMS, payload.by_sms),
        (Channel.WHATSAPP, payload.by_whatsapp),
    ):
        already = channel.value in _channels(chosen)
        if wanted and not already and channel_state(channel) is ChannelState.OFF:
            raise PortalError("channel_off", "A clínica não envia avisos por este canal.")
    before = _channels(chosen)
    if payload.phone != chosen.phone:
        chosen.phone_failed_at = None
    if payload.by_email and not chosen.by_email:
        # Desligar e ligar de novo é como a pessoa diz que a caixa voltou a funcionar.
        chosen.email_failed_at = None
    for name, value in payload.model_dump(exclude={"locale"}).items():
        setattr(chosen, name, value)
    if payload.locale:
        account.locale = payload.locale
    db.add(chosen)
    db.flush()
    audit_portal(
        db,
        "portal.preferences.changed",
        "portal_account",
        account.id,
        account=account,
        channels_before=before,
        channels_after=_channels(chosen),
    )
    return chosen


def _channels(chosen: PortalPreferenceModel) -> list[str]:
    options = (
        (Channel.EMAIL, chosen.by_email),
        (Channel.SMS, chosen.by_sms),
        (Channel.WHATSAPP, chosen.by_whatsapp),
    )
    return [channel.value for channel, wanted in options if wanted]


def _address(
    account: PortalAccountModel, chosen: PortalPreferenceModel, channel: Channel
) -> str | None:
    """`None` quando o endereço falta ou o canal já disse que ele não existe."""

    if channel is Channel.EMAIL:
        return None if chosen.email_failed_at else account.email
    return None if chosen.phone_failed_at else chosen.phone


@dataclass(frozen=True)
class PortalNotice:
    """O que sai da máquina, já fora do banco: nenhuma transação espera a resposta de ninguém."""

    message_id: int
    attempt: int
    outgoing: Outgoing


class MessageOutbox:
    def __init__(self, db: Session, institution_id: str, user: UserModel | None = None) -> None:
        self.db = db
        self.institution_id = institution_id
        self.user = user

    def is_open(self) -> bool:
        """Sem o portal, o aviso mandaria a pessoa a uma porta fechada."""

        institution = self.db.get(InstitutionModel, self.institution_id)
        return institution is not None and Module.PORTAL in modules_of(institution)

    # Entrada ------------------------------------------------------------------------------

    def notify(
        self,
        kind: MessageKind,
        patient_id: int,
        fact: str,
        *,
        only_self: bool = False,
        appointment: ClinicAppointmentModel | None = None,
        expires_at: datetime | None = None,
    ) -> int:
        """Põe na caixa um aviso para cada pessoa com vínculo e canal ligado."""

        if not self.is_open():
            return 0
        now = datetime.now(UTC)
        accounts = self.db.scalars(
            select(PortalAccountModel)
            .join(PortalLinkModel, PortalLinkModel.account_id == PortalAccountModel.id)
            .where(
                PortalLinkModel.patient_id == patient_id,
                PortalLinkModel.institution_id == self.institution_id,
                PortalLinkModel.revoked_at.is_(None),
            )
            .order_by(PortalAccountModel.id)
        ).unique()
        return sum(
            self._put(
                kind,
                account,
                channel,
                f"{kind}:{fact}:{account.id}:{channel}",
                patient_id=patient_id,
                appointment=appointment,
                expires_at=expires_at or now + KEEP_TRYING_FOR,
            )
            for account in accounts
            if self._still_reaches(account, patient_id, _SCOPES[kind], only_self)
            for channel in self._open_channels(account)
        )

    def notify_account(
        self, kind: MessageKind, account: PortalAccountModel, patient_id: int, fact: str
    ) -> int:
        """Resposta ao que uma pessoa enviou: só ela recebe."""

        if not self.is_open():
            return 0
        expires_at = datetime.now(UTC) + KEEP_TRYING_FOR
        return sum(
            self._put(
                kind,
                account,
                channel,
                f"{kind}:{fact}:{account.id}:{channel}",
                patient_id=patient_id,
                expires_at=expires_at,
            )
            for channel in self._open_channels(account)
        )

    def withdraw(self, kind: MessageKind, fact: str) -> None:
        """O fato deixou de valer antes do envio. `fact` é o começo da chave: tudo o que há dele."""

        self.db.execute(
            update(OutboundMessageModel)
            .where(
                OutboundMessageModel.institution_id == self.institution_id,
                OutboundMessageModel.status == MessageStatus.PENDING.value,
                OutboundMessageModel.idempotency_key.startswith(
                    f"{kind}:{fact}:", autoescape=True
                ),
            )
            .values(status=MessageStatus.CANCELLED.value, problem="no_longer_needed")
        )

    def _open_channels(self, account: PortalAccountModel) -> list[Channel]:
        chosen = preferences(self.db, account)
        return [
            channel
            for channel in map(Channel, _channels(chosen))
            if _address(account, chosen, channel)
            and channel_state(channel) is not ChannelState.OFF
        ]

    def _still_reaches(
        self, account: PortalAccountModel, patient_id: int, scope: Scope, only_self: bool
    ) -> bool:
        return account.blocked_at is None and any(
            link.patient_id == patient_id
            and scope in link.scopes
            and (not only_self or link.relation == Relation.SELF)
            for link in active_links(self.db, account)
        )

    def _put(
        self,
        kind: MessageKind,
        account: PortalAccountModel,
        channel: Channel,
        key: str,
        *,
        expires_at: datetime,
        patient_id: int | None = None,
        appointment: ClinicAppointmentModel | None = None,
    ) -> int:
        known = select(OutboundMessageModel.id).where(
            OutboundMessageModel.institution_id == self.institution_id,
            OutboundMessageModel.idempotency_key == key,
        )
        if self.db.scalar(known) is not None:
            return 0
        message = OutboundMessageModel(
            institution_id=self.institution_id,
            account_id=account.id,
            patient_id=patient_id,
            appointment_id=appointment.id if appointment else None,
            appointment_version=appointment.version if appointment else None,
            kind=kind.value,
            channel=channel.value,
            idempotency_key=key,
            due_at=datetime.now(UTC),
            expires_at=expires_at,
        )
        try:
            with self.db.begin_nested():
                self.db.add(message)
                self.db.flush()
        except IntegrityError:
            # Outro processo registrou o mesmo fato primeiro.
            return 0
        return 1

    # Saída --------------------------------------------------------------------------------

    def dispatch(self, checkpoint: Callable[[], None]) -> dict[str, int]:
        """Passa os lembretes vencidos para a caixa e tenta tudo o que já pode sair.

        `checkpoint` confirma a transação de quem chama depois de cada passo: se o processo cair, o
        que já saiu não sai de novo.
        """

        counts = Counter(sent=0, cancelled=0, postponed=0, failed=0, without_contact=0)
        if not self.is_open():
            return dict(counts)
        self._release_reminders(datetime.now(UTC), counts)
        checkpoint()
        # Depois dos lembretes: o que acabou de entrar na caixa já pode sair nesta passada.
        for _ in range(BATCH):
            step = self._claim(datetime.now(UTC))
            checkpoint()
            if step is None:
                break
            if isinstance(step, PortalNotice):
                reference, problem = deliver(step.outgoing)
                step = self._settle(step, reference, problem, datetime.now(UTC))
                checkpoint()
            counts[step] += 1
        self._audit("messages.dispatched", None, **counts)
        return dict(counts)

    def _release_reminders(self, now: datetime, counts: Counter[str]) -> None:
        for reminder in self.db.scalars(
            select(ClinicReminderModel)
            .where(
                ClinicReminderModel.institution_id == self.institution_id,
                ClinicReminderModel.status == "pending",
                ClinicReminderModel.due_at <= now,
            )
            .order_by(ClinicReminderModel.id)
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        ):
            record = self.db.get(ClinicAppointmentModel, reminder.appointment_id)
            if record is None or not _still_ahead(record, now):
                reminder.status = "cancelled"
                counts["cancelled"] += 1
                continue
            reminder.released_at = now
            if self.notify(
                MessageKind.APPOINTMENT_REMINDER,
                record.patient_id,
                f"{record.id}:{reminder.appointment_version}",
                appointment=record,
                expires_at=as_utc(record.starts_at),
            ):
                reminder.status = "released"
                continue
            reminder.status = "without_contact"
            # Só conta quando alguém combinou o lembrete: a clínica precisa ligar.
            counts["without_contact"] += record.reminder_opt_in

    def _claim(self, now: datetime) -> PortalNotice | str | None:
        """A próxima, com a tentativa já contada. Texto: o que foi decidido sem enviar."""

        message = self.db.scalar(
            select(OutboundMessageModel)
            .where(
                OutboundMessageModel.institution_id == self.institution_id,
                OutboundMessageModel.status == MessageStatus.PENDING.value,
                OutboundMessageModel.due_at <= now,
            )
            .order_by(OutboundMessageModel.id)
            .limit(1)
            .with_for_update(skip_locked=True, of=OutboundMessageModel)
            .execution_options(populate_existing=True)
        )
        if message is None:
            return None
        account = message.account
        chosen = preferences(self.db, account)
        channel, kind = Channel(message.channel), MessageKind(message.kind)
        reset = kind is MessageKind.PASSWORD_RESET
        address = account.email if reset else _address(account, chosen, channel)
        problem = self._reason_to_cancel(message, chosen, now, address)
        if problem is not None:
            message.status, message.problem = MessageStatus.CANCELLED.value, problem
            self.db.flush()
            return "cancelled"
        if not reset:
            allowed = after_quiet_hours(
                now, ZoneInfo(chosen.timezone), chosen.quiet_start, chosen.quiet_end
            )
            if allowed > now:
                message.due_at = allowed
                self.db.flush()
                return "postponed"
        message.attempts += 1
        # Se o processo cair durante o envio, a próxima tentativa espera este horário.
        message.due_at = retry_at(message.attempts, now) or as_utc(message.expires_at)
        key = message.idempotency_key + (f":{message.round}" if message.round else "")
        # Só o endereço novo da senha se perde se o envio falhar: uma nova tentativa gera outro.
        text = self._text(message, kind)
        settings_of_clinic = self.db.get(PortalSettingsModel, self.institution_id)
        subject = subject_for(
            account.locale, settings_of_clinic.sender_name if settings_of_clinic else None
        )
        self.db.flush()
        return PortalNotice(
            message.id, message.attempts, Outgoing(channel, address, text, key, subject)
        )

    def _settle(
        self, notice: PortalNotice, reference: str | None, problem: str | None, now: datetime
    ) -> str:
        """Guarda o resultado. Enquanto a mensagem saía, a clínica pode tê-la cancelado."""

        message = self.db.scalar(
            select(OutboundMessageModel)
            .where(
                OutboundMessageModel.id == notice.message_id,
                OutboundMessageModel.institution_id == self.institution_id,
                OutboundMessageModel.status == MessageStatus.PENDING.value,
                OutboundMessageModel.attempts == notice.attempt,
            )
            .with_for_update(of=OutboundMessageModel)
            .execution_options(populate_existing=True)
        )
        if message is None:
            return "sent" if problem is None else "cancelled"
        if problem is None:
            message.status, message.sent_at = MessageStatus.SENT.value, now
            message.provider_ref_sha256, message.problem = digest(reference or ""), None
            outcome = "sent"
        elif problem == "invalid_address" or retry_at(notice.attempt, now) is None:
            message.status, message.problem = MessageStatus.DEAD.value, problem
            if problem == "invalid_address":
                self._mark_address(message.account, Channel(message.channel), now)
            outcome = "failed"
        else:
            message.problem, outcome = problem, "postponed"
        self.db.flush()
        return outcome

    def _reason_to_cancel(
        self,
        message: OutboundMessageModel,
        chosen: PortalPreferenceModel,
        now: datetime,
        address: str | None,
    ) -> str | None:
        kind = MessageKind(message.kind)
        if as_utc(message.expires_at) <= now:
            return "expired"
        if channel_state(Channel(message.channel)) is ChannelState.OFF:
            return "channel_off"
        if message.account.blocked_at is not None or address is None:
            return "no_address"
        if kind is MessageKind.PASSWORD_RESET:
            return None
        if message.channel not in _channels(chosen):
            return "turned_off"
        if not any(
            link.patient_id == message.patient_id
            and (kind not in _SCOPES or _SCOPES[kind] in link.scopes)
            for link in active_links(self.db, message.account)
        ):
            return "access_ended"
        if kind is MessageKind.APPOINTMENT_REMINDER:
            record = self.db.get(ClinicAppointmentModel, message.appointment_id)
            if record is None or not _still_ahead(record, now):
                return "appointment_changed"
        return None

    def _text(self, message: OutboundMessageModel, kind: MessageKind) -> str:
        chosen = self.db.get(PortalSettingsModel, self.institution_id)
        starts_at = None
        if kind is MessageKind.APPOINTMENT_REMINDER:
            record = self.db.get_one(ClinicAppointmentModel, message.appointment_id)
            starts_at = as_utc(record.starts_at).astimezone(ZoneInfo(record.location.timezone))
        link = ""
        if kind is MessageKind.PASSWORD_RESET:
            token = PasswordReset(self.db).issue(message.account)
            link = public_link(f"/portal/{self.institution_id}/senha", token)
        return compose(
            kind,
            message.account.locale,
            sender=chosen.sender_name if chosen else None,
            starts_at=starts_at,
            link=link,
        )

    def _mark_address(
        self, account: PortalAccountModel, channel: Channel, now: datetime
    ) -> None:
        chosen = preferences(self.db, account)
        if channel is Channel.EMAIL:
            chosen.email_failed_at = now
        else:
            chosen.phone_failed_at = now
        self.db.add(chosen)

    # Equipe -------------------------------------------------------------------------------

    def listed(self, status: MessageStatus | None) -> list[dict[str, Any]]:
        statement = select(OutboundMessageModel).where(
            OutboundMessageModel.institution_id == self.institution_id
        )
        if status is not None:
            statement = statement.where(OutboundMessageModel.status == status.value)
        names = ("id", "kind", "channel", "status", "attempts", "problem", "due_at",
                 "created_at", "sent_at", "delivered_at")  # fmt: skip
        return [
            {**{name: getattr(item, name) for name in names}, "to": item.account.name}
            for item in self.db.scalars(
                statement.order_by(OutboundMessageModel.id.desc()).limit(200)
            )
        ]

    def retry(self, message_id: int) -> None:
        """Só depois que alguém olhou: volta para a caixa com as tentativas zeradas."""

        message = self.db.scalar(
            select(OutboundMessageModel)
            .where(
                OutboundMessageModel.id == message_id,
                OutboundMessageModel.institution_id == self.institution_id,
                OutboundMessageModel.status == MessageStatus.DEAD.value,
            )
            .with_for_update(of=OutboundMessageModel)
        )
        if message is None:
            raise PortalError("not_found", "Mensagem não encontrada ou que não falhou.")
        if message.problem == "invalid_address":
            raise PortalError(
                "address_must_change", "O endereço não existe. Ele precisa ser trocado antes."
            )
        # O canal não repete uma chave que já aceitou. Se ele nem respondeu, a chave fica: a
        # primeira tentativa pode ter saído.
        message.round += message.problem == "not_delivered"
        message.status, message.attempts = MessageStatus.PENDING.value, 0
        message.problem, message.due_at = None, datetime.now(UTC)
        message.expires_at = max(
            as_utc(message.expires_at), datetime.now(UTC) + timedelta(hours=1)
        )
        self._audit("messages.retried", message.id)

    def _audit(self, action: str, message_id: int | None, **details: object) -> None:
        AuditService(self.db).record_action(
            user=self.user,
            action=action,
            resource_type="outbound_message",
            resource_id=str(message_id or ""),
            status="success",
            details=details,
        )


def _still_ahead(record: ClinicAppointmentModel, now: datetime) -> bool:
    return record.status in RESCHEDULABLE and as_utc(record.starts_at) > now


# Avisos do canal ---------------------------------------------------------------------------------


def receipt_signature(secret: str, timestamp: str, body: bytes) -> str:
    signed = timestamp.encode() + b"." + body
    return hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()


def receipt_is_authentic(timestamp: str, signature: str, body: bytes, now: datetime) -> bool:
    """Sem segredo configurado, nenhum aviso é aceito. O horário assinado limita a repetição."""

    secret = settings.message_webhook_secret
    if not secret or not (timestamp.isascii() and timestamp.isdecimal() and len(timestamp) <= 12):
        return False
    if abs(now.timestamp() - int(timestamp)) > RECEIPT_TOLERANCE.total_seconds():
        return False
    expected = receipt_signature(secret, timestamp, body)
    return hmac.compare_digest(expected.encode(), signature.encode())


def record_receipt(db: Session, event_id: str, reference: str, status: str) -> bool:
    """`False` quando o aviso não é de uma mensagem conhecida ou já foi processado."""

    hashed = digest(reference)
    declare(db, token_sha256=hashed)
    message = db.scalar(
        select(OutboundMessageModel)
        .where(OutboundMessageModel.provider_ref_sha256 == hashed)
        .execution_options(populate_existing=True)
    )
    if message is None:
        return False
    act_for_institution(db, message.institution_id)
    declare(db, token_sha256=None)
    try:
        with db.begin_nested():
            db.add(
                MessageReceiptModel(
                    institution_id=message.institution_id,
                    message_id=message.id,
                    event_sha256=digest(event_id),
                    status=status,
                )
            )
            db.flush()
    except IntegrityError:
        return False
    db.refresh(message, with_for_update={"of": OutboundMessageModel})
    # Avisos podem chegar fora de ordem: o que foi entregue não volta a falhar.
    undelivered = message.status == MessageStatus.DEAD and message.problem == "not_delivered"
    if message.status != MessageStatus.SENT and not (undelivered and status == "delivered"):
        return True
    now = datetime.now(UTC)
    if status == "delivered":
        message.status, message.delivered_at = MessageStatus.DELIVERED.value, now
        message.problem = None
        return True
    message.status = MessageStatus.DEAD.value
    message.problem = "invalid_address" if status == "invalid_address" else "not_delivered"
    if status == "invalid_address":
        outbox = MessageOutbox(db, message.institution_id)
        outbox._mark_address(message.account, Channel(message.channel), now)
    return True


# Senha -------------------------------------------------------------------------------------------


class PasswordReset:
    def __init__(self, db: Session) -> None:
        self.db = db

    def request(self, institution_id: str, email: str) -> None:
        """Não diz se a conta existe: quem pede recebe sempre a mesma resposta."""

        account = PortalEntry(self.db).find(institution_id, email)
        if account is None or account.blocked_at is not None:
            return
        now = datetime.now(UTC)
        recent = self.db.scalar(
            select(OutboundMessageModel.id).where(
                OutboundMessageModel.account_id == account.id,
                OutboundMessageModel.kind == MessageKind.PASSWORD_RESET.value,
                OutboundMessageModel.created_at > now - RESET_EVERY,
            )
        )
        if recent is not None:
            return
        MessageOutbox(self.db, account.institution_id)._put(
            MessageKind.PASSWORD_RESET,
            account,
            Channel.EMAIL,
            f"{MessageKind.PASSWORD_RESET}:{account.id}:{int(now.timestamp())}",
            expires_at=now + RESET_VALID_FOR,
        )
        audit_portal(
            self.db, "portal.password.requested", "portal_account", account.id, account=account
        )

    def issue(self, account: PortalAccountModel, user: UserModel | None = None) -> str:
        """O endereço novo derruba o anterior."""

        now = datetime.now(UTC)
        self._close(account.id, now)
        token = secrets.token_urlsafe(32)
        self.db.add(
            PortalPasswordResetModel(
                institution_id=account.institution_id,
                account_id=account.id,
                token_sha256=digest(token),
                created_by_user_id=user.id if user else None,
                expires_at=now + (STAFF_RESET_VALID_FOR if user else RESET_VALID_FOR),
            )
        )
        self.db.flush()
        return token

    def issue_at_the_desk(self, link_id: int, user: UserModel) -> str:
        """Para quem perdeu a senha e não recebe e-mail. A pessoa vê depois que isto aconteceu."""

        link = self.db.scalar(
            select(PortalLinkModel).where(
                PortalLinkModel.id == link_id,
                PortalLinkModel.institution_id == user.institution_id,
            )
        )
        if (
            link is None
            or link.account.blocked_at is not None
            or not link_is_active(link.valid_until, link.revoked_at, datetime.now(UTC))
        ):
            raise PortalError("access_not_found", "Acesso não encontrado ou já encerrado.")
        token = self.issue(link.account, user)
        audit_portal(
            self.db,
            "portal.password.link_created",
            "portal_account",
            link.account_id,
            user=user,
            patient_id=link.patient_id,
        )
        return token

    def finish(self, token: str, password: str) -> None:
        hashed = digest(token)
        declare(self.db, token_sha256=hashed)
        now = datetime.now(UTC)
        reset = self.db.scalar(
            select(PortalPasswordResetModel)
            .where(PortalPasswordResetModel.token_sha256 == hashed)
            .with_for_update()
        )
        invalid = PortalError("reset_invalid", "Endereço inválido, usado ou vencido. Peça outro.")
        if reset is None or reset.used_at is not None or as_utc(reset.expires_at) <= now:
            raise invalid
        act_for_institution(self.db, reset.institution_id)
        declare(self.db, token_sha256=None)
        institution = self.db.get(InstitutionModel, reset.institution_id)
        account = self.db.get(PortalAccountModel, reset.account_id)
        if (
            account is None
            or account.blocked_at is not None
            or Module.PORTAL not in modules_of(institution)
        ):
            raise invalid
        account.hashed_password = hash_password(password)
        account.password_changed_at = now
        if reset.created_by_user_id is not None:
            account.password_reset_by_clinic_at = now
        elif channel_state(Channel.EMAIL) is ChannelState.REAL:
            account.email_confirmed_at = account.email_confirmed_at or now
        self.cancel(account)
        self.db.execute(
            update(PortalSessionModel)
            .where(
                PortalSessionModel.account_id == account.id,
                PortalSessionModel.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        audit_portal(
            self.db,
            "portal.password.reset",
            "portal_account",
            account.id,
            account=account,
            by_staff=reset.created_by_user_id is not None,
        )

    def cancel(self, account: PortalAccountModel) -> None:
        """A senha mudou: nenhum endereço pedido ou entregue antes continua valendo."""

        self._close(account.id, datetime.now(UTC))
        MessageOutbox(self.db, account.institution_id).withdraw(
            MessageKind.PASSWORD_RESET, str(account.id)
        )

    def _close(self, account_id: int, now: datetime) -> None:
        self.db.execute(
            update(PortalPasswordResetModel)
            .where(
                PortalPasswordResetModel.account_id == account_id,
                PortalPasswordResetModel.used_at.is_(None),
            )
            .values(used_at=now)
        )
