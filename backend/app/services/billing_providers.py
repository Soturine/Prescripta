"""Porta para quem cobra a assinatura, e o simulador.

O simulador segue o que a Stripe documenta: assinatura do aviso sobre o corpo cru, chave de
idempotência, entrega repetida e estados da assinatura. A Stripe em modo de teste fica em
`stripe_billing`.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import is_local_environment, settings
from app.database.billing_models import BillingPriceModel, BillingSimulatedModel
from app.domain.billing import (
    GRACE_DAYS,
    BillingError,
    Notice,
    Status,
    next_period,
    prorated,
    read_stripe,
    signed_by_stripe,
    stripe_signature,
)


class ProviderUnavailable(Exception):
    """Não respondeu. O aviso fica guardado e a reconciliação tenta de novo."""


@dataclass(frozen=True)
class InvoiceView:
    ref: str
    status: str
    amount: int
    currency: str
    issued_on: date
    paid_on: date | None


@dataclass(frozen=True)
class SubscriptionView:
    ref: str
    checkout_ref: str
    price_ref: str
    pending_price_ref: str | None
    status: Status
    period_end: date
    cancelling: bool
    late_since: date | None
    invoices: tuple[InvoiceView, ...]


class Provider(Protocol):
    name: str

    def notice(self, headers: Mapping[str, str], body: bytes, now: float) -> Notice | None:
        """`None` quando a assinatura não confere."""

    def open_checkout(self, price: BillingPriceModel, *, trial: bool, key: str) -> tuple[str, str]:
        """Referência e endereço da página de pagamento."""

    def expire_checkout(self, ref: str) -> None: ...

    def subscription_of(self, checkout_ref: str) -> str | None:
        """A assinatura que nasceu desta página, se alguém já pagou."""

    def subscription(self, ref: str) -> SubscriptionView | None: ...

    def change(self, ref: str, price: BillingPriceModel, *, at_once: bool, key: str) -> None: ...

    def cancel(self, ref: str, *, at_once: bool) -> None:
        """No fim do período ou já. Encerrar já anula a fatura em aberto."""

    def payment_page(self, ref: str) -> str | None:
        """Endereço para pagar a fatura em aberto, se houver."""

    def resume(self, ref: str) -> None: ...


def provider_name() -> str:
    """Sem escolha, o simulador só existe em ambiente local: ele libera plano sem pagamento."""

    if settings.billing_provider:
        return settings.billing_provider
    return "simulated" if is_local_environment(settings.environment) else "off"


def provider_for(db: Session) -> Provider:
    name = provider_name()
    if name == "stripe":
        from app.services.stripe_billing import StripeProvider

        return StripeProvider()
    if name != "simulated":
        raise BillingError("billing_off", "A contratação pelo sistema não está ligada aqui.")
    return SimulatedProvider(db)


class SimulatedProvider:
    name = "simulated"

    def __init__(self, db: Session) -> None:
        self.db = db

    @property
    def _secret(self) -> str:
        key = settings.secret_key.encode()
        return hmac.new(key, b"prescripta-billing-simulator", hashlib.sha256).hexdigest()

    # O que a aplicação chama --------------------------------------------------------------

    def notice(self, headers: Mapping[str, str], body: bytes, now: float) -> Notice | None:
        if not signed_by_stripe(headers.get("stripe-signature", ""), body, self._secret, now):
            return None
        return read_stripe(body)

    def open_checkout(self, price: BillingPriceModel, *, trial: bool, key: str) -> tuple[str, str]:
        def create() -> str:
            ref = f"cs_sim_{secrets.token_hex(16)}"
            data = {"status": "open", "price": _price(price), "trial": trial}
            self.db.add(BillingSimulatedModel(ref=ref, kind="checkout", data=data))
            return ref

        ref = self._once(key, ["checkout", price.id, trial], create)
        return ref, f"/simulated-checkout/{ref}"

    def expire_checkout(self, ref: str) -> None:
        item = self._get(ref, "checkout")
        if item is not None and item.data["status"] == "open":
            self._save(item, status="expired")

    def subscription_of(self, checkout_ref: str) -> str | None:
        item = self.db.get(BillingSimulatedModel, checkout_ref, populate_existing=True)
        return item.data.get("subscription") if item else None

    def subscription(self, ref: str) -> SubscriptionView | None:
        # Sem trava: quem chama já está com a organização travada, e a ordem inversa daria impasse.
        item = self.db.get(BillingSimulatedModel, ref, populate_existing=True)
        if item is None or item.kind != "subscription":
            return None
        data = item.data
        return SubscriptionView(
            ref=ref,
            checkout_ref=data["checkout"],
            price_ref=str(data["price"]["id"]),
            pending_price_ref=str(data["pending"]["id"]) if data["pending"] else None,
            status=Status(data["status"]),
            period_end=date.fromisoformat(data["end"]),
            cancelling=data["cancelling"],
            late_since=date.fromisoformat(data["late"]) if data["late"] else None,
            invoices=tuple(
                InvoiceView(
                    ref=row["ref"], status=row["status"], amount=row["amount"],
                    currency=row["currency"], issued_on=date.fromisoformat(row["issued"]),
                    paid_on=date.fromisoformat(row["paid"]) if row["paid"] else None,
                )
                for row in data["invoices"]
            ),
        )  # fmt: skip

    def change(self, ref: str, price: BillingPriceModel, *, at_once: bool, key: str) -> None:
        def apply() -> str:
            item = self._existing(ref)
            new, data = _price(price), item.data
            if not at_once:
                self._save(item, pending=None if new == data["price"] else new)
                return ref
            start, end = date.fromisoformat(data["start"]), date.fromisoformat(data["end"])
            due = 0
            if data["status"] == Status.ACTIVE:
                left = min(max((end - _today()).days, 0), (end - start).days)
                due = prorated(
                    data["price"]["amount"], new["amount"], days_left=left, days=(end - start).days
                )
            rows = [*data["invoices"], *([_invoice(new, due, _today())] if due else [])]
            self._save(item, price=new, pending=None, invoices=rows)
            return ref

        self._once(key, ["change", ref, price.id, at_once], apply)

    def cancel(self, ref: str, *, at_once: bool) -> None:
        item = self._existing(ref)
        if not at_once:
            self._save(item, cancelling=True, pending=None)
            return
        rows = [
            row | {"status": "void"} if row["status"] == "open" else row
            for row in item.data["invoices"]
        ]
        self._save(item, status=Status.CANCELED, pending=None, invoices=rows)

    def payment_page(self, ref: str) -> str | None:
        invoice = next(
            (row for row in self._existing(ref).data["invoices"] if row["status"] == "open"), None
        )
        return f"/simulated-checkout/{invoice['ref']}" if invoice else None

    def resume(self, ref: str) -> None:
        self._save(self._existing(ref), cancelling=False)

    # O que acontece do lado de lá ---------------------------------------------------------

    def checkout(self, ref: str) -> dict[str, Any] | None:
        item = self._get(ref, "checkout")
        return dict(item.data) if item else None

    def invoice(self, ref: str, invoice_ref: str) -> dict[str, Any]:
        data = self._existing(ref).data
        row = next(row for row in data["invoices"] if row["ref"] == invoice_ref)
        return {"status": row["status"], "price": data["price"] | {"amount": row["amount"]},
                "trial": False}  # fmt: skip

    def pay_invoice(self, ref: str, invoice_ref: str) -> None:
        if self.invoice(ref, invoice_ref)["status"] != "open":
            raise BillingError("checkout_closed", "Esta página de pagamento não vale mais.")
        self._settle(self._existing(ref))

    def _settle(self, item: BillingSimulatedModel) -> None:
        rows = [_settled(row, _today()) for row in item.data["invoices"]]
        self._save(item, status=Status.ACTIVE, late=None, invoices=rows)

    def pay_checkout(self, ref: str) -> str:
        """Quem está na página confirma. Nasce a assinatura e sai o aviso."""

        item = self._get(ref, "checkout")
        if item is None or item.data["status"] != "open":
            raise BillingError("checkout_closed", "Esta página de pagamento não vale mais.")
        price, today = item.data["price"], _today()
        trial = item.data["trial"] and price["trial_days"]
        end = (
            today + timedelta(days=price["trial_days"])
            if trial
            else next_period(today, price["interval"], today.day)
        )
        subscription = f"sub_sim_{secrets.token_hex(16)}"
        data = {
            "checkout": ref,
            "price": price,
            "pending": None,
            "status": Status.TRIALING if trial else Status.ACTIVE,
            "start": today.isoformat(),
            "end": end.isoformat(),
            "anchor": end.day if trial else today.day,
            "cancelling": False,
            "late": None,
            "invoices": [] if trial else [_invoice(price, price["amount"], today)],
        }
        self.db.add(BillingSimulatedModel(ref=subscription, kind="subscription", data=data))
        self._save(item, status="complete", subscription=subscription)
        return subscription

    def advance(self, ref: str, *, paid: bool) -> None:
        """Vira o período. Em vez de adiantar o relógio, recua a história da assinatura."""

        item = self._existing(ref)
        data, status = item.data, Status(item.data["status"])
        end, today = date.fromisoformat(data["end"]), _today()
        if status in {Status.PAST_DUE, Status.UNPAID}:
            if not paid:
                late = date.fromisoformat(data["late"])
                self._slide(item, (late - today).days + GRACE_DAYS + 1)
                self._save(item, status=Status.UNPAID)
                return
            self._settle(item)
            return
        if status not in {Status.ACTIVE, Status.TRIALING}:
            raise BillingError("subscription_ended", "Esta assinatura já terminou.")
        if data["cancelling"]:
            self._slide(item, (end - today).days + 1)
            self._save(item, status=Status.CANCELED)
            return
        self._slide(item, (end - today).days)
        data = item.data
        price = data["pending"] or data["price"]
        row = _invoice(price, price["amount"], today)
        self._save(
            item,
            price=price,
            pending=None,
            start=today.isoformat(),
            end=next_period(today, price["interval"], data["anchor"]).isoformat(),
            status=Status.ACTIVE if paid else Status.PAST_DUE,
            late=None if paid else today.isoformat(),
            invoices=[*data["invoices"], row if paid else row | {"status": "open", "paid": None}],
        )

    def message(self, ref: str, kind: str = "customer.subscription.updated") -> tuple[str, bytes]:
        """Cabeçalho e corpo de um aviso, prontos para entregar quantas vezes for."""

        moment = int(datetime.now(UTC).timestamp())
        event = {
            "id": f"evt_sim_{secrets.token_hex(12)}",
            "object": "event",
            "created": moment,
            "type": kind,
            "data": {"object": {"id": ref, "object": "subscription"}},
        }
        body = json.dumps(event).encode()
        return stripe_signature(self._secret, moment, body), body

    # Guarda -------------------------------------------------------------------------------

    def _slide(self, item: BillingSimulatedModel, days: int) -> None:
        def back(value: str | None) -> str | None:
            if not value:
                return None
            return (date.fromisoformat(value) - timedelta(days=days)).isoformat()

        data = item.data
        rows = [
            row | {"issued": back(row["issued"]), "paid": back(row["paid"])}
            for row in data["invoices"]
        ]
        moved = {name: back(data[name]) for name in ("start", "end", "late")}
        self._save(item, invoices=rows, **moved)

    def _get(self, ref: str, kind: str) -> BillingSimulatedModel | None:
        return self.db.scalar(
            select(BillingSimulatedModel)
            .where(BillingSimulatedModel.ref == ref, BillingSimulatedModel.kind == kind)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def _existing(self, ref: str) -> BillingSimulatedModel:
        item = self._get(ref, "subscription")
        if item is None:
            raise BillingError("subscription_not_found", "Assinatura não encontrada.")
        return item

    def _save(self, item: BillingSimulatedModel, **changes: Any) -> None:
        # Outro dicionário: mudar por dentro não seria percebido e não iria para o banco.
        item.data = item.data | changes
        self.db.flush()

    def _once(self, key: str, request: list[Any], action: Callable[[], str]) -> str:
        """Mesma chave e mesmo pedido, mesma resposta. Mesma chave com outro pedido é erro."""

        digest = hashlib.sha256(json.dumps(request).encode()).hexdigest()
        ref = f"key:{hashlib.sha256(key.encode()).hexdigest()}"
        known = self._get(ref, "request")
        if known is None:
            result = action()
            data = {"digest": digest, "result": result}
            self.db.add(BillingSimulatedModel(ref=ref, kind="request", data=data))
            self.db.flush()
            return result
        if known.data["digest"] != digest:
            raise BillingError("idempotency_key_reused", "Esta chave já foi usada em outro pedido.")
        return known.data["result"]


def _today() -> date:
    return datetime.now(UTC).date()


def _price(price: BillingPriceModel) -> dict[str, Any]:
    names = ("id", "plan", "interval", "currency", "amount", "trial_days")
    return {name: getattr(price, name) for name in names}


def _invoice(price: dict[str, Any], amount: int, day: date) -> dict[str, Any]:
    return {
        "ref": f"in_sim_{secrets.token_hex(12)}", "status": "paid", "amount": amount,
        "currency": price["currency"], "issued": day.isoformat(), "paid": day.isoformat(),
    }  # fmt: skip


def _settled(row: dict[str, Any], day: date) -> dict[str, Any]:
    return row | {"status": "paid", "paid": day.isoformat()} if row["status"] == "open" else row
