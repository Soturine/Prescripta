"""Contratos da assinatura. Valores inteiros na menor unidade da moeda."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.domain.billing import Interval, Status
from app.schemas.clinic_schema import StrictModel, UtcDatetime
from app.schemas.finance_schema import Amount, Currency


class BillingPriceCreate(StrictModel):
    plan: str = Field(max_length=40)
    interval: Interval
    currency: Currency
    amount: Amount
    trial_days: int = Field(default=0, ge=0, le=90)


class BillingPriceRead(BaseModel):
    id: int
    plan: str
    interval: Interval
    currency: str
    amount: int
    trial_days: int
    retired: bool


class PlanOption(BillingPriceRead):
    """O que muda se a organização escolher este preço. Nada é apagado em nenhum caso."""

    current: bool
    # Módulos que deixam de aparecer e limites que já estão passados.
    loses: list[str]
    over: list[str]


class InvoiceRead(BaseModel):
    id: int
    status: str
    amount: int
    currency: str
    issued_on: date
    paid_on: date | None


class SubscriptionState(BaseModel):
    price: BillingPriceRead
    pending_price: BillingPriceRead | None
    status: Status
    period_end: date
    cancelling: bool
    late_since: date | None
    # Depois deste dia a organização só lê e exporta.
    writes_until: date | None
    synced_at: UtcDatetime


class SubscriptionRead(BaseModel):
    provider: Literal["off", "simulated", "stripe"]
    subscription: SubscriptionState | None
    # Foi à página de pagamento e o fornecedor ainda não confirmou.
    waiting_checkout: str | None
    trial_available: bool
    options: list[PlanOption]
    invoices: list[InvoiceRead]


class PriceChoice(StrictModel):
    price_id: int


class CheckoutRead(BaseModel):
    # Vazio quando uma página anterior já tinha sido paga: a assinatura já vale.
    url: str | None


class PaymentPageRead(BaseModel):
    url: str


class SimulatedCheckout(BaseModel):
    status: str
    plan: str
    interval: Interval
    currency: str
    amount: int
    trial_days: int


class SimulatedPayment(StrictModel):
    outcome: Literal["paid", "declined"]


class NoticeAnswer(BaseModel):
    received: Literal[True] = True


class BillingEventRead(BaseModel):
    id: int
    provider: str
    kind: str
    attempts: int
    repeats: int
    problem: str | None
    received_at: UtcDatetime
    handled_at: UtcDatetime | None


class ReconciliationRead(BaseModel):
    checked: int
    changed: int
    unavailable: int


class PlatformSubscriptionRead(BaseModel):
    institution_id: str
    institution_name: str
    price: BillingPriceRead
    status: Status
    period_end: date
    cancelling: bool
