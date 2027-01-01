"""Assinatura da organização: contratar, trocar, cancelar e acompanhar o que o fornecedor diz.

O plano e o último dia de gravação só mudam em `_apply`, a partir de uma consulta ao fornecedor.
Nem a volta da página de pagamento nem o conteúdo de um aviso mudam alguma coisa sozinhos.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime

from sqlalchemy import select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.billing_models import (
    BillingCheckoutModel,
    BillingEventModel,
    BillingInvoiceModel,
    BillingPriceModel,
    BillingSubscriptionModel,
)
from app.database.models import InstitutionModel, UserModel
from app.database.tenancy import act_for_institution, acting_for, declare
from app.domain.billing import (
    LATE,
    LIVE,
    NEVER_STARTED,
    BillingError,
    Interval,
    Status,
    access_until,
)
from app.domain.organization import (
    PLANS,
    OrganizationStatus,
    effective_limits,
    effective_modules,
)
from app.schemas.billing_schema import (
    BillingPriceCreate,
    BillingPriceRead,
    InvoiceRead,
    PlanOption,
    PlatformSubscriptionRead,
    ReconciliationRead,
    SubscriptionRead,
    SubscriptionState,
)
from app.services.audit_service import AuditService
from app.services.billing_providers import (
    Provider,
    ProviderUnavailable,
    SubscriptionView,
    provider_for,
    provider_name,
)
from app.services.organization_service import (
    OrganizationService,
    digest,
    modules_of,
    operates_platform,
)


def read_price(price: BillingPriceModel) -> BillingPriceRead:
    return BillingPriceRead(
        id=price.id, plan=price.plan, interval=Interval(price.interval), currency=price.currency,
        amount=price.amount, trial_days=price.trial_days, retired=price.retired_at is not None,
    )  # fmt: skip


def _in_use(model: type[BillingSubscriptionModel | BillingCheckoutModel]):
    """Quem trocou de fornecedor não conhece as referências do anterior, como as do simulador."""

    name = provider_name()
    return true() if name == "off" else model.provider == name


def current(db: Session, institution_id: str) -> BillingSubscriptionModel | None:
    return db.scalar(
        select(BillingSubscriptionModel)
        .where(
            BillingSubscriptionModel.institution_id == institution_id,
            _in_use(BillingSubscriptionModel),
        )
        .order_by(BillingSubscriptionModel.id.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )


def is_live(subscription: BillingSubscriptionModel | None) -> bool:
    return subscription is not None and subscription.status in LIVE


def open_pages(db: Session, institution_id: str) -> list[BillingCheckoutModel]:
    return list(
        db.scalars(
            select(BillingCheckoutModel)
            .where(
                BillingCheckoutModel.institution_id == institution_id,
                BillingCheckoutModel.status == "open",
                _in_use(BillingCheckoutModel),
            )
            .order_by(BillingCheckoutModel.id.desc())
        )
    )


def close_pages(db: Session, institution_id: str, provider: Provider | None = None) -> bool:
    """Fecha as páginas de pagamento. `True` se alguma já foi paga: há assinatura correndo."""

    paid = False
    for page in open_pages(db, institution_id):
        if provider is None and provider_name() != "off":
            provider = provider_for(db)
        if provider is not None:
            if provider.subscription_of(page.provider_ref) is not None:
                paid = True
                continue
            provider.expire_checkout(page.provider_ref)
        page.status = "expired"
    db.flush()
    return paid


def catch_up(db: Session, institution_id: str, provider: Provider) -> tuple[int, int]:
    """Consulta a assinatura e as páginas abertas: um aviso perdido não deixa ninguém para trás.

    Chame com a organização travada. Devolve quantas consultou e quantas mudaram.
    """

    known = current(db, institution_id)
    references = [known.provider_ref] if known and known.status != Status.CANCELED else []
    for page in open_pages(db, institution_id):
        found = provider.subscription_of(page.provider_ref)
        if found is not None and found not in references:
            references.append(found)
    changed = 0
    for reference in references:
        view = provider.subscription(reference)
        if view is not None:
            changed += _apply(db, institution_id, provider, view)[0]
    return len(references), changed


class SubscriptionService:
    """O lado de quem assina. Age só na organização de quem pediu."""

    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user
        self.institution_id = user.institution_id

    def read(self) -> SubscriptionRead:
        subscription = current(self.db, self.institution_id)
        institution = self.user.institution
        waiting = next(iter(open_pages(self.db, self.institution_id)), None)
        return SubscriptionRead(
            provider=provider_name(),
            subscription=_state(subscription, institution) if subscription else None,
            waiting_checkout=waiting.url if waiting else None,
            trial_available=subscription is None,
            options=self._options(subscription),
            invoices=[
                InvoiceRead.model_validate(item, from_attributes=True)
                for item in self.db.scalars(
                    select(BillingInvoiceModel)
                    .where(BillingInvoiceModel.institution_id == self.institution_id)
                    .order_by(BillingInvoiceModel.issued_on.desc(), BillingInvoiceModel.id.desc())
                    .limit(60)
                )
            ],
        )

    def _options(self, subscription: BillingSubscriptionModel | None) -> list[PlanOption]:
        if operates_platform(self.institution_id):
            return []
        institution = self.user.institution
        usage = OrganizationService(self.db, self.institution_id).usage()
        has = modules_of(institution)
        options = []
        for price in self.db.scalars(
            select(BillingPriceModel)
            .where(BillingPriceModel.retired_at.is_(None))
            .order_by(BillingPriceModel.currency, BillingPriceModel.amount, BillingPriceModel.id)
        ):
            limits = effective_limits(price.plan, institution.limit_overrides)
            options.append(
                PlanOption(
                    **read_price(price).model_dump(),
                    current=is_live(subscription) and subscription.price_id == price.id,
                    loses=sorted(has - effective_modules(price.plan, institution.module_overrides)),
                    over=sorted(name for name, top in limits.items() if usage[name] > top),
                )
            )
        return options

    def _start(self, *, staying: bool = False) -> Provider:
        """Trava a organização: dois cliques nunca abrem duas contratações.

        `staying`: o pedido põe ou mantém uma cobrança correndo, e só quem está ativo pode fazer.
        """

        if operates_platform(self.institution_id):
            raise BillingError(
                "operator_organization", "A organização que opera a instalação não assina."
            )
        institution = OrganizationService(self.db, self.institution_id).get(lock=True)
        if staying and institution.status != OrganizationStatus.ACTIVE:
            raise BillingError(
                "organization_not_active", "A organização precisa estar ativa para assinar."
            )
        return provider_for(self.db)

    def _price(self, price_id: int) -> BillingPriceModel:
        price = self.db.get(BillingPriceModel, price_id)
        if price is None or price.retired_at is not None:
            raise BillingError("price_not_found", "Este preço não está mais disponível.")
        return price

    def refresh(self) -> None:
        """Quem já pagou e ainda não viu o plano mudar pede para conferir."""

        catch_up(self.db, self.institution_id, self._start())

    def checkout(self, price_id: int, key: str) -> str | None:
        """Endereço da página de pagamento, ou `None` se uma página anterior já tinha sido paga."""

        provider = self._start(staying=True)
        known = self.db.scalar(
            select(BillingCheckoutModel).where(
                BillingCheckoutModel.institution_id == self.institution_id,
                BillingCheckoutModel.idempotency_key == key,
            )
        )
        if known is not None:
            if known.price_id != price_id:
                raise BillingError(
                    "idempotency_key_reused", "Esta chave já foi usada em outro pedido."
                )
            return known.url
        price = self._price(price_id)
        subscription = current(self.db, self.institution_id)
        if is_live(subscription):
            raise BillingError("already_subscribed", "Já existe uma assinatura. Troque o plano.")
        # Só uma página aberta por vez: pagar duas criaria duas assinaturas.
        if close_pages(self.db, self.institution_id, provider):
            catch_up(self.db, self.institution_id, provider)
            return None
        ref, url = provider.open_checkout(
            price, trial=subscription is None, key=f"{self.institution_id}:{key}"
        )
        checkout = BillingCheckoutModel(
            institution_id=self.institution_id,
            price_id=price.id,
            provider=provider.name,
            provider_ref=ref,
            provider_ref_sha256=digest(ref),
            url=url,
            status="open",
            idempotency_key=key,
            created_by_user_id=self.user.id,
        )
        self.db.add(checkout)
        self.db.flush()
        self._audit("subscription.checkout_opened", checkout.id)
        return url

    def _live(self, *, staying: bool = False) -> tuple[Provider, BillingSubscriptionModel]:
        provider = self._start(staying=staying)
        subscription = current(self.db, self.institution_id)
        if not is_live(subscription):
            raise BillingError("not_subscribed", "Não há assinatura em vigor.")
        return provider, subscription

    def change(self, price_id: int, key: str) -> None:
        """Subir vale na hora. Descer ou trocar o intervalo vale no fim do período pago."""

        provider, subscription = self._live(staying=True)
        now = subscription.price
        # Ficar no plano que já tem vale mesmo quando o preço saiu das opções.
        price = now if price_id == now.id else self._price(price_id)
        if price.id == now.id and subscription.pending_price_id is None:
            return  # Pedido repetido depois de já ter valido.
        if subscription.cancelling:
            raise BillingError("cancelling", "Desfaça o cancelamento antes de trocar de plano.")
        if subscription.status not in {Status.ACTIVE, Status.TRIALING}:
            raise BillingError("payment_late", "Regularize o pagamento antes de trocar de plano.")
        if price.currency != now.currency:
            raise BillingError("another_currency", "A moeda da assinatura não muda.")
        provider.change(
            subscription.provider_ref,
            price,
            at_once=price.interval == now.interval and price.amount > now.amount,
            key=f"{self.institution_id}:{key}",
        )
        self._follow(provider, subscription, "subscription.changed")

    def cancel(self) -> None:
        """Em dia, vale até o fim do que foi pago. Com fatura em aberto, encerra e a anula."""

        provider, subscription = self._live()
        provider.cancel(subscription.provider_ref, at_once=subscription.status in LATE)
        self._follow(provider, subscription, "subscription.cancelled")

    def payment(self) -> str:
        provider, subscription = self._live()
        url = provider.payment_page(subscription.provider_ref)
        if url is None:
            raise BillingError("nothing_due", "Não há fatura em aberto.")
        return url

    def resume(self) -> None:
        provider, subscription = self._live(staying=True)
        if subscription.period_end < _today():
            raise BillingError("subscription_ended", "O período pago já terminou. Assine de novo.")
        provider.resume(subscription.provider_ref)
        self._follow(provider, subscription, "subscription.resumed")

    def _follow(
        self, provider: Provider, subscription: BillingSubscriptionModel, action: str
    ) -> None:
        view = provider.subscription(subscription.provider_ref)
        if view is not None:
            _apply(self.db, self.institution_id, provider, view)
        self._audit(action, subscription.id)

    def _audit(self, action: str, resource_id: int) -> None:
        _record(self.db, self.user, action, resource_id)


class SubscriptionNotices:
    """O lado do fornecedor. Quem chega aqui não tem sessão: prova-se pela assinatura do aviso."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def receive(self, name: str, headers: Mapping[str, str], body: bytes) -> bool:
        """`False` quando a assinatura não confere. Aviso repetido é aceito e não faz nada."""

        if name != provider_name() or name == "off":
            return False
        provider = provider_for(self.db)
        notice = provider.notice(headers, body, datetime.now(UTC).timestamp())
        if notice is None:
            return False
        event = BillingEventModel(
            provider=name,
            event_id=notice.event_id,
            kind=notice.kind,
            subscription_ref=notice.subscription_ref,
        )
        try:
            with self.db.begin_nested():
                self.db.add(event)
                self.db.flush()
        except IntegrityError:
            known = self.db.scalars(
                select(BillingEventModel)
                .where(
                    BillingEventModel.provider == name,
                    BillingEventModel.event_id == notice.event_id,
                )
                .with_for_update()
            ).one()
            known.repeats += 1
            return True
        self.handle(provider, event)
        return True

    def handle(self, provider: Provider, event: BillingEventModel) -> None:
        event.attempts += 1
        try:
            event.problem = self._look_up(provider, event.subscription_ref)
        except (BillingError, ProviderUnavailable):
            event.problem = "provider_unavailable"
            return
        event.handled_at = datetime.now(UTC)

    def _look_up(self, provider: Provider, reference: str | None) -> str | None:
        """Descobre de quem é, trava a organização e só então consulta o estado."""

        if reference is None:
            return "not_a_subscription"
        institution_id = self._owner(BillingSubscriptionModel, reference)
        if institution_id is None:
            view = provider.subscription(reference)
            if view is None:
                return "unknown_subscription"
            institution_id = self._owner(BillingCheckoutModel, view.checkout_ref)
            if institution_id is None:
                return "unknown_checkout"
        act_for_institution(self.db, institution_id)
        OrganizationService(self.db, institution_id).get(lock=True)
        view = provider.subscription(reference)
        if view is None:
            return "unknown_subscription"
        return _apply(self.db, institution_id, provider, view)[1]

    def _owner(self, model, reference: str) -> str | None:
        hashed = digest(reference)
        declare(self.db, token_sha256=hashed)
        found = self.db.scalar(
            select(model.institution_id).where(model.provider_ref_sha256 == hashed)
        )
        declare(self.db, token_sha256=None)
        return found


def _apply(
    db: Session, institution_id: str, provider: Provider, view: SubscriptionView
) -> tuple[bool, str | None]:
    """Copia o que o fornecedor respondeu. Chame com a organização travada.

    Devolve se algo mudou e o problema, quando a resposta não pode valer.
    """

    prices = {
        ref: db.get(BillingPriceModel, int(ref)) if ref.isascii() and ref.isdigit() else None
        for ref in (view.price_ref, view.pending_price_ref)
        if ref
    }
    if None in prices.values():
        return False, "unknown_price"
    hashed = digest(view.ref)
    latest = current(db, institution_id)
    subscription = db.scalar(
        select(BillingSubscriptionModel).where(
            BillingSubscriptionModel.provider_ref_sha256 == hashed
        )
    )
    if subscription is None:
        if is_live(latest):
            return False, "second_subscription"
        subscription = BillingSubscriptionModel(
            institution_id=institution_id, provider=provider.name,
            provider_ref=view.ref, provider_ref_sha256=hashed,
        )  # fmt: skip
        db.add(subscription)
        latest = subscription
    values = {
        "price_id": prices[view.price_ref].id,
        "pending_price_id": prices[view.pending_price_ref].id if view.pending_price_ref else None,
        "status": view.status.value,
        "period_end": view.period_end,
        "cancelling": view.cancelling,
        "late_since": view.late_since,
    }
    before = {name: getattr(subscription, name) for name in values}
    changed = before != values
    for name, value in values.items():
        setattr(subscription, name, value)
    subscription.synced_at = datetime.now(UTC)
    db.flush()
    db.refresh(subscription)
    changed |= _copy_invoices(db, institution_id, subscription.id, view)
    _close_checkout(db, institution_id, view.checkout_ref)
    if view.status in LIVE:
        close_pages(db, institution_id, provider)
    # Assinatura que já acabou só vale na hora em que acaba: depois, manda o que for combinado.
    counts = view.status in LIVE or changed
    if subscription is latest and counts and view.status not in NEVER_STARTED:
        institution = OrganizationService(db, institution_id).get()
        institution.plan = subscription.price.plan
        # O período de avaliação combinado à mão acaba quando a assinatura começa.
        institution.trial_ends_on = None
        institution.subscribed_until = access_until(
            view.status, period_end=view.period_end, late_since=view.late_since,
            cancelling=view.cancelling,
        )  # fmt: skip
    if changed:
        _record(db, None, "subscription.synced", subscription.id, status=view.status.value)
    db.flush()
    return changed, None


def _copy_invoices(
    db: Session, institution_id: str, subscription_id: int, view: SubscriptionView
) -> bool:
    known = {
        item.provider_ref: item
        for item in db.scalars(
            select(BillingInvoiceModel).where(
                BillingInvoiceModel.subscription_id == subscription_id
            )
        )
    }
    changed = False
    for row in view.invoices:
        item = known.get(row.ref)
        if item is None:
            item = BillingInvoiceModel(
                institution_id=institution_id, subscription_id=subscription_id,
                provider_ref=row.ref,
            )  # fmt: skip
            db.add(item)
        for name in ("status", "amount", "currency", "issued_on", "paid_on"):
            if getattr(item, name) != getattr(row, name):
                setattr(item, name, getattr(row, name))
                changed = True
    return changed


def _today() -> date:
    return datetime.now(UTC).date()


def _close_checkout(db: Session, institution_id: str, reference: str) -> None:
    checkout = db.scalar(
        select(BillingCheckoutModel).where(
            BillingCheckoutModel.provider_ref_sha256 == digest(reference),
            BillingCheckoutModel.institution_id == institution_id,
        )
    )
    if checkout is not None:
        checkout.status = "complete"


def _state(
    subscription: BillingSubscriptionModel, institution: InstitutionModel
) -> SubscriptionState:
    pending = subscription.pending_price
    in_order = (
        subscription.status in {Status.ACTIVE, Status.TRIALING}
        and not subscription.cancelling
        and subscription.period_end >= _today()
    )
    return SubscriptionState(
        price=read_price(subscription.price),
        pending_price=read_price(pending) if pending else None,
        status=Status(subscription.status),
        period_end=subscription.period_end,
        cancelling=subscription.cancelling,
        late_since=subscription.late_since,
        writes_until=None if in_order else institution.subscribed_until,
        synced_at=subscription.synced_at,
    )


class SubscriptionPlatform:
    """O lado de quem opera a instalação: preços, conferência e avisos. Sem nada de paciente."""

    def __init__(self, db: Session, operator: UserModel | None) -> None:
        self.db = db
        self.operator = operator

    def prices(self) -> list[BillingPriceRead]:
        return [
            read_price(item)
            for item in self.db.scalars(
                select(BillingPriceModel).order_by(
                    BillingPriceModel.retired_at.is_not(None), BillingPriceModel.id
                )
            )
        ]

    def add_price(self, payload: BillingPriceCreate) -> BillingPriceRead:
        if payload.plan not in PLANS:
            raise BillingError("unknown_plan", "Plano desconhecido.")
        price = BillingPriceModel(**payload.model_dump())
        self.db.add(price)
        self.db.flush()
        self._audit("platform.billing.price_added", price.id)
        return read_price(price)

    def retire_price(self, price_id: int) -> BillingPriceRead:
        """Some das opções. Quem já assina por ele continua."""

        price = self.db.get(BillingPriceModel, price_id)
        if price is None:
            raise BillingError("price_not_found", "Este preço não está mais disponível.")
        price.retired_at = price.retired_at or datetime.now(UTC)
        self._audit("platform.billing.price_retired", price.id)
        return read_price(price)

    def subscriptions(self) -> list[PlatformSubscriptionRead]:
        found = []
        for institution in self._institutions():
            with acting_for(self.db, institution.id):
                item = current(self.db, institution.id)
            if item is not None:
                found.append(
                    PlatformSubscriptionRead(
                        institution_id=institution.id,
                        institution_name=institution.name,
                        price=read_price(item.price),
                        status=Status(item.status),
                        period_end=item.period_end,
                        cancelling=item.cancelling,
                    )
                )
        return found

    def events(self):
        return select(BillingEventModel).order_by(BillingEventModel.id.desc())

    def reconcile(self, commit: Callable[[], None] = lambda: None) -> ReconciliationRead:
        """Consulta tudo de novo: cobre aviso perdido e aviso que chegou com o fornecedor fora.

        `commit` solta a trava de cada organização antes de passar à seguinte.
        """

        provider, checked, changed, unavailable = provider_for(self.db), 0, 0, 0
        for institution in self._institutions():
            with acting_for(self.db, institution.id):
                OrganizationService(self.db, institution.id).get(lock=True)
                try:
                    with self.db.begin_nested():
                        seen, moved = catch_up(self.db, institution.id, provider)
                    checked, changed = checked + seen, changed + moved
                except (BillingError, ProviderUnavailable):
                    unavailable += 1
                commit()
        notices = SubscriptionNotices(self.db)
        for event in self.db.scalars(
            select(BillingEventModel)
            .where(BillingEventModel.handled_at.is_(None))
            .order_by(BillingEventModel.id)
            .limit(500)
        ).all():
            before = self.db.info.get("tenancy", {}).get("institution_id")
            notices.handle(provider, event)
            declare(self.db, institution_id=before or None)
            commit()
        self._audit("platform.billing.reconciled", "all")
        return ReconciliationRead(checked=checked, changed=changed, unavailable=unavailable)

    def _institutions(self) -> list[InstitutionModel]:
        return list(self.db.scalars(select(InstitutionModel).order_by(InstitutionModel.id)))

    def _audit(self, action: str, resource_id: object) -> None:
        AuditService(self.db).record_action(
            user=self.operator,
            action=action,
            resource_type="billing",
            resource_id=str(resource_id),
            details={},
        )


def _record(
    db: Session, user: UserModel | None, action: str, resource_id: int, **details: str
) -> None:
    AuditService(db).record_action(
        user=user, action=action, resource_type="subscription", resource_id=str(resource_id),
        details=details,
    )  # fmt: skip
