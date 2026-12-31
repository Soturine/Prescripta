"""Contratos do financeiro. Todo valor é inteiro na menor unidade da moeda da organização."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.domain.finance import MAX_AMOUNT, EntryKind, Method
from app.schemas.clinic_schema import ScheduleDate, StrictModel, UtcDatetime

Amount = Annotated[int, Field(gt=0, le=MAX_AMOUNT)]
Price = Annotated[int, Field(ge=0, le=MAX_AMOUNT)]
Percent = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)]
Reason = Annotated[str, Field(min_length=3, max_length=200)]
Reference = Annotated[str, Field(max_length=120)]
Currency = Literal["BRL", "EUR", "USD", "GBP", "ARS", "CLP", "PYG", "UYU", "MXN"]
ChargeState = Literal["open", "partial", "paid", "overdue", "cancelled"]


class FinanceSettingsRead(BaseModel):
    currency: Currency
    closed_through: date | None
    # A moeda trava no primeiro lançamento.
    currency_locked: bool


class FinanceSettingsWrite(StrictModel):
    currency: Currency


class PriceWrite(StrictModel):
    service_id: int
    amount: Price
    valid_from: ScheduleDate


class PriceRead(BaseModel):
    id: int
    service_id: int
    service_name: str
    amount: int
    valid_from: date


class ChargeLineWrite(StrictModel):
    """Com atendimento, o serviço e o preço saem dele. Sem preço informado, vale a tabela."""

    appointment_id: int | None = None
    service_id: int | None = None
    description: str | None = Field(default=None, max_length=160)
    quantity: int = Field(default=1, ge=1, le=1_000)
    unit_amount: Price | None = None
    discount: Price = 0


class ChargeCreate(StrictModel):
    patient_id: int | None = None
    payer_name: str | None = Field(default=None, min_length=2, max_length=160)
    due_on: ScheduleDate
    issued_on: ScheduleDate | None = None
    lines: list[ChargeLineWrite] = Field(min_length=1, max_length=100)


class Settlement(StrictModel):
    amount: Amount
    method: Method
    reference: Reference | None = None
    occurred_on: ScheduleDate | None = None


class Movement(StrictModel):
    """Crédito, abatimento ou estorno: move saldo sem escolher outro meio."""

    amount: Amount
    reason: Reason | None = None
    occurred_on: ScheduleDate | None = None


class Explained(StrictModel):
    reason: Reason


class ChargeLineRead(BaseModel):
    id: int
    service_id: int | None
    appointment_id: int | None
    description: str
    quantity: int
    unit_amount: int
    discount: int
    total: int


class EntryRead(BaseModel):
    id: int
    kind: EntryKind
    # Já com sinal: estorno e correção aparecem negativos.
    effect: int
    method: Method | None
    reference: str | None
    reason: str | None
    occurred_on: date
    receipt_number: int | None
    reverses_id: int | None
    refundable: int
    undoable: bool
    author_name: str
    created_at: UtcDatetime


class ChargeSummary(BaseModel):
    id: int
    number: int
    patient_id: int | None
    payer_name: str
    total: int
    left: int
    state: ChargeState
    issued_on: date
    due_on: date


class ChargeRead(ChargeSummary):
    lines: list[ChargeLineRead]
    entries: list[EntryRead]
    package_id: int | None
    # Crédito do paciente que pode abater esta cobrança.
    credit: int


class Billable(BaseModel):
    """Atendimento que ainda não foi cobrado nem usou pacote."""

    appointment_id: int
    patient_id: int
    patient_name: str
    service_id: int
    service_name: str
    practitioner_name: str
    starts_at: UtcDatetime
    timezone: str
    price: int | None
    package_id: int | None


class PatientMoney(BaseModel):
    patient_id: int
    patient_name: str
    credit: int
    open: int
    entries: list[EntryRead]


class PackageCreate(StrictModel):
    patient_id: int
    service_id: int
    sessions: int = Field(ge=2, le=200)
    unit_amount: Price | None = None
    discount: Price = 0
    due_on: ScheduleDate
    expires_on: ScheduleDate | None = None


class AppointmentChoice(StrictModel):
    appointment_id: int


class PackageUseRead(BaseModel):
    id: int
    appointment_id: int
    starts_at: UtcDatetime
    practitioner_name: str


class PackageRead(BaseModel):
    id: int
    patient_id: int
    patient_name: str
    service_id: int
    service_name: str
    charge_id: int
    charge_state: ChargeState
    sessions: int
    used: int
    expires_on: date | None
    closed: bool
    uses: list[PackageUseRead]


class BillCreate(StrictModel):
    payee_name: str = Field(min_length=2, max_length=160)
    category: Literal["rent", "utilities", "supplies", "services", "taxes", "equipment", "other"]
    description: str | None = Field(default=None, max_length=160)
    amount: Amount
    due_on: ScheduleDate
    issued_on: ScheduleDate | None = None


class PayoutItemRead(BaseModel):
    line_id: int
    use_id: int | None
    starts_at: UtcDatetime
    service_name: str
    patient_name: str
    base_amount: int
    percent: Decimal
    # Negativo quando desconta um repasse cujo dinheiro voltou ao paciente.
    amount: int


class BillRead(BaseModel):
    id: int
    kind: Literal["expense", "payout"]
    payee_name: str
    category: str
    description: str | None
    total: int
    left: int
    state: ChargeState
    issued_on: date
    due_on: date
    entries: list[EntryRead] = []
    items: list[PayoutItemRead] = []


class FinancePractitioner(BaseModel):
    id: int
    name: str
    active: bool


class PayoutRuleWrite(StrictModel):
    practitioner_id: int
    service_id: int | None = None
    percent: Percent
    valid_from: ScheduleDate


class PayoutRuleRead(BaseModel):
    id: int
    practitioner_id: int
    practitioner_name: str
    service_id: int | None
    service_name: str | None
    percent: Decimal
    valid_from: date


class PayoutPreview(BaseModel):
    practitioner_id: int
    practitioner_name: str
    through: date
    total: int
    items: list[PayoutItemRead]
    # Atendimentos pagos sem regra de repasse: ficam de fora até alguém decidir.
    without_rule: int


class PayoutCreate(StrictModel):
    practitioner_id: int
    through: ScheduleDate
    due_on: ScheduleDate
    # O que a pessoa viu na prévia. Se mudou, ela confere de novo.
    expected_total: Amount
    issued_on: ScheduleDate | None = None


class StatementImport(StrictModel):
    content: str = Field(min_length=1, max_length=500_000)
    account: str = Field(default="", max_length=60)


class StatementImported(BaseModel):
    added: int
    repeated: int


class StatementCandidate(BaseModel):
    entry_id: int
    occurred_on: date
    kind: EntryKind
    method: Method | None
    party: str
    days_apart: int


class StatementLineRead(BaseModel):
    id: int
    occurred_on: date
    amount: int
    description: str
    account: str
    status: Literal["waiting", "matched", "ignored"]
    ignored_reason: str | None
    entry_id: int | None
    candidates: list[StatementCandidate]


class StatementMatch(StrictModel):
    entry_id: int


class ClosingCreate(StrictModel):
    through: ScheduleDate


class ClosingRead(BaseModel):
    id: int
    through: date
    entries: int
    ledger_sha256: str
    closed_by_name: str
    created_at: UtcDatetime
    reopened_at: UtcDatetime | None
    reopen_reason: str | None


class FinanceProblem(BaseModel):
    kind: Literal["unbalanced_entry", "charge_differs", "bill_differs", "closing_differs"]
    id: int


class ReportPart(BaseModel):
    key: str
    label: str | None = None
    amount: int


class FinanceReport(BaseModel):
    currency: Currency
    since: date
    until: date
    charged: int
    adjusted: int
    received: int
    refunded: int
    spent: int
    paid_out: int
    credit_held: int
    # Situação de hoje, não do período.
    open: int
    overdue: int
    owed: int
    by_method: list[ReportPart]
    by_service: list[ReportPart]
    by_month: list[ReportPart]


class ReceiptRead(BaseModel):
    """Recibo interno. Não é nota fiscal nem documento com validade tributária."""

    number: int
    institution_name: str
    currency: Currency
    payer_name: str
    amount: int
    refunded: int
    method: Method
    occurred_on: date
    charge_number: int | None
    lines: list[ChargeLineRead]
    issued_by: str
