"""Assinatura pela Stripe, só em modo de teste: a chave de produção é recusada.

Fala HTTP direto, na versão fixada abaixo. Para a Stripe vão o plano, o preço e o endereço desta
instalação; nenhum nome, e-mail ou identificador de quem assina.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Mapping
from datetime import UTC, date, datetime
from functools import lru_cache
from typing import Any

import httpx

from app.core.config import settings
from app.database.billing_models import BillingPriceModel
from app.domain.billing import (
    LATE,
    BillingError,
    Notice,
    Status,
    read_stripe,
    signed_by_stripe,
)
from app.services.billing_providers import InvoiceView, ProviderUnavailable, SubscriptionView

API_VERSION = "2026-12-16.endive"
logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _client() -> httpx.Client:
    return httpx.Client(
        base_url=f"{settings.billing_stripe_url.rstrip('/')}/v1/",
        headers={"Authorization": f"Bearer {settings.billing_stripe_key}"},
        timeout=10,
    )


class StripeProvider:
    name = "stripe"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or _client()

    # O que a aplicação chama --------------------------------------------------------------

    def notice(self, headers: Mapping[str, str], body: bytes, now: float) -> Notice | None:
        signature = headers.get("stripe-signature", "")
        if not signed_by_stripe(signature, body, settings.billing_stripe_webhook_secret, now):
            return None
        notice = read_stripe(body)
        return None if json.loads(body).get("livemode") else notice

    def open_checkout(self, price: BillingPriceModel, *, trial: bool, key: str) -> tuple[str, str]:
        back = f"{(settings.public_url or settings.cors_origins[0]).rstrip('/')}/organization"
        data: dict[str, Any] = {
            "mode": "subscription",
            "line_items": [{"price": self._price(price), "quantity": 1}],
            "success_url": back,
            "cancel_url": back,
        }
        if trial and price.trial_days:
            data["subscription_data"] = {"trial_period_days": price.trial_days}
        page = self._write("checkout/sessions", data, key=f"{key}:checkout")
        return page["id"], page["url"]

    def expire_checkout(self, ref: str) -> None:
        page = self._read(f"checkout/sessions/{ref}")
        if page and page["status"] == "open":
            self._write(f"checkout/sessions/{ref}/expire")

    def subscription_of(self, checkout_ref: str) -> str | None:
        page = self._read(f"checkout/sessions/{checkout_ref}")
        return page.get("subscription") if page else None

    def subscription(self, ref: str) -> SubscriptionView | None:
        item = self._read(f"subscriptions/{ref}")
        if item is None:
            return None
        pages = self._list("checkout/sessions", subscription=ref, limit=1)
        invoices = self._list("invoices", subscription=ref, limit=100)
        try:
            later = self._next_price(item)
            pending = _local_price(later) if later else None
            return _view(item, pages[0]["id"] if pages else "", pending, invoices)
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            raise ProviderUnavailable("Resposta em formato desconhecido.") from exc

    def change(self, ref: str, price: BillingPriceModel, *, at_once: bool, key: str) -> None:
        """Lê antes de escrever: repetir depois de perder a resposta não desfaz nem cobra de novo.

        `key` não segue para a Stripe, que devolveria a recusa antiga a quem já trocou o cartão.
        """

        item = self._existing(ref)
        row, waiting = item["items"]["data"][0], self._next_price(item)
        new = self._price(price)
        if waiting and waiting["id"] == new:
            return
        # Uma troca que esperava o fim do período dá lugar à nova.
        self._release(item)
        if new == row["price"]["id"]:
            return
        if not at_once:
            self._schedule(item, new, price.interval)
            return
        try:
            self._write(
                f"subscriptions/{ref}",
                {
                    "items": [{"id": row["id"], "price": new}],
                    "proration_behavior": "always_invoice",
                    # Cartão recusado: a assinatura continua como estava.
                    "payment_behavior": "error_if_incomplete",
                },
            )
        except BillingError:
            if waiting:
                self._schedule(item, waiting["id"], waiting["recurring"]["interval"])
            raise

    def _schedule(self, item: dict[str, Any], price: str, interval: str) -> None:
        """O preço novo entra quando acaba o período já pago."""

        row = item["items"]["data"][0]
        plan = self._write("subscription_schedules", {"from_subscription": item["id"]})
        phase: dict[str, Any] = {
            "items": [{"price": row["price"]["id"], "quantity": 1}],
            "start_date": plan["phases"][0]["start_date"],
            "end_date": row["current_period_end"],
        }
        if item["status"] == Status.TRIALING:
            phase["trial_end"] = row["current_period_end"]
        then = {
            "items": [{"price": price, "quantity": 1}],
            "duration": {"interval": interval, "interval_count": 1},
            "proration_behavior": "none",
        }
        self._write(
            f"subscription_schedules/{plan['id']}",
            {"phases": [phase, then], "end_behavior": "release"},
        )

    def cancel(self, ref: str, *, at_once: bool) -> None:
        item = self._existing(ref)
        if not at_once:
            self._release(item)
            self._write(f"subscriptions/{ref}", {"cancel_at_period_end": True})
            return
        # Se parou no meio, a segunda vez só termina de anular as faturas.
        if item["status"] != Status.CANCELED:
            self._call("DELETE", f"subscriptions/{ref}")
        for invoice in self._open_invoices(ref):
            self._write(f"invoices/{invoice['id']}/void")

    def payment_page(self, ref: str) -> str | None:
        invoices = self._open_invoices(ref)
        return invoices[-1]["hosted_invoice_url"] if invoices else None

    def resume(self, ref: str) -> None:
        self._write(f"subscriptions/{ref}", {"cancel_at_period_end": False})

    # Pedaços ------------------------------------------------------------------------------

    def _price(self, price: BillingPriceModel) -> str:
        """O preço não muda depois de criado; a chave o descreve inteiro e o acha de novo."""

        currency = price.currency.lower()
        lookup = f"prescripta-{price.id}-{price.interval}-{currency}-{price.amount}"
        known = self._list("prices", **{"lookup_keys[0]": lookup}, active="true", limit=1)
        if known:
            return known[0]["id"]
        made = self._write(
            "prices",
            {
                "currency": currency,
                "unit_amount": price.amount,
                "recurring": {"interval": price.interval},
                "lookup_key": lookup,
                "product_data": {"name": f"Prescripta ({price.plan})"},
            },
            key=lookup,
        )
        return made["id"]

    def _existing(self, ref: str) -> dict[str, Any]:
        item = self._read(f"subscriptions/{ref}")
        if item is None:
            raise BillingError("subscription_not_found", "Assinatura não encontrada.")
        return item

    def _open_invoices(self, ref: str) -> list[dict[str, Any]]:
        return self._list("invoices", subscription=ref, status="open", limit=100)

    def _release(self, item: dict[str, Any]) -> None:
        if item.get("schedule"):
            self._write(f"subscription_schedules/{item['schedule']}/release")

    def _next_price(self, item: dict[str, Any]) -> dict[str, Any] | None:
        """O preço que entra na próxima etapa da agenda, se houver uma."""

        if not item.get("schedule"):
            return None
        plan = self._read(
            f"subscription_schedules/{item['schedule']}", **{"expand[0]": "phases.items.price"}
        )
        now = datetime.now(UTC).timestamp()
        later = [phase for phase in (plan or {}).get("phases", []) if phase["start_date"] > now]
        return later[0]["items"][0]["price"] if later else None

    # Rede ---------------------------------------------------------------------------------

    def _read(self, path: str, **query: Any) -> dict[str, Any] | None:
        return self._call("GET", path, query=query)

    def _list(self, path: str, **query: Any) -> list[dict[str, Any]]:
        """Da mais nova para a mais antiga, como a Stripe entrega."""

        rows = (self._read(path, **query) or {}).get("data")
        if not isinstance(rows, list):
            raise ProviderUnavailable("Resposta em formato desconhecido.")
        return rows

    def _write(
        self, path: str, data: dict[str, Any] | None = None, *, key: str = ""
    ) -> dict[str, Any]:
        answer = self._call("POST", path, data=data, key=key)
        if answer is None:
            raise BillingError("subscription_not_found", "Assinatura não encontrada.")
        return answer

    def _call(
        self, method: str, path: str, *, query: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None, key: str = "",
    ) -> dict[str, Any] | None:  # fmt: skip
        headers = {"Stripe-Version": API_VERSION}
        if method == "POST":  # Sem corpo, o httpx não diria o tipo, e a Stripe o exige.
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        if key:
            # O resumo cabe no limite de 255 e não leva o nome da organização.
            headers["Idempotency-Key"] = hashlib.sha256(key.encode()).hexdigest()
        try:
            answer = self.client.request(
                method, path, params=query or None, data=_form(data or {}), headers=headers
            )
            body = answer.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderUnavailable("Sem resposta utilizável.") from exc
        if not isinstance(body, dict):
            raise ProviderUnavailable("Resposta em formato desconhecido.")
        if answer.status_code == httpx.codes.OK:
            if body.get("livemode"):
                logger.critical("billing_provider_live_mode")
                raise ProviderUnavailable("Resposta do modo de produção.")
            return body
        if answer.status_code == httpx.codes.NOT_FOUND:
            return None
        error = body.get("error") if isinstance(body.get("error"), dict) else {}
        # Só os códigos: a mensagem da Stripe pode repetir o que foi enviado.
        logger.warning(
            "billing_provider_refused status=%s type=%s code=%s param=%s",
            answer.status_code, error.get("type"), error.get("code"), error.get("param"),
        )  # fmt: skip
        if answer.status_code == httpx.codes.PAYMENT_REQUIRED:
            raise BillingError("payment_declined", "O pagamento foi recusado.")
        if error.get("type") == "idempotency_error":
            raise BillingError("idempotency_key_reused", "Esta chave já foi usada em outro pedido.")
        if answer.status_code == httpx.codes.BAD_REQUEST:
            raise BillingError("provider_refused", "O fornecedor de cobrança recusou o pedido.")
        raise ProviderUnavailable(f"HTTP {answer.status_code}.")


def _form(value: Any, name: str = "") -> dict[str, str]:
    """`{"items": [{"price": "x"}]}` vira `items[0][price]=x`."""

    if isinstance(value, (dict, list)):
        pairs = value.items() if isinstance(value, dict) else enumerate(value)
        return {
            path: text
            for key, item in pairs
            for path, text in _form(item, f"{name}[{key}]" if name else str(key)).items()
        }
    return {name: str(value).lower() if isinstance(value, bool) else str(value)}


def _day(moment: int) -> date:
    return datetime.fromtimestamp(moment, UTC).date()


def _local_price(price: dict[str, Any]) -> str:
    """O número do preço aqui. Um preço criado à mão na Stripe não corresponde a nenhum."""

    parts = (price.get("lookup_key") or "").split("-")
    return parts[1] if len(parts) == 5 and parts[0] == "prescripta" else price["id"]


def _view(
    item: dict[str, Any], page: str, pending: str | None, invoices: list[dict[str, Any]]
) -> SubscriptionView:
    status, [row] = Status(item["status"]), item["items"]["data"]
    issued = [invoice for invoice in invoices if invoice["status"] != "draft"]
    late = None
    if status in LATE or status == Status.CANCELED:
        # As mais novas sem pagamento, até a última paga: a primeira delas começou o atraso.
        for invoice in issued:
            if invoice["status"] == "paid":
                break
            late = _day(invoice["created"])
        if late is None and status in LATE:
            late = _day(row["current_period_start"])
    return SubscriptionView(
        ref=item["id"],
        checkout_ref=page,
        price_ref=_local_price(row["price"]),
        pending_price_ref=pending,
        status=status,
        period_end=_day(row["current_period_end"]),
        cancelling=bool(item["cancel_at_period_end"] or item.get("cancel_at")),
        late_since=late,
        invoices=tuple(
            InvoiceView(
                ref=invoice["id"], status=invoice["status"], amount=invoice["amount_due"],
                currency=invoice["currency"].upper(), issued_on=_day(invoice["created"]),
                paid_on=_day(paid) if (paid := invoice["status_transitions"]["paid_at"]) else None,
            )
            for invoice in issued
        ),
    )  # fmt: skip
