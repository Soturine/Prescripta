"""Assinatura do Prescripta por organização. Sem ligação com o financeiro da clínica.

Nada de cartão nem de conta bancária passa por aqui: o pagamento acontece na página do fornecedor.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def _now() -> datetime:
    return datetime.now(UTC)


def _moment(*, nullable: bool = False) -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True), default=None if nullable else _now, nullable=nullable
    )


class BillingPriceModel(Base):
    """Preço que quem opera a instalação definiu. Não muda: aposenta-se e cria-se outro."""

    __tablename__ = "billing_prices"
    __table_args__ = (
        CheckConstraint("amount > 0 AND trial_days >= 0", name="ck_billing_price_amount"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan: Mapped[str] = mapped_column(String(40), nullable=False)
    interval: Mapped[str] = mapped_column(String(10), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    trial_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = _moment()
    retired_at: Mapped[datetime | None] = _moment(nullable=True)


class BillingCheckoutModel(Base):
    """Ida à página de pagamento. Voltar dela não prova nada: só o fornecedor confirma."""

    __tablename__ = "billing_checkouts"
    __table_args__ = (UniqueConstraint("institution_id", "idempotency_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(
        ForeignKey("institutions.id"), nullable=False, index=True
    )
    price_id: Mapped[int] = mapped_column(ForeignKey("billing_prices.id"), nullable=False)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_ref_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    url: Mapped[str] = mapped_column(String(2000), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = _moment()


class BillingSubscriptionModel(Base):
    """Cópia do que o fornecedor respondeu na última consulta. A mais nova é a que vale."""

    __tablename__ = "billing_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(
        ForeignKey("institutions.id"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_ref_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    price_id: Mapped[int] = mapped_column(ForeignKey("billing_prices.id"), nullable=False)
    pending_price_id: Mapped[int | None] = mapped_column(
        ForeignKey("billing_prices.id"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    cancelling: Mapped[bool] = mapped_column(nullable=False)
    late_since: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = _moment()
    synced_at: Mapped[datetime] = _moment()

    price: Mapped[BillingPriceModel] = relationship(foreign_keys=[price_id], lazy="joined")
    pending_price: Mapped[BillingPriceModel | None] = relationship(
        foreign_keys=[pending_price_id], lazy="joined"
    )


class BillingInvoiceModel(Base):
    """Fatura da assinatura, como o fornecedor informou. Não é nota fiscal."""

    __tablename__ = "billing_invoices"
    __table_args__ = (UniqueConstraint("subscription_id", "provider_ref"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(
        ForeignKey("institutions.id"), nullable=False, index=True
    )
    subscription_id: Mapped[int] = mapped_column(
        ForeignKey("billing_subscriptions.id"), nullable=False
    )
    provider_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    issued_on: Mapped[date] = mapped_column(Date, nullable=False)
    paid_on: Mapped[date | None] = mapped_column(Date, nullable=True)


class BillingEventModel(Base):
    """Aviso recebido, sem o corpo. O par fornecedor e identificador impede tratar duas vezes."""

    __tablename__ = "billing_events"
    __table_args__ = (UniqueConstraint("provider", "event_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(255), nullable=False)
    subscription_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    repeats: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    problem: Mapped[str | None] = mapped_column(String(40), nullable=True)
    received_at: Mapped[datetime] = _moment()
    handled_at: Mapped[datetime | None] = _moment(nullable=True)


class BillingSimulatedModel(Base):
    """O lado do fornecedor de mentira: páginas de pagamento, assinaturas e pedidos repetidos."""

    __tablename__ = "billing_simulated"

    ref: Mapped[str] = mapped_column(String(255), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    data: Mapped[dict] = mapped_column(JSON, nullable=False)
