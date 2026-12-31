"""Dinheiro da clínica. A assinatura do Prescripta fica em `billing_models`, sem ligação com isto.

O livro (`finance_entries` e `finance_postings`) só recebe linhas. O que já foi baixado em cada
cobrança ou conta fica também na própria linha, para a trava e a regra do banco valerem juntas.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.clinic_models import ClinicAppointmentModel, ClinicServiceModel
from app.database.models import PatientModel, UserModel
from app.database.session import Base


def _now() -> datetime:
    return datetime.now(UTC)


def _moment() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=_now, nullable=False)


def _author() -> Mapped[int]:
    return mapped_column(ForeignKey("users.id"), nullable=False)


class FinanceSettingsModel(Base):
    """Uma linha por organização. A moeda não muda depois do primeiro lançamento."""

    __tablename__ = "finance_settings"

    institution_id: Mapped[str] = mapped_column(ForeignKey("institutions.id"), primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # Sequência de cobranças e recibos, sem buraco: avança com a linha travada.
    last_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    closed_through: Mapped[date | None] = mapped_column(Date, nullable=True)


class FinancePriceModel(Base):
    __tablename__ = "finance_prices"
    __table_args__ = (
        UniqueConstraint("service_id", "valid_from"),
        CheckConstraint("amount >= 0", name="ck_finance_price_amount"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("clinic_services.id"), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    created_by_user_id: Mapped[int] = _author()
    created_at: Mapped[datetime] = _moment()

    service: Mapped[ClinicServiceModel] = relationship(lazy="joined")


class FinanceChargeModel(Base):
    """O que alguém deve à clínica. `settled` soma pagamentos, crédito usado e abatimentos."""

    __tablename__ = "finance_charges"
    __table_args__ = (
        UniqueConstraint("institution_id", "number"),
        CheckConstraint(
            "total > 0 AND settled >= 0 AND settled <= total", name="ck_finance_charge_balance"
        ),
        CheckConstraint(
            "cancelled_at IS NULL OR settled = 0", name="ck_finance_charge_cancelled"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    patient_id: Mapped[int | None] = mapped_column(
        ForeignKey("patients.id"), nullable=True, index=True
    )
    # Quem paga pode não ser o paciente. O nome fica como estava no dia.
    payer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    settled: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    issued_on: Mapped[date] = mapped_column(Date, nullable=False)
    due_on: Mapped[date] = mapped_column(Date, nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by_user_id: Mapped[int] = _author()
    created_at: Mapped[datetime] = _moment()

    patient: Mapped[PatientModel | None] = relationship(lazy="joined")
    lines: Mapped[list[FinanceChargeLineModel]] = relationship(
        back_populates="charge", order_by="FinanceChargeLineModel.id", lazy="selectin"
    )


class FinanceChargeLineModel(Base):
    __tablename__ = "finance_charge_lines"
    __table_args__ = (
        CheckConstraint(
            "quantity > 0 AND unit_amount >= 0 AND discount >= 0 "
            "AND total = quantity * unit_amount - discount AND total >= 0",
            name="ck_finance_line_total",
        ),
        # Cancelar a cobrança solta o atendimento, que pode ser cobrado de novo.
        Index(
            "uq_finance_line_appointment",
            "appointment_id",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
            sqlite_where=text("released_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    charge_id: Mapped[int] = mapped_column(
        ForeignKey("finance_charges.id"), nullable=False, index=True
    )
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("clinic_services.id"), nullable=True
    )
    appointment_id: Mapped[int | None] = mapped_column(
        ForeignKey("clinic_appointments.id"), nullable=True
    )
    description: Mapped[str] = mapped_column(String(160), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    charge: Mapped[FinanceChargeModel] = relationship(back_populates="lines")
    appointment: Mapped[ClinicAppointmentModel | None] = relationship()
    service: Mapped[ClinicServiceModel | None] = relationship()


class FinanceBillModel(Base):
    """O que a clínica deve: uma despesa ou o repasse a quem atendeu."""

    __tablename__ = "finance_bills"
    __table_args__ = (
        CheckConstraint(
            "total > 0 AND settled >= 0 AND settled <= total", name="ck_finance_bill_balance"
        ),
        CheckConstraint("cancelled_at IS NULL OR settled = 0", name="ck_finance_bill_cancelled"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    payee_name: Mapped[str] = mapped_column(String(160), nullable=False)
    practitioner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str | None] = mapped_column(String(160), nullable=True)
    total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    settled: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    issued_on: Mapped[date] = mapped_column(Date, nullable=False)
    due_on: Mapped[date] = mapped_column(Date, nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by_user_id: Mapped[int] = _author()
    created_at: Mapped[datetime] = _moment()


class FinanceEntryModel(Base):
    """Um fato do livro. Corrigir é criar outro, que aponta para este em `reverses_id`."""

    __tablename__ = "finance_entries"
    __table_args__ = (
        UniqueConstraint("institution_id", "idempotency_key"),
        CheckConstraint("amount > 0", name="ck_finance_entry_amount"),
        Index("ix_finance_entries_day", "institution_id", "occurred_on"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False)
    charge_id: Mapped[int | None] = mapped_column(
        ForeignKey("finance_charges.id"), nullable=True, index=True
    )
    bill_id: Mapped[int | None] = mapped_column(
        ForeignKey("finance_bills.id"), nullable=True, index=True
    )
    patient_id: Mapped[int | None] = mapped_column(
        ForeignKey("patients.id"), nullable=True, index=True
    )
    reverses_id: Mapped[int | None] = mapped_column(
        ForeignKey("finance_entries.id"), nullable=True, index=True
    )
    method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Número do recibo interno. Não é documento fiscal.
    receipt_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    request_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by_user_id: Mapped[int] = _author()
    created_at: Mapped[datetime] = _moment()

    postings: Mapped[list[FinancePostingModel]] = relationship(
        back_populates="entry", order_by="FinancePostingModel.id", lazy="selectin"
    )
    author: Mapped[UserModel] = relationship(foreign_keys=[created_by_user_id], lazy="joined")


class FinancePostingModel(Base):
    __tablename__ = "finance_postings"
    __table_args__ = (
        UniqueConstraint("entry_id", "account"),
        CheckConstraint("amount <> 0", name="ck_finance_posting_amount"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("finance_entries.id"), nullable=False)
    account: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)

    entry: Mapped[FinanceEntryModel] = relationship(back_populates="postings")


class FinancePackageModel(Base):
    """Sessões compradas juntas. O dinheiro está na cobrança; aqui só se conta sessão."""

    __tablename__ = "finance_packages"
    __table_args__ = (
        CheckConstraint(
            "sessions > 0 AND used >= 0 AND used <= sessions", name="ck_finance_package_used"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False, index=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("clinic_services.id"), nullable=False)
    charge_id: Mapped[int] = mapped_column(ForeignKey("finance_charges.id"), nullable=False)
    sessions: Mapped[int] = mapped_column(Integer, nullable=False)
    used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = _moment()

    service: Mapped[ClinicServiceModel] = relationship(lazy="joined")
    patient: Mapped[PatientModel] = relationship(lazy="joined")
    charge: Mapped[FinanceChargeModel] = relationship(lazy="joined")


class FinancePackageUseModel(Base):
    __tablename__ = "finance_package_uses"
    __table_args__ = (
        Index(
            "uq_finance_package_use",
            "appointment_id",
            unique=True,
            postgresql_where=text("returned_at IS NULL"),
            sqlite_where=text("returned_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    package_id: Mapped[int] = mapped_column(
        ForeignKey("finance_packages.id"), nullable=False, index=True
    )
    appointment_id: Mapped[int] = mapped_column(
        ForeignKey("clinic_appointments.id"), nullable=False
    )
    created_by_user_id: Mapped[int] = _author()
    created_at: Mapped[datetime] = _moment()
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    appointment: Mapped[ClinicAppointmentModel] = relationship(lazy="joined")


class FinancePayoutRuleModel(Base):
    """Quanto do atendimento vai para quem atendeu. Sem serviço, vale para todos."""

    __tablename__ = "finance_payout_rules"
    __table_args__ = (
        CheckConstraint("percent >= 0 AND percent <= 100", name="ck_finance_payout_percent"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    practitioner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("clinic_services.id"), nullable=True
    )
    percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    created_by_user_id: Mapped[int] = _author()
    created_at: Mapped[datetime] = _moment()

    practitioner: Mapped[UserModel] = relationship(foreign_keys=[practitioner_id], lazy="joined")
    service: Mapped[ClinicServiceModel | None] = relationship(lazy="joined")


class FinancePayoutItemModel(Base):
    """Uma linha paga entra em um repasse só. Se o dinheiro voltou, o próximo desconta."""

    __tablename__ = "finance_payout_items"
    __table_args__ = (
        Index("ix_finance_payout_items_line", "line_id"),
        Index("ix_finance_payout_items_bill", "bill_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bill_id: Mapped[int] = mapped_column(ForeignKey("finance_bills.id"), nullable=False)
    line_id: Mapped[int] = mapped_column(ForeignKey("finance_charge_lines.id"), nullable=False)
    # Em pacote, cada sessão usada tem o seu profissional.
    use_id: Mapped[int | None] = mapped_column(
        ForeignKey("finance_package_uses.id"), nullable=True
    )
    base_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    # Negativo quando desconta um repasse anterior.
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)

    line: Mapped[FinanceChargeLineModel] = relationship(lazy="joined")


class FinanceStatementLineModel(Base):
    """Linha do extrato que alguém trouxe do banco. Só uma pessoa liga ao lançamento."""

    __tablename__ = "finance_statement_lines"
    __table_args__ = (
        UniqueConstraint("institution_id", "line_sha256"),
        UniqueConstraint("entry_id"),
        CheckConstraint("amount <> 0", name="ck_finance_statement_amount"),
        CheckConstraint(
            "entry_id IS NULL OR ignored_reason IS NULL", name="ck_finance_statement_outcome"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    line_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    # Qual conta do banco, quando a clínica tem mais de uma. Vazio também vale.
    account: Mapped[str] = mapped_column(String(60), nullable=False)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    entry_id: Mapped[int | None] = mapped_column(ForeignKey("finance_entries.id"), nullable=True)
    ignored_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    decided_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = _moment()

    entry: Mapped[FinanceEntryModel | None] = relationship(lazy="joined")


class FinanceClosingModel(Base):
    """Retrato do livro ao fechar. Reabrir não apaga o retrato."""

    __tablename__ = "finance_closings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    through: Mapped[date] = mapped_column(Date, nullable=False)
    previous_through: Mapped[date | None] = mapped_column(Date, nullable=True)
    entries: Mapped[int] = mapped_column(Integer, nullable=False)
    ledger_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    closed_by_user_id: Mapped[int] = _author()
    created_at: Mapped[datetime] = _moment()
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reopened_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reopen_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)

    closed_by: Mapped[UserModel] = relationship(foreign_keys=[closed_by_user_id], lazy="joined")
