"""Mensagens: avisos ao paciente, avisos do canal, troca de senha e e-mails de conta."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.portal_models import PortalAccountModel
from app.database.session import Base


def _now() -> datetime:
    return datetime.now(UTC)


class PortalPreferenceModel(Base):
    """Sem linha aqui, a pessoa não recebe nada: silêncio é o padrão, e mudar é escolha dela."""

    __tablename__ = "portal_preferences"

    account_id: Mapped[int] = mapped_column(ForeignKey("portal_accounts.id"), primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    by_email: Mapped[bool] = mapped_column(default=False, nullable=False)
    by_sms: Mapped[bool] = mapped_column(default=False, nullable=False)
    by_whatsapp: Mapped[bool] = mapped_column(default=False, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    quiet_start: Mapped[int] = mapped_column(Integer, nullable=False)
    quiet_end: Mapped[int] = mapped_column(Integer, nullable=False)
    # O canal disse que o endereço não existe. Trocar o telefone limpa.
    email_failed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    phone_failed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False
    )


class OutboundMessageModel(Base):
    """Caixa de saída. A chave única impede que o mesmo fato vire duas mensagens."""

    __tablename__ = "outbound_messages"
    __table_args__ = (
        UniqueConstraint("institution_id", "idempotency_key"),
        Index("ix_outbound_messages_due", "institution_id", "status", "due_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("portal_accounts.id"), nullable=False, index=True
    )
    patient_id: Mapped[int | None] = mapped_column(ForeignKey("patients.id"), nullable=True)
    appointment_id: Mapped[int | None] = mapped_column(
        ForeignKey("clinic_appointments.id"), nullable=True
    )
    appointment_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Sobe quando o canal aceitou, não entregou e alguém mandou de novo: sem isto, ele ignoraria.
    round: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Por que parou: um código, nunca o texto do fornecedor.
    problem: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # O aviso do canal prova conhecer a mensagem por este hash, como convite e sessão.
    provider_ref_sha256: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    account: Mapped[PortalAccountModel] = relationship(lazy="joined")


class AccountMailModel(Base):
    """Convite, senha nova e confirmação. Sai uma vez e esquece o endereço secreto."""

    __tablename__ = "account_mails"
    __table_args__ = (Index("ix_account_mails_due", "institution_id", "status", "due_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(ForeignKey("institutions.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    address: Mapped[str] = mapped_column(String(220), nullable=False)
    locale: Mapped[str] = mapped_column(String(10), nullable=False)
    # Convite ou pessoa de que trata. Serve para cancelar o que deixou de valer.
    reference: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    # Cifrado, e apagado quando a mensagem sai ou é desistida.
    link_encrypted: Mapped[str | None] = mapped_column(String(600), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    problem: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MessageReceiptModel(Base):
    """Aviso já processado. Repetido, não muda nada."""

    __tablename__ = "message_receipts"
    __table_args__ = (UniqueConstraint("institution_id", "event_sha256"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False)
    message_id: Mapped[int] = mapped_column(
        ForeignKey("outbound_messages.id"), nullable=False, index=True
    )
    event_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )


class PortalPasswordResetModel(Base):
    """Endereço de uso único para criar senha nova. O código não fica guardado."""

    __tablename__ = "portal_password_resets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("portal_accounts.id"), nullable=False, index=True
    )
    token_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    # Quem da equipe gerou; vazio quando a própria pessoa pediu.
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
