"""Assinatura do Prescripta: contratar, avisos do fornecedor, troca, atraso e cancelamento."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_organizations import Person, _code, clinic_admin, operator  # noqa: F401  (fixtures)

from app.cli.subscriptions import check_all
from app.core.config import settings, validate_runtime_settings
from app.database.billing_models import (
    BillingEventModel,
    BillingSimulatedModel,
    BillingSubscriptionModel,
)
from app.database.models import AuditEventModel, InstitutionModel
from app.domain.user import UserRole
from app.main import app
from app.services import billing_providers
from app.services.billing_providers import ProviderUnavailable, SimulatedProvider
from app.services.organization_archive import purge
from app.services.organization_service import OrganizationError

ORG = "clinica-b"


def today() -> date:
    """Perguntado a cada uso: a suíte pode atravessar a meia-noite."""

    return datetime.now(UTC).date()


@dataclass
class Shop:
    operator: Person
    admin: Person
    db: Session
    prices: dict[str, int]

    def read(self) -> dict[str, Any]:
        return _ok(self.admin.get("/api/subscription"))

    def checkout(self, price: str = "practice", key: str = "contratar-0001"):
        return self.admin.post(
            "/api/subscription/checkouts",
            json={"price_id": self.prices[price]},
            headers={"Idempotency-Key": key},
        )

    def pay(self, url: str, outcome: str = "paid"):
        reference = url.rsplit("/", 1)[1]
        return self.admin.post(
            f"/api/subscription/simulator/{reference}", json={"outcome": outcome}
        )

    def subscribe(self, price: str = "practice") -> dict[str, Any]:
        assert self.pay(_ok(self.checkout(price))["url"]).status_code == 202
        return self.read()

    def change(self, price: str, key: str = "trocar-00001"):
        return self.admin.post(
            "/api/subscription/change",
            json={"price_id": self.prices[price]},
            headers={"Idempotency-Key": key},
        )

    def advance(self, outcome: str = "paid") -> dict[str, Any]:
        _ok(self.operator.post(
            f"/api/platform/billing/simulator/{ORG}/advance", json={"outcome": outcome}
        ))  # fmt: skip
        return self.read()

    def organization(self) -> InstitutionModel:
        self.db.expire_all()
        return self.db.get(InstitutionModel, ORG)

    def reference(self) -> str:
        self.db.expire_all()
        return self.db.scalars(select(BillingSubscriptionModel.provider_ref)).one()

    def notice(self, **extra: Any) -> tuple[dict[str, str], bytes]:
        signature, body = SimulatedProvider(self.db).message(self.reference(), **extra)
        return {"Stripe-Signature": signature}, body


def _ok(answer) -> Any:
    assert answer.status_code < 300, answer.text
    return answer.json()


def _send(headers: dict[str, str], body: bytes):
    return TestClient(app).post("/api/billing/webhooks/simulated", content=body, headers=headers)


@pytest.fixture
def shop(operator: Person, clinic_admin: Person, db_session: Session) -> Shop:  # noqa: F811
    prices = {}
    for name, plan, interval, amount, trial in (
        ("practice", "practice", "month", 10_000, 0),
        ("clinic", "clinic", "month", 25_000, 0),
        ("clinic_year", "clinic", "year", 250_000, 0),
        ("trial", "clinic", "month", 25_100, 14),
    ):
        prices[name] = _ok(operator.post("/api/platform/billing/prices", json={
            "plan": plan, "interval": interval, "currency": "BRL", "amount": amount,
            "trial_days": trial}))["id"]  # fmt: skip
    return Shop(operator, clinic_admin, db_session, prices)


# Contratar ------------------------------------------------------------------------------------


def test_only_the_provider_makes_a_subscription_start(shop: Shop) -> None:
    assert shop.organization().plan == "complete"
    url = _ok(shop.checkout())["url"]
    # Voltar da página, sem confirmação do fornecedor, não muda nada.
    state = shop.read()
    assert (state["subscription"], state["waiting_checkout"]) == (None, url)
    declined = shop.pay(url, "declined")
    assert (declined.status_code, _code(declined)) == (402, "payment_declined")
    assert shop.organization().plan == "complete"
    assert shop.pay(url).status_code == 202
    state = shop.read()
    assert state["subscription"]["status"] == "active"
    assert (state["waiting_checkout"], state["subscription"]["writes_until"]) == (None, None)
    assert [(item["status"], item["amount"]) for item in state["invoices"]] == [("paid", 10_000)]
    assert shop.organization().plan == "practice"
    assert _code(shop.pay(url)) == "checkout_closed"


def test_two_clicks_open_one_page_and_only_the_last_page_works(shop: Shop) -> None:
    first = _ok(shop.checkout())["url"]
    assert _ok(shop.checkout())["url"] == first
    assert _code(shop.checkout("clinic")) == "idempotency_key_reused"
    second = _ok(shop.checkout("clinic", key="contratar-0002"))["url"]
    assert _code(shop.pay(first)) == "checkout_closed"
    assert shop.pay(second).status_code == 202
    assert _code(shop.checkout(key="contratar-0003")) == "already_subscribed"


def test_a_trial_charges_nothing_and_happens_once(shop: Shop) -> None:
    state = shop.subscribe("trial")
    assert state["subscription"]["status"] == "trialing"
    assert state["subscription"]["period_end"] == str(today() + timedelta(days=14))
    assert (state["invoices"], state["trial_available"]) == ([], False)
    _ok(shop.admin.post("/api/subscription/cancel"))
    assert shop.advance()["subscription"]["status"] == "canceled"
    url = _ok(shop.checkout("trial", key="contratar-0009"))["url"]
    shop.pay(url)
    state = shop.read()
    assert (state["subscription"]["status"], len(state["invoices"])) == ("active", 1)


def test_the_choice_shows_what_would_be_lost_and_what_is_over_the_limit(shop: Shop) -> None:
    shop.organization().limit_overrides = {"users": 0}
    shop.db.commit()
    options = {item["id"]: item for item in shop.read()["options"]}
    small = options[shop.prices["practice"]]
    assert {"research", "medication_safety"} <= set(small["loses"])
    assert small["over"] == ["users"]


# Avisos ---------------------------------------------------------------------------------------


def test_a_repeated_notice_is_accepted_and_does_nothing(shop: Shop) -> None:
    shop.subscribe()
    headers, body = shop.notice()
    before = shop.read()
    for _ in range(3):
        assert _send(headers, body).status_code == 200
    after = shop.read()
    assert after["invoices"] == before["invoices"]
    event = shop.db.scalars(
        select(BillingEventModel).order_by(BillingEventModel.id.desc())
    ).first()
    assert (event.repeats, event.attempts, event.problem) == (2, 1, None)


def test_a_notice_without_a_good_signature_changes_nothing(shop: Shop) -> None:
    shop.subscribe()
    headers, body = shop.notice()
    count = shop.db.scalar(select(func.count()).select_from(BillingEventModel))
    assert _send({}, body).status_code == 401
    assert _send(headers, body + b" ").status_code == 401
    old = {"Stripe-Signature": headers["Stripe-Signature"].replace("t=1", "t=0", 1)}
    assert _send(old, body).status_code == 401
    assert _send(headers, b"x" * 100_001).status_code == 413
    assert shop.db.scalar(select(func.count()).select_from(BillingEventModel)) == count


def test_an_old_notice_that_arrives_late_does_not_bring_the_past_back(shop: Shop) -> None:
    shop.subscribe()
    headers, body = shop.notice(kind="customer.subscription.created")
    _ok(shop.change("clinic"))
    assert _send(headers, body).status_code == 200
    assert shop.organization().plan == "clinic"


def test_a_notice_never_decides_by_what_it_says(shop: Shop, monkeypatch) -> None:
    """O corpo pode dizer qualquer coisa: só a consulta ao fornecedor vale."""

    shop.subscribe()
    provider = SimulatedProvider(shop.db)
    moment = int(datetime.now(UTC).timestamp())
    lie = json.dumps({"id": "evt_mentira", "type": "customer.subscription.updated", "data": {
        "object": {"object": "subscription", "id": shop.reference(), "status": "canceled",
                   "plan": "complete"}}}).encode()  # fmt: skip
    signature = billing_providers.stripe_signature(provider._secret, moment, lie)
    assert _send({"Stripe-Signature": signature}, lie).status_code == 200
    assert shop.read()["subscription"]["status"] == "active"
    assert shop.organization().plan == "practice"


def test_a_notice_about_an_unknown_subscription_is_kept_with_the_reason(shop: Shop) -> None:
    signature, body = SimulatedProvider(shop.db).message("sub_de_outro_lugar")
    assert _send({"Stripe-Signature": signature}, body).status_code == 200
    events = _ok(shop.operator.get("/api/platform/billing/events"))
    assert events[0]["problem"] == "unknown_subscription"


def test_a_subscription_that_did_not_start_here_belongs_to_nobody(shop: Shop, monkeypatch) -> None:
    """A mesma conta no fornecedor pode vender outros produtos."""

    shop.subscribe()
    view = SimulatedProvider(shop.db).subscription(shop.reference())
    foreign = replace(view, ref="sub_de_outro_produto", checkout_ref="cs_de_outro_produto")
    monkeypatch.setattr(SimulatedProvider, "subscription", lambda _self, _ref: foreign)
    signature, body = SimulatedProvider(shop.db).message(foreign.ref)
    assert _send({"Stripe-Signature": signature}, body).status_code == 200
    events = _ok(shop.operator.get("/api/platform/billing/events"))
    assert events[0]["problem"] == "unknown_checkout"
    assert shop.db.scalar(select(func.count(BillingSubscriptionModel.id))) == 1


def test_when_the_provider_is_down_the_reconciliation_catches_up(shop: Shop, monkeypatch) -> None:
    url = _ok(shop.checkout())["url"]
    real = SimulatedProvider.subscription

    def down(_self, _ref):
        raise ProviderUnavailable

    monkeypatch.setattr(SimulatedProvider, "subscription", down)
    assert shop.pay(url).status_code == 202
    assert shop.read()["subscription"] is None
    monkeypatch.setattr(SimulatedProvider, "subscription", real)
    result = _ok(shop.operator.post("/api/platform/billing/reconcile"))
    assert result["unavailable"] == 0
    assert shop.read()["subscription"]["status"] == "active"
    # Aviso perdido: o fornecedor mudou e ninguém contou.
    shop.db.expire_all()
    SimulatedProvider(shop.db).cancel(shop.reference(), at_once=False)
    shop.db.commit()
    assert shop.read()["subscription"]["cancelling"] is False
    result = _ok(shop.operator.post("/api/platform/billing/reconcile"))
    assert (result["checked"], result["changed"]) == (1, 1)
    assert shop.read()["subscription"]["cancelling"] is True
    assert _ok(shop.operator.post("/api/platform/billing/reconcile"))["changed"] == 0


def _pay_unseen(shop: Shop, url: str, monkeypatch) -> None:
    """O pagamento acontece, mas o aviso chega com a consulta fora do ar."""

    def down(_self, _ref):
        raise ProviderUnavailable

    with monkeypatch.context() as patch:
        patch.setattr(SimulatedProvider, "subscription", down)
        assert shop.pay(url).status_code == 202
        assert _code(shop.checkout("clinic", key="contratar-0002")) == "provider_unavailable"
    assert shop.read()["subscription"] is None


def test_a_page_already_paid_is_found_instead_of_opening_another(shop: Shop, monkeypatch) -> None:
    _pay_unseen(shop, _ok(shop.checkout())["url"], monkeypatch)
    assert _ok(shop.checkout("clinic", key="contratar-0002"))["url"] is None
    state = shop.read()
    assert (state["subscription"]["price"]["plan"], state["waiting_checkout"]) == ("practice", None)
    kinds = select(func.count()).where(BillingSimulatedModel.kind == "subscription")
    assert shop.db.scalar(kinds) == 1


def test_who_already_paid_can_ask_to_check(shop: Shop, monkeypatch) -> None:
    _pay_unseen(shop, _ok(shop.checkout())["url"], monkeypatch)
    state = _ok(shop.admin.post("/api/subscription/refresh"))
    assert (state["subscription"]["status"], state["waiting_checkout"]) == ("active", None)


def test_the_reconciliation_finds_a_subscription_nobody_was_told_about(shop: Shop) -> None:
    url = _ok(shop.checkout())["url"]
    SimulatedProvider(shop.db).pay_checkout(url.rsplit("/", 1)[1])
    shop.db.commit()
    result = _ok(shop.operator.post("/api/platform/billing/reconcile"))
    assert (result["checked"], result["changed"]) == (1, 1)
    assert shop.read()["subscription"]["status"] == "active"
    # A página que ninguém pagou continua como está.
    assert _ok(shop.operator.post("/api/platform/billing/reconcile"))["changed"] == 0


# Trocar, atrasar e cancelar -------------------------------------------------------------------


def test_the_scheduled_check_finds_it_without_anybody_asking(shop: Shop, monkeypatch) -> None:
    url = _ok(shop.checkout())["url"]
    SimulatedProvider(shop.db).pay_checkout(url.rsplit("/", 1)[1])
    shop.db.commit()
    shop.admin.get("/api/subscription")
    assert shop.read()["subscription"] is None
    saved = []
    monkeypatch.setattr(shop.db, "commit", lambda: saved.append(shop.db.flush()))
    result = check_all(shop.db)
    assert (result.checked, result.changed, result.unavailable) == (1, 1, 0)
    # Uma organização por transação: a consulta à rede de uma não trava as outras.
    assert len(saved) > shop.db.scalar(select(func.count()).select_from(InstitutionModel))
    assert shop.organization().plan == "practice"


def test_the_scheduled_check_does_nothing_with_billing_off(shop: Shop, monkeypatch) -> None:
    monkeypatch.setattr(billing_providers, "settings", replace(settings, billing_provider="off"))
    assert check_all(shop.db) is None


def test_who_owes_can_pay_the_open_invoice(shop: Shop) -> None:
    shop.subscribe()
    assert _code(shop.admin.post("/api/subscription/payment")) == "nothing_due"
    shop.advance("declined")
    shop.advance("declined")
    url = _ok(shop.admin.post("/api/subscription/payment"))["url"]
    page = _ok(shop.admin.get(f"/api/subscription/simulator/{url.rsplit('/', 1)[1]}"))
    assert (page["status"], page["amount"], page["trial_days"]) == ("open", 10_000, 0)
    assert _code(shop.pay(url, "declined")) == "payment_declined"
    assert shop.pay(url).status_code == 202
    state = shop.read()
    assert state["subscription"]["status"] == "active"
    assert {item["status"] for item in state["invoices"]} == {"paid"}
    assert _code(shop.pay(url)) == "checkout_closed"


def test_cancelling_what_is_not_paid_ends_it_and_lets_start_again(shop: Shop) -> None:
    shop.subscribe("clinic_year")
    shop.advance("declined")
    state = _ok(shop.admin.post("/api/subscription/cancel"))
    assert state["subscription"]["status"] == "canceled"
    # O ano que não foi pago não vira acesso: fica só a carência.
    assert state["subscription"]["writes_until"] == str(today() + timedelta(days=10))
    assert {item["status"] for item in state["invoices"]} == {"paid", "void"}
    again = _ok(shop.checkout(key="voltar-00001"))["url"]
    assert shop.pay(again).status_code == 202
    assert shop.read()["subscription"]["status"] == "active"


def test_a_cancellation_is_undone_only_while_the_period_runs(shop: Shop) -> None:
    shop.subscribe()
    _ok(shop.admin.post("/api/subscription/cancel"))
    item = shop.db.scalar(
        select(BillingSubscriptionModel).execution_options(populate_existing=True)
    )
    item.period_end = today() - timedelta(days=1)
    shop.db.commit()
    assert _code(shop.admin.post("/api/subscription/resume")) == "subscription_ended"


def test_a_downgrade_waiting_is_given_up_even_when_the_price_was_retired(shop: Shop) -> None:
    shop.subscribe("clinic")
    _ok(shop.change("practice"))
    _ok(shop.operator.post(f"/api/platform/billing/prices/{shop.prices['clinic']}/retire"))
    state = _ok(shop.change("clinic", key="trocar-00002"))["subscription"]
    assert (state["price"]["plan"], state["pending_price"]) == ("clinic", None)


def test_going_up_is_immediate_and_going_down_waits_for_the_period(shop: Shop) -> None:
    shop.subscribe()
    state = _ok(shop.change("clinic"))
    assert state["subscription"]["price"]["plan"] == "clinic"
    assert state["invoices"][0]["amount"] == 15_000
    # A mesma chave repete a resposta, sem cobrar a diferença outra vez.
    assert len(_ok(shop.change("clinic"))["invoices"]) == 2
    state = _ok(shop.change("practice", key="trocar-00002"))
    assert state["subscription"]["price"]["plan"] == "clinic"
    assert state["subscription"]["pending_price"]["plan"] == "practice"
    assert shop.organization().plan == "clinic"
    state = shop.advance()
    assert state["subscription"]["price"]["plan"] == "practice"
    assert state["subscription"]["pending_price"] is None
    assert state["invoices"][0]["amount"] == 10_000
    assert shop.organization().plan == "practice"


def test_a_yearly_price_waits_for_the_month_already_paid(shop: Shop) -> None:
    shop.subscribe("clinic")
    state = _ok(shop.change("clinic_year"))
    assert state["subscription"]["pending_price"]["interval"] == "year"
    end = datetime.fromisoformat(shop.advance()["subscription"]["period_end"]).date()
    assert 365 <= (end - today()).days <= 366


def test_a_declined_payment_gives_time_and_then_only_reading_until_it_is_paid(
    shop: Shop,
) -> None:
    shop.subscribe()
    state = shop.advance("declined")["subscription"]
    until = str(today() + timedelta(days=10))
    assert (state["status"], state["writes_until"]) == ("past_due", until)
    write = {"name": "Clínica B"}
    assert shop.admin.patch("/api/organization", json=write).status_code == 200
    assert _code(shop.change("clinic")) == "payment_late"
    assert shop.advance("declined")["subscription"]["status"] == "unpaid"
    refused = shop.admin.patch("/api/organization", json=write)
    assert _code(refused) == "organization_read_only"
    # Ler, exportar e regularizar continuam possíveis.
    assert shop.admin.get("/api/organization/plan").status_code == 200
    password = {"password": "Admin@12345"}
    assert shop.admin.post("/api/organization/export", json=password).status_code == 200
    assert shop.advance("paid")["subscription"]["status"] == "active"
    assert {item["status"] for item in shop.read()["invoices"]} == {"paid"}
    assert shop.admin.patch("/api/organization", json=write).status_code == 200


def test_cancelling_keeps_the_paid_period_and_erases_nothing(shop: Shop) -> None:
    shop.subscribe()
    state = _ok(shop.admin.post("/api/subscription/cancel"))["subscription"]
    assert (state["cancelling"], state["writes_until"]) == (True, state["period_end"])
    assert _code(shop.change("clinic")) == "cancelling"
    assert _ok(shop.admin.post("/api/subscription/resume"))["subscription"]["writes_until"] is None
    _ok(shop.admin.post("/api/subscription/cancel"))
    state = shop.advance()["subscription"]
    assert (state["status"], state["period_end"]) == ("canceled", str(today() - timedelta(days=1)))
    assert _code(shop.admin.post("/api/subscription/resume")) == "not_subscribed"
    refused = shop.admin.patch("/api/organization", json={"name": "Clínica B"})
    assert _code(refused) == "organization_read_only"
    assert shop.admin.get("/api/users").status_code == 200
    # Voltar a assinar devolve a gravação, com tudo como estava.
    assert shop.pay(_ok(shop.checkout(key="voltar-00001"))["url"]).status_code == 202
    renamed = shop.admin.patch("/api/organization", json={"name": "Clínica B"})
    assert renamed.status_code == 200
    assert len(shop.read()["invoices"]) == 2


def test_leaving_the_system_needs_the_subscription_cancelled(shop: Shop) -> None:
    shop.subscribe()
    asked = {"password": "Admin@12345", "confirmation": ORG, "reason": "Fechando"}
    answer = shop.admin.post("/api/organization/deletion", json=asked)
    assert _code(answer) == "subscription_running", answer.text
    _ok(shop.admin.post("/api/subscription/cancel"))
    assert shop.admin.post("/api/organization/deletion", json=asked).status_code == 200
    # Desfazer o cancelamento deixaria a cobrança correndo depois da exclusão.
    assert _code(shop.admin.post("/api/subscription/resume")) == "organization_not_active"
    refused = shop.checkout(key="contratar-0002")
    assert _code(refused) == "organization_not_active"


def test_asking_to_leave_closes_the_payment_page(shop: Shop) -> None:
    url = _ok(shop.checkout())["url"]
    asked = {"password": "Admin@12345", "confirmation": ORG, "reason": "Fechando"}
    assert shop.admin.post("/api/organization/deletion", json=asked).status_code == 200
    assert _code(shop.pay(url)) == "checkout_closed"


def test_what_was_paid_before_asking_to_leave_still_needs_cancelling(shop: Shop) -> None:
    """O aviso não chegou, mas a página já foi paga: há uma assinatura correndo."""

    url = _ok(shop.checkout())["url"]
    SimulatedProvider(shop.db).pay_checkout(url.rsplit("/", 1)[1])
    shop.db.commit()
    asked = {"password": "Admin@12345", "confirmation": ORG, "reason": "Fechando"}
    answer = shop.admin.post("/api/organization/deletion", json=asked)
    assert _code(answer) == "subscription_running"


def test_nothing_is_erased_while_a_subscription_would_go_on(shop: Shop) -> None:
    shop.subscribe()
    organization = shop.organization()
    organization.status, organization.purge_after = "deletion_requested", datetime.now(UTC)
    shop.db.commit()
    with pytest.raises(OrganizationError, match="assinatura"):
        purge(shop.db, ORG)
    shop.db.rollback()


# Quem pode ------------------------------------------------------------------------------------


def test_each_side_only_reaches_its_own_part(shop: Shop, create_test_user) -> None:
    create_test_user(email="recepcao@b.local", role=UserRole.RECEPCAO, institution_id=ORG)
    desk = Person("recepcao@b.local")
    assert desk.get("/api/subscription").status_code == 403
    for method, path in (("get", "prices"), ("get", "events"), ("post", "reconcile")):
        answer = getattr(shop.admin, method)(f"/api/platform/billing/{path}")
        assert _code(answer) == "operator_only"
    url = _ok(shop.checkout())["url"]
    reference = url.rsplit("/", 1)[1]
    create_test_user(email="admin@c.local", institution_id="clinica-c")
    stranger = Person("admin@c.local")
    assert stranger.get(f"/api/subscription/simulator/{reference}").status_code == 404
    paid = stranger.post(f"/api/subscription/simulator/{reference}", json={"outcome": "paid"})
    assert paid.status_code == 404
    mine = shop.operator.post("/api/subscription/checkouts", json={
        "price_id": shop.prices["clinic"]}, headers={"Idempotency-Key": "operador-1"})  # fmt: skip
    assert _code(mine) == "operator_organization"


def test_the_operator_does_not_change_by_hand_a_plan_that_is_subscribed(shop: Shop) -> None:
    shop.subscribe()
    path = f"/api/platform/organizations/{ORG}/plan"
    answer = shop.operator.put(path, json={"plan": "complete"})
    assert _code(answer) == "plan_from_subscription"
    kept = shop.operator.put(path, json={"plan": "practice", "limits": {"users": 9}})
    assert kept.status_code == 200, kept.text


def test_after_the_subscription_ends_the_operator_can_agree_a_plan_by_hand(shop: Shop) -> None:
    shop.subscribe()
    _ok(shop.admin.post("/api/subscription/cancel"))
    shop.advance()
    write = {"name": "Clínica B"}
    assert _code(shop.admin.patch("/api/organization", json=write)) == "organization_read_only"
    path = f"/api/platform/organizations/{ORG}/plan"
    assert shop.operator.put(path, json={"plan": "complete"}).status_code == 200
    assert shop.admin.patch("/api/organization", json=write).status_code == 200
    # Um aviso atrasado da assinatura que acabou não desfaz o combinado.
    assert _send(*shop.notice()).status_code == 200
    assert shop.organization().plan == "complete"
    assert shop.admin.patch("/api/organization", json=write).status_code == 200


def test_with_billing_off_the_plan_goes_back_to_the_operator(shop: Shop, monkeypatch) -> None:
    shop.subscribe()
    monkeypatch.setattr(billing_providers, "settings", replace(settings, billing_provider="off"))
    path = f"/api/platform/organizations/{ORG}/plan"
    assert shop.operator.put(path, json={"plan": "complete"}).status_code == 200
    assert shop.organization().subscribed_until is None


def test_a_retired_price_leaves_the_options_and_keeps_who_has_it(shop: Shop) -> None:
    shop.subscribe()
    _ok(shop.operator.post(f"/api/platform/billing/prices/{shop.prices['practice']}/retire"))
    state = shop.read()
    assert shop.prices["practice"] not in {item["id"] for item in state["options"]}
    assert state["subscription"]["price"]["retired"] is True
    assert shop.advance()["subscription"]["status"] == "active"


def test_nothing_about_payment_or_provider_reaches_the_trail(shop: Shop) -> None:
    shop.subscribe()
    rows = shop.db.scalars(
        select(AuditEventModel).where(AuditEventModel.action.like("%subscription%"))
    ).all()
    assert {row.action for row in rows} >= {"subscription.checkout_opened", "subscription.synced"}
    assert {row.institution_id for row in rows} == {ORG}
    text_of = " ".join(f"{row.details} {row.resource_id}" for row in rows)
    assert "sub_sim" not in text_of and "10000" not in text_of


def test_the_simulator_is_refused_outside_a_local_environment(monkeypatch) -> None:
    away = replace(settings, environment="production", billing_provider="")
    monkeypatch.setattr(billing_providers, "settings", away)
    assert billing_providers.provider_name() == "off"
    with pytest.raises(RuntimeError, match="plano sem pagamento"):
        validate_runtime_settings(replace(away, billing_provider="simulated"))


def test_with_billing_off_the_page_explains_and_offers_nothing(shop: Shop, monkeypatch) -> None:
    monkeypatch.setattr(billing_providers, "settings", replace(settings, billing_provider="off"))
    assert shop.read()["provider"] == "off"
    assert _code(shop.checkout()) == "billing_off"
    assert _send(*shop_free_notice(shop.db)).status_code == 401


def shop_free_notice(db: Session) -> tuple[dict[str, str], bytes]:
    signature, body = SimulatedProvider(db).message("sub_x")
    return {"Stripe-Signature": signature}, body


# Ao mesmo tempo -------------------------------------------------------------------------------


def test_the_same_notice_many_times_at_once_counts_once(
    concurrent_database: None, shop: Shop
) -> None:
    url = _ok(shop.checkout())["url"]
    provider = SimulatedProvider(shop.db)
    reference = provider.pay_checkout(url.rsplit("/", 1)[1])
    signature, body = provider.message(reference)
    other = provider.message(reference)
    shop.db.commit()
    barrier, codes = threading.Barrier(6), []

    def run(headers: dict[str, str], content: bytes) -> None:
        client = TestClient(app)
        barrier.wait()
        codes.append(client.post("/api/billing/webhooks/simulated", content=content,
                                 headers=headers).status_code)  # fmt: skip

    calls = [({"Stripe-Signature": signature}, body)] * 4
    calls += [({"Stripe-Signature": other[0]}, other[1])] * 2
    threads = [threading.Thread(target=run, args=call) for call in calls]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert codes == [200] * 6
    shop.db.expire_all()
    assert shop.db.scalar(select(func.count()).select_from(BillingSubscriptionModel)) == 1
    assert shop.db.scalar(select(func.count()).select_from(BillingEventModel)) == 2
    assert len(shop.read()["invoices"]) == 1
    assert shop.db.scalar(select(func.count()).select_from(BillingSimulatedModel)) == 3
