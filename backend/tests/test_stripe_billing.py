"""Assinatura pela Stripe em modo de teste, contra uma Stripe de mentira que guarda estado.

Com `PRESCRIPTA_TEST_STRIPE_MOCK`, os mesmos pedidos passam também pelo `stripe-mock` oficial, que
confere nome e tipo de cada parâmetro na versão atual da API.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qsl

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_organizations import _code, clinic_admin, operator  # noqa: F401  (fixtures)
from test_subscriptions import Shop, _ok, shop, today  # noqa: F401  (fixtures)

from app.cli.subscriptions import check_all
from app.core.config import settings, validate_runtime_settings
from app.database.billing_models import BillingCheckoutModel, BillingPriceModel
from app.database.models import InstitutionModel
from app.domain.billing import BillingError, Status, stripe_signature
from app.main import app
from app.services import billing_providers, stripe_billing, subscription_service
from app.services.billing_providers import ProviderUnavailable
from app.services.stripe_billing import StripeProvider

SECRET = "whsec_segredo_de_teste"
DAY = 86_400


def _now() -> int:
    return int(datetime.now(UTC).timestamp())


def _nested(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """`items[0][price]=x` volta a ser estrutura, com as chaves numéricas como texto."""

    root: dict[str, Any] = {}
    for name, value in pairs:
        path = re.findall(r"[^\[\]]+", name)
        spot = root
        for part in path[:-1]:
            spot = spot.setdefault(part, {})
        spot[path[-1]] = value
    return root


class FakeStripe:
    def __init__(self) -> None:
        self.objects: dict[str, dict[str, Any]] = {}
        self.calls: list[tuple[str, str]] = []
        self.headers: list[httpx.Headers] = []
        self.answers: dict[str, tuple[str, dict[str, Any]]] = {}
        self.decline = False
        self.broken: Callable[[httpx.Request], httpx.Response | None] = lambda _request: None
        self.count = 0

    def add(self, prefix: str, kind: str, **values: Any) -> dict[str, Any]:
        self.count += 1
        item = {"id": f"{prefix}_{self.count}", "object": kind, "livemode": False,
                "created": _now(), **values}  # fmt: skip
        self.objects[item["id"]] = item
        return item

    def kind(self, name: str) -> list[dict[str, Any]]:
        return [item for item in self.objects.values() if item["object"] == name]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.method, request.url.path))
        self.headers.append(request.headers)
        broken = self.broken(request)
        if broken is not None:
            return broken
        body, key = request.content.decode(), request.headers.get("idempotency-key")
        if key in self.answers:
            before, answer = self.answers[key]
            if before != f"{request.url.path} {body}":
                return self.error(400, type="idempotency_error")
            return httpx.Response(200, json=answer)
        answer = self.route(
            request.method, request.url.path.removeprefix("/v1/").split("/"),
            _nested(parse_qsl(body)), _nested(list(request.url.params.multi_items())),
        )  # fmt: skip
        if isinstance(answer, httpx.Response):
            return answer
        if key:
            self.answers[key] = (f"{request.url.path} {body}", json.loads(json.dumps(answer)))
        return httpx.Response(200, json=answer)

    @staticmethod
    def error(status: int, **values: str) -> httpx.Response:
        return httpx.Response(status, json={"error": {"message": "segredo do pedido", **values}})

    def listed(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        return {"object": "list", "data": sorted(items, key=lambda item: -item["created"])}

    def route(self, method: str, path: list[str], data: dict, query: dict) -> Any:
        name, ref, action = (*path, None, None)[:3]
        if name == "prices" and method == "POST":
            return self.add("price", "price", lookup_key=data["lookup_key"], product="prod_1",
                            amount=int(data["unit_amount"]), recurring=data["recurring"],
                            currency=data["currency"])  # fmt: skip
        if name == "prices":
            wanted = list(query["lookup_keys"].values())
            return self.listed([p for p in self.kind("price") if p["lookup_key"] in wanted])
        if (name, method, ref) == ("checkout", "POST", "sessions") and action is None:
            url = "https://checkout.stripe.com/c/pay/" + "x" * 700
            return self.add("cs_test", "checkout.session", status="open", subscription=None,
                            url=url, data=data)  # fmt: skip
        if name == "checkout" and action is None:
            sub = query["subscription"]
            return self.listed(
                [s for s in self.kind("checkout.session") if s["subscription"] == sub]
            )
        if name == "checkout":
            ref, action = action, (*path, None)[3]
        if name == "invoices" and ref is None:
            return self.listed([
                i for i in self.kind("invoice") if i["sub"] == query["subscription"]
                and query.get("status") in {None, i["status"]}
            ])  # fmt: skip
        if name == "subscription_schedules" and ref is None:
            return self.schedule(data["from_subscription"])
        item = self.objects.get(ref or "")
        if item is None:
            return self.error(404, code="resource_missing")
        if method == "GET":
            return item
        return getattr(self, f"on_{name}")(method, item, action, data)

    def on_checkout(self, _method: str, item: dict, action: str, _data: dict) -> Any:
        assert action == "expire"
        if item["status"] != "open":
            return self.error(400, type="invalid_request_error")
        return item | self.put(item, status="expired", url=None)

    def on_invoices(self, _method: str, item: dict, action: str, _data: dict) -> Any:
        assert action == "void"
        return self.put(item, status="void")

    def on_subscriptions(self, method: str, item: dict, _action: str, data: dict) -> Any:
        if item["status"] == "canceled":
            return self.error(404, code="resource_missing")
        if method == "DELETE":
            return self.put(item, status="canceled")
        if item["schedule"]:  # A agenda manda na assinatura.
            return self.error(400, type="invalid_request_error")
        if "cancel_at_period_end" in data:
            self.put(item, cancel_at_period_end=data["cancel_at_period_end"] == "true")
        if "items" in data:
            change, row = data["items"]["0"], item["items"]["data"][0]
            assert change["id"] == row["id"]
            assert data["proration_behavior"] == "always_invoice"
            assert data["payment_behavior"] == "error_if_incomplete"
            if self.decline:
                return self.error(402, type="card_error")
            row["price"] = self.objects[change["price"]]
            self.invoice(item, 7_500)
        return item

    def on_subscription_schedules(self, _method: str, item: dict, action: str, data: dict) -> Any:
        sub = self.objects[item["subscription"]]
        if action == "release":
            self.put(sub, schedule=None)
            return self.put(item, status="released")
        assert data["end_behavior"] == "release"
        first, second = data["phases"]["0"], data["phases"]["1"]
        assert int(first["start_date"]) == item["phases"][0]["start_date"]
        end = int(first["end_date"])
        assert end == sub["items"]["data"][0]["current_period_end"]
        assert second["proration_behavior"] == "none" and second["duration"]["interval"]
        return self.put(item, phases=[
            {"start_date": int(first["start_date"]), "end_date": end,
             "items": [{"price": self.objects[first["items"]["0"]["price"]]}]},
            {"start_date": end, "end_date": end + 30 * DAY,
             "items": [{"price": self.objects[second["items"]["0"]["price"]]}]},
        ])  # fmt: skip

    def put(self, item: dict, **changes: Any) -> dict[str, Any]:
        item.update(changes)
        return item

    def schedule(self, ref: str) -> dict[str, Any]:
        sub = self.objects[ref]
        row = sub["items"]["data"][0]
        item = self.add(
            "sub_sched", "subscription_schedule", subscription=ref, status="active",
            phases=[{"start_date": row["current_period_start"],
                     "end_date": row["current_period_end"], "items": [{"price": row["price"]}]}],
        )  # fmt: skip
        self.put(sub, schedule=item["id"])
        return item

    def invoice(self, sub: dict, amount: int, status: str = "paid") -> dict[str, Any]:
        paid = _now() if status == "paid" else None
        return self.add("in", "invoice", sub=sub["id"], status=status, amount_due=amount,
                        currency="brl", status_transitions={"paid_at": paid},
                        hosted_invoice_url="https://invoice.stripe.com/i/x")  # fmt: skip

    # O que acontece do lado de lá

    def pay(self, session_ref: str) -> dict[str, Any]:
        session = self.objects[session_ref]
        price = self.objects[session["data"]["line_items"]["0"]["price"]]
        trial = int(session["data"].get("subscription_data", {}).get("trial_period_days", 0))
        row = {"id": "si_1", "price": price, "current_period_start": _now(),
               "current_period_end": _now() + (trial or 30) * DAY}  # fmt: skip
        sub = self.add("sub", "subscription", status="trialing" if trial else "active",
                       items={"data": [row]}, cancel_at_period_end=False, cancel_at=None,
                       schedule=None)  # fmt: skip
        self.put(session, status="complete", subscription=sub["id"])
        if not trial:
            self.invoice(sub, price["amount"])
        return sub

    def fail_renewal(self, sub: dict, days_ago: int) -> dict[str, Any]:
        for before in self.kind("invoice"):
            before["created"] -= 30 * DAY
        self.put(sub, status="past_due")
        return self.put(self.invoice(sub, 10_000, "open"), created=_now() - days_ago * DAY)


def _provider(fake: FakeStripe) -> StripeProvider:
    client = httpx.Client(
        transport=httpx.MockTransport(fake), base_url="https://api.stripe.com/v1/"
    )
    return StripeProvider(client)


@pytest.fixture
def stripe(monkeypatch) -> FakeStripe:
    fake = FakeStripe()
    test_mode = replace(
        settings, environment="test", billing_provider="stripe", billing_stripe_key="sk_test_x",
        billing_stripe_webhook_secret=SECRET, public_url="https://clinica.example",
    )  # fmt: skip
    for module in (billing_providers, stripe_billing):
        monkeypatch.setattr(module, "settings", test_mode)
    monkeypatch.setattr(stripe_billing, "_client", lambda: _provider(fake).client)
    return fake


def _notify(sub: dict[str, Any], **extra: Any):
    event = {"id": f"evt_{sub['id']}_{sub['status']}", "type": "customer.subscription.updated",
             "livemode": False, "data": {"object": sub}, **extra}  # fmt: skip
    body = json.dumps(event).encode()
    headers = {"Stripe-Signature": stripe_signature(SECRET, _now(), body)}
    return TestClient(app).post("/api/billing/webhooks/stripe", content=body, headers=headers)


def _page(shop: Shop) -> str:  # noqa: F811
    shop.db.expire_all()
    newest = select(BillingCheckoutModel).order_by(BillingCheckoutModel.id.desc())
    return shop.db.scalars(newest).first().provider_ref


@pytest.fixture
def running(stripe: FakeStripe, shop: Shop) -> dict[str, Any]:  # noqa: F811
    _ok(shop.checkout())
    sub = stripe.pay(_page(shop))
    assert _notify(sub).status_code == 200
    return sub


# O caminho todo -------------------------------------------------------------------------------


def test_the_page_opens_and_only_the_notice_starts_the_subscription(
    stripe: FakeStripe, shop: Shop  # noqa: F811
) -> None:
    url = _ok(shop.checkout())["url"]
    assert url.startswith("https://checkout.stripe.com/") and len(url) > 500
    asked = stripe.objects[_page(shop)]["data"]
    assert asked["mode"] == "subscription"
    assert asked["success_url"] == asked["cancel_url"] == "https://clinica.example/organization"
    sub = stripe.pay(_page(shop))
    assert shop.read()["subscription"] is None
    assert _notify(sub).status_code == 200
    state = shop.read()
    assert state["provider"] == "stripe"
    assert state["subscription"]["status"] == "active"
    assert state["subscription"]["price"]["id"] == shop.prices["practice"]
    assert [item["amount"] for item in state["invoices"]] == [10_000]
    assert shop.organization().plan == "practice"


def test_stripe_learns_nothing_about_who_subscribes(stripe: FakeStripe, shop: Shop) -> None:  # noqa: F811
    _ok(shop.checkout())
    sent = json.dumps([stripe.objects, stripe.answers]) + str([dict(h) for h in stripe.headers])
    for private in ("clinica-b", "@", shop.organization().name):
        assert private not in sent.replace("https://clinica.example", "")


def test_each_price_is_registered_once(stripe: FakeStripe, shop: Shop) -> None:  # noqa: F811
    _ok(shop.checkout(key="contratar-0001"))
    _ok(shop.checkout(key="contratar-0002"))
    assert len(stripe.kind("price")) == 1
    assert [item["status"] for item in stripe.kind("checkout.session")] == ["expired", "open"]


def test_the_trial_is_asked_only_the_first_time(stripe: FakeStripe, shop: Shop) -> None:  # noqa: F811
    _ok(shop.checkout("trial"))
    sub = stripe.pay(_page(shop))
    _notify(sub)
    state = shop.read()["subscription"]
    assert state["status"] == "trialing"
    assert state["period_end"] == (datetime.now(UTC) + timedelta(days=14)).date().isoformat()
    _notify(stripe.put(sub, status="canceled"))
    _ok(shop.checkout("trial", key="contratar-0002"))
    assert "subscription_data" not in stripe.objects[_page(shop)]["data"]


def test_going_up_is_charged_now_and_a_refused_card_changes_nothing(
    stripe: FakeStripe, shop: Shop, running: dict  # noqa: F811
) -> None:
    stripe.decline = True
    refused = shop.change("clinic")
    assert (refused.status_code, _code(refused)) == (402, "payment_declined")
    assert "segredo" not in refused.text
    assert shop.read()["subscription"]["price"]["id"] == shop.prices["practice"]
    stripe.decline = False
    state = _ok(shop.change("clinic", key="trocar-00002"))
    assert state["subscription"]["price"]["id"] == shop.prices["clinic"]
    assert sorted(item["amount"] for item in state["invoices"]) == [7_500, 10_000]


def test_going_down_waits_and_can_be_given_up(
    stripe: FakeStripe, shop: Shop, running: dict  # noqa: F811
) -> None:
    _ok(shop.change("clinic"))
    state = _ok(shop.change("practice", key="trocar-00002"))["subscription"]
    assert state["price"]["id"] == shop.prices["clinic"]
    assert state["pending_price"]["id"] == shop.prices["practice"]
    state = _ok(shop.change("clinic", key="trocar-00003"))["subscription"]
    assert state["pending_price"] is None and running["schedule"] is None


def test_repeating_a_downgrade_whose_answer_was_lost_keeps_it(
    stripe: FakeStripe, shop: Shop, running: dict  # noqa: F811
) -> None:
    _ok(shop.change("clinic"))
    for _ in range(2):  # A tela repete com a mesma chave quando a resposta se perde.
        state = _ok(shop.change("practice", key="trocar-00002"))["subscription"]
        assert state["pending_price"]["id"] == shop.prices["practice"]
    _ok(shop.change("clinic", key="trocar-00003"))
    stripe.broken = lambda request: (
        httpx.Response(500)
        if re.search(r"subscription_schedules/[^/]+$", request.url.path)
        and request.method == "POST" else None
    )  # fmt: skip
    assert shop.change("practice", key="trocar-00004").status_code == 503
    stripe.broken = lambda _request: None
    state = _ok(shop.change("practice", key="trocar-00004"))["subscription"]
    assert state["pending_price"]["id"] == shop.prices["practice"]


def test_a_refused_card_keeps_the_change_that_was_waiting_and_can_be_tried_again(
    stripe: FakeStripe, shop: Shop, running: dict  # noqa: F811
) -> None:
    _ok(shop.change("clinic_year"))
    stripe.decline = True
    assert shop.change("clinic", key="trocar-00002").status_code == 402
    _ok(shop.admin.post("/api/subscription/refresh"))
    assert shop.read()["subscription"]["pending_price"]["id"] == shop.prices["clinic_year"]
    # Cartão trocado: a tela repete o mesmo pedido, com a mesma chave.
    stripe.decline = False
    state = _ok(shop.change("clinic", key="trocar-00002"))["subscription"]
    assert state["price"]["id"] == shop.prices["clinic"] and state["pending_price"] is None


def test_a_refusal_about_one_organization_does_not_stop_the_check_of_the_others(
    stripe: FakeStripe, shop: Shop, running: dict, monkeypatch  # noqa: F811
) -> None:
    done = []

    def refuse(db, institution_id, _provider):
        done.append(institution_id)
        raise BillingError("provider_refused", "recusado")

    monkeypatch.setattr(subscription_service, "catch_up", refuse)
    result = check_all(shop.db)
    everyone = set(shop.db.scalars(select(InstitutionModel.id)))
    assert set(done) == everyone and result.unavailable == len(everyone)


def test_who_used_the_simulator_can_subscribe_through_stripe(
    shop: Shop, monkeypatch, request  # noqa: F811
) -> None:
    shop.subscribe()
    request.getfixturevalue("stripe")
    assert shop.read()["subscription"] is None
    assert _ok(shop.checkout(key="contratar-0009"))["url"].startswith("https://checkout.stripe.com/")


def test_going_up_or_cancelling_first_gives_up_the_change_that_was_waiting(
    stripe: FakeStripe, shop: Shop, running: dict  # noqa: F811
) -> None:
    _ok(shop.change("clinic_year"))
    assert running["schedule"]
    _ok(shop.change("clinic", key="trocar-00002"))
    assert running["schedule"] is None
    _ok(shop.change("practice", key="trocar-00003"))
    state = _ok(shop.admin.post("/api/subscription/cancel"))["subscription"]
    assert state["cancelling"] and state["pending_price"] is None
    state = _ok(shop.admin.post("/api/subscription/resume"))["subscription"]
    assert not state["cancelling"]


def test_who_owes_sees_the_invoice_and_loses_the_unpaid_period_when_ending(
    stripe: FakeStripe, shop: Shop, running: dict  # noqa: F811
) -> None:
    invoice = stripe.fail_renewal(running, days_ago=3)
    _notify(running)
    late = today() - timedelta(days=3)
    state = shop.read()["subscription"]
    assert (state["status"], state["late_since"]) == ("past_due", late.isoformat())
    assert _ok(shop.admin.post("/api/subscription/payment"))["url"] == invoice["hosted_invoice_url"]
    state = _ok(shop.admin.post("/api/subscription/cancel"))["subscription"]
    assert state["status"] == "canceled" and invoice["status"] == "void"
    assert shop.organization().subscribed_until == late + timedelta(days=10)


def test_ending_is_finished_when_the_first_try_stopped_halfway(
    stripe: FakeStripe, running: dict
) -> None:
    invoice = stripe.fail_renewal(running, days_ago=3)
    stripe.broken = lambda request: (
        httpx.Response(500) if request.url.path.endswith("/void") else None
    )
    with pytest.raises(ProviderUnavailable):
        _provider(stripe).cancel(running["id"], at_once=True)
    stripe.broken = lambda _request: None
    _provider(stripe).cancel(running["id"], at_once=True)
    assert (running["status"], invoice["status"]) == ("canceled", "void")


# O que pode dar errado ------------------------------------------------------------------------


def _raises(exc: type[Exception]) -> Callable[[httpx.Request], httpx.Response]:
    def fail(request: httpx.Request) -> httpx.Response:
        raise exc("caiu", request=request)

    return fail


@pytest.mark.parametrize("broken", [
    _raises(httpx.ConnectError), _raises(httpx.ReadTimeout),
    lambda _r: httpx.Response(429), lambda _r: httpx.Response(409),
    lambda _r: httpx.Response(500, text="<html>"), lambda _r: httpx.Response(401, json={}),
    lambda _r: httpx.Response(302, headers={"location": "https://outro.example"}),
    lambda _r: httpx.Response(200, text="não é json"), lambda _r: httpx.Response(200, json=[]),
    lambda _r: httpx.Response(200, json={"id": "sub_1", "livemode": True}),
    lambda _r: httpx.Response(200, json={"id": "sub_1", "status": "novo", "items": {"data": []}}),
])  # fmt: skip
def test_an_answer_that_cannot_be_trusted_is_tried_again_later(broken) -> None:
    fake = FakeStripe()
    fake.broken = broken
    with pytest.raises(ProviderUnavailable):
        _provider(fake).subscription("sub_1")


def test_a_refusal_is_told_without_what_the_provider_wrote(stripe: FakeStripe) -> None:
    stripe.broken = lambda _request: FakeStripe.error(400, type="invalid_request_error")
    with pytest.raises(BillingError) as refused:
        _provider(stripe).resume("sub_1")
    assert refused.value.code == "provider_refused" and "segredo" not in str(refused.value)


def test_a_price_made_by_hand_at_the_provider_gives_no_plan(
    stripe: FakeStripe, shop: Shop  # noqa: F811
) -> None:
    _ok(shop.checkout())
    sub = stripe.pay(_page(shop))
    sub["items"]["data"][0]["price"] = {"id": "price_x", "lookup_key": None}
    assert _notify(sub).status_code == 200
    assert shop.read()["subscription"] is None
    events = _ok(shop.operator.get("/api/platform/billing/events"))
    assert events[0]["problem"] == "unknown_price"


def test_what_is_not_there_is_nothing(stripe: FakeStripe) -> None:
    provider = _provider(stripe)
    assert provider.subscription("sub_x") is None
    assert provider.subscription_of("cs_x") is None
    provider.expire_checkout("cs_x")


def test_a_notice_from_real_money_is_refused(stripe: FakeStripe, running: dict) -> None:
    assert _notify(running, id="evt_real", livemode=True).status_code == 401


def test_every_write_says_which_version_it_speaks_and_lookups_carry_no_key(
    stripe: FakeStripe, running: dict
) -> None:
    for (method, _path), headers in zip(stripe.calls, stripe.headers, strict=True):
        assert headers["stripe-version"] == stripe_billing.API_VERSION
        assert method == "POST" or "idempotency-key" not in headers


@pytest.mark.parametrize("key", ["", "sk_live_x", "rk_live_x", "pk_test_x"])
def test_only_a_test_key_starts_the_application(key: str) -> None:
    config = replace(settings, environment="test", billing_provider="stripe",
                     billing_stripe_key=key, billing_stripe_webhook_secret=SECRET)  # fmt: skip
    with pytest.raises(RuntimeError, match="chave de teste") as refused:
        validate_runtime_settings(config)
    assert not key or key not in str(refused.value)


def test_a_test_key_does_not_give_plans_away_from_the_local_environment() -> None:
    config = replace(
        settings, environment="production", billing_provider="stripe",
        billing_stripe_key="sk_test_x", billing_stripe_webhook_secret=SECRET,
    )  # fmt: skip
    with pytest.raises(RuntimeError, match="plano sem pagamento"):
        validate_runtime_settings(config)


# O formato, contra o simulador oficial --------------------------------------------------------


@pytest.mark.skipif(
    not os.getenv("PRESCRIPTA_TEST_STRIPE_MOCK"), reason="Precisa do stripe-mock em execução."
)
def test_the_official_mock_accepts_every_request(monkeypatch) -> None:
    mock = httpx.Client(
        base_url=f"{os.environ['PRESCRIPTA_TEST_STRIPE_MOCK'].rstrip('/')}/v1/",
        headers={"Authorization": "Bearer sk_test_123"},
    )
    fake, problems, seen = FakeStripe(), [], set()

    def both(request: httpx.Request) -> httpx.Response:
        answer = mock.request(
            request.method, str(request.url).split("/v1/")[1], content=request.content,
            headers={k: v for k, v in request.headers.items() if k == "content-type"},
        )  # fmt: skip
        route = re.sub(r"(cs_test|sub_sched|sub|in)_\d+", "id", request.url.path)
        seen.add((request.method, route))
        if answer.status_code != 200:
            problems.append((request.method, request.url.path, answer.text))
        return fake(request)

    provider = StripeProvider(httpx.Client(
        transport=httpx.MockTransport(both), base_url="https://api.stripe.com/v1/"
    ))  # fmt: skip
    small, large = (
        BillingPriceModel(id=n, plan="clinic", interval="month", currency="BRL",
                          amount=n * 1000, trial_days=14)
        for n in (1, 2)
    )  # fmt: skip
    unused, _ = provider.open_checkout(small, trial=True, key="a")
    provider.expire_checkout(unused)
    session, _ = provider.open_checkout(small, trial=True, key="b")
    sub = fake.pay(session)
    provider.change(sub["id"], large, at_once=True, key="c")
    provider.change(sub["id"], small, at_once=False, key="d")
    assert provider.subscription(sub["id"]).pending_price_ref == "1"
    provider.cancel(sub["id"], at_once=False)
    provider.resume(sub["id"])
    fake.fail_renewal(sub, 1)
    provider.payment_page(sub["id"])
    provider.cancel(sub["id"], at_once=True)
    assert provider.subscription(sub["id"]).status == Status.CANCELED
    assert not problems
    assert len(seen) >= 15, sorted(seen)
