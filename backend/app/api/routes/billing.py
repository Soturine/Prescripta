"""Assinatura do Prescripta: quem assina, o aviso do fornecedor e quem opera a instalação."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.pagination import PageParams
from app.api.raw_body import signed_body
from app.core.auth import require_capabilities, require_operator
from app.database.billing_models import (
    BillingCheckoutModel,
    BillingInvoiceModel,
    BillingSubscriptionModel,
)
from app.database.models import UserModel
from app.database.session import DbSession
from app.database.tenancy import acting_for
from app.domain.billing import BillingError
from app.domain.user import Capability
from app.schemas.billing_schema import (
    BillingEventRead,
    BillingPriceCreate,
    BillingPriceRead,
    CheckoutRead,
    NoticeAnswer,
    PaymentPageRead,
    PlatformSubscriptionRead,
    PriceChoice,
    ReconciliationRead,
    SimulatedCheckout,
    SimulatedPayment,
    SubscriptionRead,
)
from app.services.billing_providers import SimulatedProvider, provider_for
from app.services.organization_service import OrganizationService
from app.services.subscription_service import (
    SubscriptionNotices,
    SubscriptionPlatform,
    SubscriptionService,
    current,
)

router = APIRouter(prefix="/subscription", tags=["subscription"])
webhook_router = APIRouter(prefix="/billing", tags=["subscription"])
platform_router = APIRouter(prefix="/platform/billing", tags=["platform"])
Subscriber = Annotated[UserModel, Depends(require_capabilities(Capability.SUBSCRIPTION_MANAGE))]
Operator = Annotated[UserModel, Depends(require_operator(Capability.PLATFORM_MANAGE))]
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=160)]


# Quem assina ----------------------------------------------------------------------------------


@router.get("")
def read_subscription(db: DbSession, user: Subscriber) -> SubscriptionRead:
    return SubscriptionService(db, user).read()


@router.post("/checkouts", status_code=status.HTTP_201_CREATED)
def open_checkout(payload: PriceChoice, db: DbSession, user: Subscriber, key: Key) -> CheckoutRead:
    return CheckoutRead(url=SubscriptionService(db, user).checkout(payload.price_id, key))


@router.post("/change")
def change_plan(
    payload: PriceChoice, db: DbSession, user: Subscriber, key: Key
) -> SubscriptionRead:
    service = SubscriptionService(db, user)
    service.change(payload.price_id, key)
    return service.read()


@router.post("/cancel")
def cancel_subscription(db: DbSession, user: Subscriber) -> SubscriptionRead:
    service = SubscriptionService(db, user)
    service.cancel()
    return service.read()


@router.post("/resume")
def resume_subscription(db: DbSession, user: Subscriber) -> SubscriptionRead:
    service = SubscriptionService(db, user)
    service.resume()
    return service.read()


@router.post("/refresh")
def refresh_subscription(db: DbSession, user: Subscriber) -> SubscriptionRead:
    """Consulta o fornecedor na hora, para quem pagou e o aviso não chegou."""

    service = SubscriptionService(db, user)
    service.refresh()
    return service.read()


@router.post("/payment")
def open_payment_page(db: DbSession, user: Subscriber) -> PaymentPageRead:
    return PaymentPageRead(url=SubscriptionService(db, user).payment())


# Página de pagamento de mentira ---------------------------------------------------------------


def _simulator(db: Session) -> SimulatedProvider:
    provider = provider_for(db)
    if not isinstance(provider, SimulatedProvider):
        raise BillingError("billing_off", "O simulador não está ligado aqui.")
    return provider


def _own_page(db: Session, user: UserModel, reference: str) -> str | None:
    """A página é daqui? Devolve a assinatura quando ela serve para pagar uma fatura."""

    invoice = BillingInvoiceModel
    invoiced = db.scalar(
        select(BillingSubscriptionModel.provider_ref)
        .join(invoice, invoice.subscription_id == BillingSubscriptionModel.id)
        .where(
            invoice.provider_ref == reference, invoice.institution_id == user.institution_id
        )
    )
    if invoiced is None and not db.scalar(
        select(BillingCheckoutModel.id).where(
            BillingCheckoutModel.provider_ref == reference,
            BillingCheckoutModel.institution_id == user.institution_id,
        )
    ):
        raise BillingError("checkout_not_found", "Página de pagamento não encontrada.")
    return invoiced


@router.get("/simulator/{reference}")
def read_simulated_checkout(
    reference: str, db: DbSession, user: Subscriber
) -> SimulatedCheckout:
    invoiced, provider = _own_page(db, user, reference), _simulator(db)
    data = provider.invoice(invoiced, reference) if invoiced else provider.checkout(reference)
    price = data["price"]
    return SimulatedCheckout(
        status=data["status"], plan=price["plan"], interval=price["interval"],
        currency=price["currency"], amount=price["amount"],
        trial_days=price["trial_days"] if data["trial"] else 0,
    )  # fmt: skip


@router.post("/simulator/{reference}", status_code=status.HTTP_202_ACCEPTED)
def pay_simulated_checkout(
    reference: str, payload: SimulatedPayment, db: DbSession, user: Subscriber
) -> NoticeAnswer:
    """Faz o papel do fornecedor: a assinatura nasce do lado dele e chega aqui só pelo aviso."""

    subscription, provider = _own_page(db, user, reference), _simulator(db)
    if payload.outcome == "declined":
        raise BillingError("payment_declined", "Pagamento recusado (simulado).")
    # A contratação e o aviso disputam a mesma organização: uma coisa de cada vez.
    OrganizationService(db, user.institution_id).get(lock=True)
    if subscription is None:
        subscription = provider.pay_checkout(reference)
    else:
        provider.pay_invoice(subscription, reference)
    _notify(db, provider, subscription)
    return NoticeAnswer()


def _notify(db: Session, provider: SimulatedProvider, reference: str) -> None:
    """Passa pela mesma porta de um aviso que chega da rede, com assinatura e tudo."""

    signature, body = provider.message(reference)
    headers = {"stripe-signature": signature}
    if not SubscriptionNotices(db).receive(provider.name, headers, body):
        raise RuntimeError("O simulador assinou um aviso que a própria aplicação recusou.")


# Aviso do fornecedor --------------------------------------------------------------------------


@webhook_router.post("/webhooks/{provider}")
def receive_notice(
    provider: str,
    request: Request,
    body: Annotated[bytes, Depends(signed_body(100_000))],
    db: DbSession,
) -> NoticeAnswer:
    """Guardou, respondeu 200: o que falhar depois é da reconciliação."""

    if not SubscriptionNotices(db).receive(provider, request.headers, body):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Assinatura inválida ou vencida.")
    return NoticeAnswer()


# Quem opera a instalação ----------------------------------------------------------------------


@platform_router.get("/prices")
def list_plan_prices(db: DbSession, operator: Operator) -> list[BillingPriceRead]:
    return SubscriptionPlatform(db, operator).prices()


@platform_router.post("/prices", status_code=status.HTTP_201_CREATED)
def add_plan_price(
    payload: BillingPriceCreate, db: DbSession, operator: Operator
) -> BillingPriceRead:
    return SubscriptionPlatform(db, operator).add_price(payload)


@platform_router.post("/prices/{price_id}/retire")
def retire_plan_price(price_id: int, db: DbSession, operator: Operator) -> BillingPriceRead:
    return SubscriptionPlatform(db, operator).retire_price(price_id)


@platform_router.get("/subscriptions")
def list_subscriptions(db: DbSession, operator: Operator) -> list[PlatformSubscriptionRead]:
    return SubscriptionPlatform(db, operator).subscriptions()


@platform_router.get("/events")
def list_billing_events(
    db: DbSession, operator: Operator, page: PageParams
) -> list[BillingEventRead]:
    statement = SubscriptionPlatform(db, operator).events()
    return [
        BillingEventRead.model_validate(item, from_attributes=True)
        for item in page.apply(db, statement)
    ]


@platform_router.post("/reconcile")
def reconcile_subscriptions(db: DbSession, operator: Operator) -> ReconciliationRead:
    return SubscriptionPlatform(db, operator).reconcile()


@platform_router.post(
    "/simulator/{institution_id}/advance", status_code=status.HTTP_202_ACCEPTED
)
def advance_simulated_period(
    institution_id: str, payload: SimulatedPayment, db: DbSession, _operator: Operator
) -> NoticeAnswer:
    """Vira o período de uma assinatura simulada, com pagamento aceito ou recusado."""

    provider = _simulator(db)
    with acting_for(db, institution_id):
        OrganizationService(db, institution_id).get(lock=True)
        subscription = current(db, institution_id)
        if subscription is None:
            raise BillingError("not_subscribed", "Não há assinatura em vigor.")
        provider.advance(subscription.provider_ref, paid=payload.outcome == "paid")
        _notify(db, provider, subscription.provider_ref)
    return NoticeAnswer()
