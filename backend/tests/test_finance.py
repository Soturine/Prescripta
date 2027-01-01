"""Financeiro da clínica pela API: cobrança, recebimento, crédito, pacote, repasse e fechamento."""

from __future__ import annotations

import csv
import io
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_clinic_operations import POSTGRES, SP, Clinic, clinic  # noqa: F401  (fixture)

from app.database.clinic_models import ClinicAppointmentModel
from app.database.finance_models import (
    FinanceChargeModel,
    FinanceEntryModel,
    FinancePackageModel,
    FinancePostingModel,
)
from app.database.models import AuditEventModel, InstitutionModel, UserModel
from app.services.organization_archive import export_bytes, purge


def today() -> date:
    """Perguntado a cada uso: a suíte pode atravessar a meia-noite."""

    return datetime.now(SP).date()


CARD = "4111 1111 1111 1111"


@dataclass
class Money:
    clinic: Clinic
    db: Session

    def call(self, method: str, path: str, body: Any = None, who: str = "admin", key: str = ""):
        headers = self.clinic.headers[who] | ({"Idempotency-Key": key} if key else {})
        return self.clinic.client.request(
            method, f"/api/finance/{path}", headers=headers, json=body
        )

    def ok(self, method: str, path: str, body: Any = None, **extra: Any) -> Any:
        answer = self.call(method, path, body, **extra)
        assert answer.status_code < 300, answer.text
        return answer.json() if answer.content else None

    def refused(self, code: str, status: int, *args: Any, **extra: Any) -> None:
        answer = self.call(*args, **extra)
        assert (answer.status_code, answer.json()["detail"]["code"]) == (status, code), answer.text

    def visit(self, days_ago: int = 3, hour: int = 9, **extra: Any) -> int:
        """Atendimento já concluído."""

        starts = datetime.now(SP).replace(hour=hour, minute=0, second=0, microsecond=0)
        # A agenda grava em UTC, e o SQLite devolve sem o fuso.
        starts = (starts - timedelta(days=days_ago)).astimezone(UTC)
        ids = self.clinic.ids
        values = {
            "institution_id": "demo",
            "patient_id": ids["patient"],
            "practitioner_id": ids["doctor"],
            "location_id": ids["location"],
            "service_id": ids["service"],
            "starts_at": starts,
            "ends_at": starts + timedelta(minutes=30),
            "occupied_until": starts + timedelta(minutes=40),
            "status": "completed",
        }
        record = ClinicAppointmentModel(**values | extra)
        self.db.add(record)
        self.db.commit()
        return record.id

    def price(self, amount: int = 15_000, days_ago: int = 60) -> None:
        self.ok(
            "POST",
            "prices",
            {
                "service_id": self.clinic.ids["service"],
                "amount": amount,
                "valid_from": day(-days_ago),
            },
        )

    def charge(self, *visits: int, who: str = "reception", **extra: Any) -> dict:
        lines = [{"appointment_id": visit} for visit in visits or (self.visit(),)]
        return self.ok("POST", "charges", {"due_on": day(10), "lines": lines} | extra, who=who)

    def pay(self, charge: dict, amount: int, who: str = "reception", **extra: Any) -> dict:
        body = {"amount": amount, "method": "pix"} | extra
        return self.ok("POST", f"charges/{charge['id']}/receipts", body, who=who)

    def clean(self) -> bool:
        return self.ok("GET", "problems") == []


def day(offset: int) -> str:
    return str(today() + timedelta(days=offset))


@pytest.fixture
def money(clinic: Clinic, db_session: Session) -> Money:  # noqa: F811
    box = Money(clinic, db_session)
    box.price()
    return box


# Cobrança e recebimento -----------------------------------------------------------------------


def test_a_visit_is_charged_by_the_price_of_its_day_and_paid_in_parts(money: Money) -> None:
    money.price(18_000, days_ago=1)
    visit = money.visit(days_ago=3)
    assert [item["price"] for item in money.ok(
        "GET", f"billable?since={day(-5)}&until={day(0)}", who="reception"
    )] == [15_000]  # fmt: skip
    charge = money.charge(visit)
    assert (charge["total"], charge["left"], charge["state"]) == (15_000, 15_000, "open")
    assert charge["payer_name"] == "Ana Ficticia"
    charge = money.pay(charge, 5_000)
    assert (charge["left"], charge["state"]) == (10_000, "partial")
    charge = money.pay(charge, 10_000, method="cash")
    assert (charge["left"], charge["state"]) == (0, "paid")
    receipts = [item["receipt_number"] for item in charge["entries"] if item["receipt_number"]]
    assert receipts == [charge["number"] + 1, charge["number"] + 2]
    assert money.ok("GET", f"billable?since={day(-5)}&until={day(0)}") == []
    assert money.clean()


def test_nobody_receives_more_than_what_is_left(money: Money) -> None:
    charge = money.charge()
    path = f"charges/{charge['id']}/receipts"
    money.refused("above_balance", 409, "POST", path, {"amount": 15_001, "method": "pix"})
    money.pay(charge, 15_000)
    money.refused("above_balance", 409, "POST", path, {"amount": 1, "method": "pix"})


@pytest.mark.parametrize("amount", [0, -5, 1.5, "10,00", 10_000_000_000])
def test_an_amount_that_is_not_a_plain_integer_is_refused(money: Money, amount: Any) -> None:
    charge = money.charge()
    body = {"amount": amount, "method": "pix"}
    assert money.call("POST", f"charges/{charge['id']}/receipts", body).status_code == 422


def test_the_same_visit_is_charged_once_until_the_charge_is_cancelled(money: Money) -> None:
    visit = money.visit()
    charge = money.charge(visit)
    again = {"due_on": day(1), "lines": [{"appointment_id": visit}]}
    money.refused("already_charged", 409, "POST", "charges", again)
    twice = {"due_on": day(1), "lines": [{"appointment_id": money.visit(hour=10)}] * 2}
    money.refused("already_charged", 409, "POST", "charges", twice)
    paid = money.pay(charge, 1_000)
    cancel = f"charges/{charge['id']}/cancel"
    money.refused("has_settlements", 409, "POST", cancel, {"reason": "Lançada errada"})
    money.ok("POST", f"entries/{paid['entries'][1]['id']}/refunds",
             {"amount": 1_000, "reason": "Pagou a mais"})  # fmt: skip
    cancelled = money.ok("POST", cancel, {"reason": "Lançada errada"})
    assert (cancelled["state"], cancelled["left"]) == ("cancelled", 0)
    money.refused("cancelled", 409, "POST", cancel, {"reason": "De novo"})
    money.refused("cancelled", 409, "POST", f"charges/{charge['id']}/receipts",
                  {"amount": 1, "method": "pix"})  # fmt: skip
    assert money.charge(visit)["id"] != charge["id"]
    assert money.clean()


def test_a_request_sent_twice_with_the_same_key_counts_once(money: Money) -> None:
    body = {"due_on": day(10), "lines": [{"appointment_id": money.visit()}]}
    first = money.ok("POST", "charges", body, key="cobranca-0001")
    assert money.ok("POST", "charges", body, key="cobranca-0001")["id"] == first["id"]
    path = f"charges/{first['id']}/receipts"
    part = {"amount": 5_000, "method": "pix"}
    money.ok("POST", path, part, key="recebimento-1")
    assert money.ok("POST", path, part, key="recebimento-1")["left"] == 10_000
    other = part | {"amount": 6_000}
    money.refused("idempotency_key_reused", 409, "POST", path, other, key="recebimento-1")
    assert money.clean()


def test_a_refund_goes_back_the_same_way_and_never_twice(money: Money) -> None:
    charge = money.pay(money.charge(), 15_000, method="card_terminal")
    entry = charge["entries"][1]["id"]
    path = f"entries/{entry}/refunds"
    money.refused("reason_required", 422, "POST", path, {"amount": 1})
    charge = money.ok("POST", path, {"amount": 4_000, "reason": "Sessão reduzida"})
    assert (charge["left"], charge["entries"][1]["refundable"]) == (4_000, 11_000)
    assert charge["entries"][2]["method"] == "card_terminal"
    assert charge["entries"][2]["effect"] == -4_000
    money.refused("above_balance", 409, "POST", path, {"amount": 11_001, "reason": "Demais"})
    money.ok("POST", path, {"amount": 11_000, "reason": "Resto"})
    money.refused("above_balance", 409, "POST", path, {"amount": 1, "reason": "De novo"})
    assert money.clean()


def test_an_adjustment_lowers_what_is_owed_and_can_be_undone_once(money: Money) -> None:
    charge = money.charge()
    charge = money.ok("POST", f"charges/{charge['id']}/adjustments",
                      {"amount": 3_000, "reason": "Combinado"})  # fmt: skip
    assert charge["left"] == 12_000
    # A tela só oferece desfazer o que o servidor aceita desfazer.
    assert [entry["undoable"] for entry in charge["entries"]] == [False, True]
    undo = f"entries/{charge['entries'][1]['id']}/undo"
    money.ok("POST", undo, {"reason": "Era outro paciente"})
    charge = money.ok("GET", f"charges/{charge['id']}")
    assert charge["left"] == 15_000
    assert [entry["undoable"] for entry in charge["entries"]] == [False, False, False]
    money.refused("already_undone", 409, "POST", undo, {"reason": "De novo"})
    paid = money.pay(charge, 100)
    receipt = paid["entries"][-1]["id"]
    # Recebimento volta por estorno, que devolve dinheiro e fica no recibo.
    money.refused("cannot_undo", 409, "POST", f"entries/{receipt}/undo", {"reason": "Errei"})
    assert money.clean()


def test_the_desk_charges_the_list_price_and_nothing_else(money: Money) -> None:
    visit = {"appointment_id": money.visit()}
    for change in ({"unit_amount": 14_999}, {"unit_amount": 15_001}, {"discount": 1}):
        body = {"due_on": day(1), "lines": [visit | change]}
        money.refused("price_change_forbidden", 403, "POST", "charges", body, who="reception")
    loose = {"due_on": day(1), "payer_name": "Escola", "lines": [
        {"description": "Palestra", "unit_amount": 50_000}]}  # fmt: skip
    money.refused("price_change_forbidden", 403, "POST", "charges", loose, who="reception")
    assert money.ok("POST", "charges", loose)["total"] == 50_000
    assert money.charge(visit["appointment_id"], who="reception",
                        lines=[visit | {"unit_amount": 15_000}])["total"] == 15_000  # fmt: skip


def test_the_desk_never_reaches_back_for_an_older_price(money: Money) -> None:
    money.price(18_000, days_ago=1)
    line = {"service_id": money.clinic.ids["service"]}
    body = {"issued_on": day(-10), "due_on": day(1), "payer_name": "Escola", "lines": [line]}
    assert money.ok("POST", "charges", body, who="reception")["total"] == 18_000
    assert money.ok("POST", "charges", body)["total"] == 15_000


def test_a_visit_that_costs_nothing_does_not_wait_to_be_charged(money: Money) -> None:
    money.price(0)
    money.visit()
    assert money.ok("GET", f"billable?since={day(-5)}&until={day(0)}") == []


def test_a_period_with_too_many_visits_says_so_instead_of_hiding_some(
    money: Money, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.finance_receivables.MAX_BILLABLE", 1)
    money.visit(hour=8)
    assert len(money.ok("GET", f"billable?since={day(-5)}&until={day(0)}")) == 1
    money.visit(hour=9)
    money.refused("too_many", 422, "GET", f"billable?since={day(-5)}&until={day(0)}")


def test_a_service_without_a_price_waits_for_one(money: Money) -> None:
    old = money.visit(days_ago=80)
    body = {"due_on": day(1), "lines": [{"appointment_id": old}]}
    money.refused("price_missing", 409, "POST", "charges", body)


def test_one_charge_never_mixes_two_patients(money: Money) -> None:
    other = money.visit(hour=11, patient_id=money.clinic.ids["second_patient"])
    lines = [{"appointment_id": money.visit()}, {"appointment_id": other}]
    money.refused("another_patient", 422, "POST", "charges", {"due_on": day(1), "lines": lines})


@pytest.mark.parametrize("status", ["requested", "cancelled"])
def test_what_did_not_happen_is_not_charged(money: Money, status: str) -> None:
    body = {"due_on": day(1), "lines": [{"appointment_id": money.visit(status=status)}]}
    money.refused("not_chargeable", 409, "POST", "charges", body)


def test_a_card_number_is_refused_wherever_text_goes_in(money: Money) -> None:
    charge = money.pay(money.charge(), 5_000)
    path, entry = f"charges/{charge['id']}", charge["entries"][1]["id"]
    receipt = {"amount": 1, "method": "pix", "reference": CARD}
    loose = {"description": f"x {CARD}", "unit_amount": 1}
    bill = {"payee_name": "Luz", "category": "utilities", "amount": 1, "due_on": day(1)}
    for route, body in (
        (f"{path}/receipts", receipt),
        (f"{path}/adjustments", {"amount": 1, "reason": CARD}),
        (f"entries/{entry}/refunds", {"amount": 1, "reason": CARD}),
        ("charges", {"due_on": day(1), "payer_name": "Ana", "lines": [loose]}),
        ("charges", {"due_on": day(1), "payer_name": CARD, "lines": [loose | {
            "description": "x"}]}),
        ("bills", bill | {"payee_name": CARD}),
        ("bills", bill | {"description": CARD}),
        ("statement", {"content": "data;valor;descrição\n01/01/2026;1,00;x\n", "account": CARD}),
    ):  # fmt: skip
        money.refused("card_data", 422, "POST", route, body)
    assert "4111" not in money.call("GET", path).text


def test_the_receipt_says_what_was_paid_and_how_much_came_back(money: Money) -> None:
    charge = money.pay(money.charge(payer_name="Mãe da Ana"), 15_000)
    entry = charge["entries"][1]["id"]
    money.ok("POST", f"entries/{entry}/refunds", {"amount": 500, "reason": "Acerto"})
    receipt = money.ok("GET", f"entries/{entry}/receipt", who="reception")
    assert (receipt["payer_name"], receipt["amount"], receipt["refunded"], receipt["method"]) == (
        "Mãe da Ana", 15_000, 500, "pix",
    )  # fmt: skip
    money.refused("not_found", 404, "GET", f"entries/{charge['entries'][0]['id']}/receipt")


# Crédito e pacote -----------------------------------------------------------------------------


def test_credit_pays_a_charge_and_never_goes_below_zero(money: Money) -> None:
    patient = f"patients/{money.clinic.ids['patient']}"
    held = money.ok("POST", f"{patient}/credit", {"amount": 10_000, "method": "pix"},
                    who="reception")  # fmt: skip
    assert (held["credit"], held["entries"][0]["effect"]) == (10_000, 10_000)
    charge = money.charge()
    path = f"charges/{charge['id']}/credit"
    money.refused("no_credit", 409, "POST", path, {"amount": 10_001})
    charge = money.ok("POST", path, {"amount": 9_000}, who="reception")
    assert (charge["left"], charge["credit"]) == (6_000, 1_000)
    back = {"amount": 1_001, "method": "cash"}
    money.refused("no_credit", 409, "POST", f"{patient}/credit/returns", back)
    held = money.ok("POST", f"{patient}/credit/returns", back | {"amount": 1_000})
    assert (held["credit"], held["open"]) == (0, 6_000)
    use = next(item for item in charge["entries"] if item["kind"] == "credit_use")
    money.ok("POST", f"entries/{use['id']}/undo", {"reason": "Cobrança errada"})
    held = money.ok("GET", patient)
    assert (held["credit"], held["open"]) == (9_000, 15_000)
    assert [item["effect"] for item in held["entries"]] == [10_000, -9_000, -1_000, 9_000]
    assert money.clean()


def _package(money: Money, who: str = "reception", **extra: Any) -> dict:
    ids = money.clinic.ids
    body = {"patient_id": ids["patient"], "service_id": ids["service"], "sessions": 2,
            "due_on": day(5)}  # fmt: skip
    return money.ok("POST", "packages", body | extra, who=who)


def test_credit_is_never_spent_before_it_arrived(money: Money) -> None:
    patient = f"patients/{money.clinic.ids['patient']}/credit"
    charge = money.charge(issued_on=day(-6))
    money.ok("POST", patient, {"amount": 5_000, "method": "pix", "occurred_on": day(-2)})
    path, early = f"charges/{charge['id']}/credit", {"amount": 1, "occurred_on": day(-3)}
    money.refused("no_credit", 409, "POST", path, early)
    money.refused("no_credit", 409, "POST", f"{patient}/returns", early | {"method": "pix"})
    money.ok("POST", path, {"amount": 4_000})
    # O que já foi gasto depois também conta para uma data anterior.
    money.refused("no_credit", 409, "POST", path, {"amount": 1_001, "occurred_on": day(-1)})
    money.ok("POST", path, {"amount": 1_000, "occurred_on": day(-1)})


def test_a_package_that_covered_the_day_of_the_visit_is_offered_after_it_expires(
    money: Money,
) -> None:
    package = _package(money, expires_on=day(0))
    money.db.get(FinancePackageModel, package["id"]).expires_on = today() - timedelta(days=1)
    money.db.commit()
    # Às 23h em São Paulo já é o dia seguinte em UTC. Vale o dia da unidade.
    money.visit(days_ago=1, hour=23)
    money.visit(days_ago=0, hour=0)
    found = money.ok("GET", f"billable?since={day(-5)}&until={day(0)}")
    assert [item["package_id"] for item in found] == [package["id"], None]


def test_a_package_counts_sessions_and_the_visit_is_not_charged_again(money: Money) -> None:
    package = _package(money)
    assert money.ok("GET", f"charges/{package['charge_id']}")["total"] == 30_000
    visits = [money.visit(hour=hour) for hour in (8, 9, 10)]
    listed = money.ok("GET", f"billable?since={day(-5)}&until={day(0)}")
    assert {item["package_id"] for item in listed} == {package["id"]}
    path = f"packages/{package['id']}"
    for visit in visits[:2]:
        package = money.ok("POST", f"{path}/uses", {"appointment_id": visit}, who="reception")
    assert package["used"] == 2
    money.refused("package_finished", 409, "POST", f"{path}/uses", {"appointment_id": visits[2]})
    money.refused("already_charged", 409, "POST", "charges",
                  {"due_on": day(1), "lines": [{"appointment_id": visits[0]}]})  # fmt: skip
    money.refused("package_used", 409, "POST", f"charges/{package['charge_id']}/cancel",
                  {"reason": "Desistiu"})  # fmt: skip
    for use in package["uses"]:
        package = money.ok("DELETE", f"{path}/uses/{use['id']}")
    assert (package["used"], package["uses"]) == (0, [])
    money.ok("POST", f"charges/{package['charge_id']}/cancel", {"reason": "Desistiu"})
    money.refused("cancelled", 409, "POST", f"{path}/uses", {"appointment_id": visits[0]})


def test_a_package_serves_only_its_patient_service_and_time(money: Money) -> None:
    package = _package(money, expires_on=day(0))
    path = f"packages/{package['id']}/uses"
    stranger = money.visit(patient_id=money.clinic.ids["second_patient"], hour=11)
    money.refused("package_differs", 409, "POST", path, {"appointment_id": stranger})
    late = money.visit(days_ago=-2, hour=11)
    money.refused("package_expired", 409, "POST", path, {"appointment_id": late})
    money.ok("POST", f"packages/{package['id']}/close")
    money.refused("cancelled", 409, "POST", path, {"appointment_id": money.visit()})


def test_the_same_key_never_sells_two_packages(money: Money) -> None:
    ids = money.clinic.ids
    body = {"patient_id": ids["patient"], "service_id": ids["service"], "sessions": 2,
            "due_on": day(5)}  # fmt: skip
    first = money.ok("POST", "packages", body, key="pacote-0001")
    assert money.ok("POST", "packages", body, key="pacote-0001")["id"] == first["id"]
    longer = body | {"expires_on": day(30)}
    money.refused("idempotency_key_reused", 409, "POST", "packages", longer, key="pacote-0001")


# Contas e repasse -----------------------------------------------------------------------------


def test_a_bill_is_paid_in_parts_and_a_wrong_payment_is_undone(money: Money) -> None:
    body = {"payee_name": "Energia", "category": "utilities", "amount": 9_000, "due_on": day(0)}
    bill = money.ok("POST", "bills", body)
    path = f"bills/{bill['id']}"
    bill = money.ok("POST", f"{path}/payments", {"amount": 4_000, "method": "transfer"})
    assert (bill["left"], bill["state"]) == (5_000, "partial")
    more = {"amount": 5_001, "method": "pix"}
    money.refused("above_balance", 409, "POST", f"{path}/payments", more)
    money.refused("has_settlements", 409, "POST", f"{path}/cancel", {"reason": "Dobrada"})
    money.ok("POST", f"entries/{bill['entries'][1]['id']}/undo", {"reason": "Outra conta"})
    assert money.ok("POST", f"{path}/cancel", {"reason": "Dobrada"})["state"] == "cancelled"
    assert money.clean()


def _rule(money: Money, percent: Any = "60", **extra: Any) -> None:
    body = {"practitioner_id": money.clinic.ids["doctor"], "percent": percent,
            "valid_from": day(-60)}  # fmt: skip
    money.ok("POST", "payout-rules", body | extra)


def _preview(money: Money) -> dict:
    doctor = money.clinic.ids["doctor"]
    return money.ok("GET", f"payouts/preview?practitioner_id={doctor}&through={day(0)}")


def _pay_out(money: Money, total: int, **extra: Any) -> dict:
    body = {"practitioner_id": money.clinic.ids["doctor"], "through": day(0), "due_on": day(5),
            "expected_total": total}  # fmt: skip
    return money.ok("POST", "payouts", body | extra)


def test_the_payout_covers_what_was_paid_once_and_takes_back_what_was_refunded(
    money: Money,
) -> None:
    paid, unpaid = money.charge(money.visit(hour=8)), money.charge(money.visit(hour=9))
    paid = money.pay(paid, 15_000)
    money.pay(unpaid, 14_999)
    assert (_preview(money)["total"], _preview(money)["without_rule"]) == (0, 1)
    _rule(money)
    assert _preview(money)["total"] == 9_000
    money.refused("payout_changed", 409, "POST", "payouts", {
        "practitioner_id": money.clinic.ids["doctor"], "through": day(0), "due_on": day(5),
        "expected_total": 9_001})  # fmt: skip
    bill = _pay_out(money, 9_000)
    assert (bill["kind"], bill["total"], len(bill["items"])) == ("payout", 9_000, 1)
    assert _preview(money)["items"] == []
    # A regra nova não muda o que já foi repassado.
    _rule(money, "50")
    assert _preview(money)["items"] == []
    refund = f"entries/{paid['entries'][1]['id']}/refunds"
    money.ok("POST", refund, {"amount": 5_000, "reason": "Desconto"})
    assert _preview(money)["total"] == -9_000
    money.ok("POST", f"charges/{paid['id']}/adjustments", {"amount": 5_000, "reason": "Desconto"})
    assert _preview(money)["total"] == -3_000
    money.pay(unpaid, 1)
    assert _preview(money)["total"] == 7_500 - 3_000
    second = _pay_out(money, 4_500)
    assert sorted(item["amount"] for item in second["items"]) == [-3_000, 7_500]
    # Cancelar o repasse devolve os atendimentos para o próximo.
    money.ok("POST", f"bills/{second['id']}/cancel", {"reason": "Data errada"})
    assert _preview(money)["total"] == 4_500
    assert money.clean()


def test_a_package_session_is_paid_out_by_what_each_one_cost(money: Money) -> None:
    _rule(money, "33.33")
    package = _package(money, who="admin", sessions=3, unit_amount=3_334, discount=2)
    money.pay({"id": package["charge_id"]}, 10_000)
    money.ok("POST", f"packages/{package['id']}/uses", {"appointment_id": money.visit()})
    preview = _preview(money)
    # 10.000 em três sessões dá 3.333, e 33,33% disso é 1.110,89.
    assert [(item["base_amount"], item["amount"]) for item in preview["items"]] == [(3_333, 1_111)]


def test_a_rule_for_the_service_wins_over_the_general_one(money: Money) -> None:
    money.pay(money.charge(), 15_000)
    _rule(money, "10", service_id=money.clinic.ids["service"])
    _rule(money, "60")
    assert _preview(money)["total"] == 1_500


def test_who_left_the_clinic_still_gets_the_last_payout(money: Money) -> None:
    money.pay(money.charge(), 15_000)
    _rule(money)
    doctor = money.db.get(UserModel, money.clinic.ids["doctor"])
    doctor.is_active = False
    money.db.commit()
    left = {"id": doctor.id, "name": doctor.name, "active": False}
    assert left in money.ok("GET", "practitioners")
    assert _pay_out(money, 9_000)["total"] == 9_000


# Extrato --------------------------------------------------------------------------------------


def test_the_statement_only_joins_what_a_person_confirms(money: Money) -> None:
    pix = money.pay(money.charge(), 5_000, occurred_on=day(-1))
    entry = pix["entries"][1]["id"]
    cash = money.pay(pix, 5_000, method="cash", occurred_on=day(-1))
    content = f"data;valor;descrição\n{day(0)};50,00;PIX ANA\n{day(0)};-9,90;TARIFA\n"
    brought = money.ok("POST", "statement", {"content": content})
    assert brought == {"added": 2, "repeated": 0}
    assert money.ok("POST", "statement", {"content": content})["repeated"] == 2
    fee, line = sorted(money.ok("GET", "statement?status=waiting"), key=lambda i: i["amount"])
    assert [item["entry_id"] for item in line["candidates"]] == [entry]
    match = f"statement/{line['id']}/match"
    money.refused("entry_unavailable", 409, "POST", match,
                  {"entry_id": cash["entries"][2]["id"]})  # fmt: skip
    money.refused("amount_differs", 409, "POST", f"statement/{fee['id']}/match",
                  {"entry_id": entry})  # fmt: skip
    assert money.ok("POST", match, {"entry_id": entry})["status"] == "matched"
    money.refused("already_decided", 409, "POST", match, {"entry_id": entry})
    ignored = money.ok("POST", f"statement/{fee['id']}/ignore", {"reason": "Tarifa do banco"})
    assert ignored["status"] == "ignored"
    assert money.ok("GET", "statement?status=waiting") == []
    assert money.ok("POST", f"statement/{line['id']}/reopen")["status"] == "waiting"


def test_each_bank_account_keeps_its_own_lines(money: Money) -> None:
    content = f"data;valor;descrição\n{day(0)};-9,90;TARIFA\n"
    for account in ("Banco A", "Banco B"):
        body = {"content": content, "account": account}
        assert money.ok("POST", "statement", body) == {"added": 1, "repeated": 0}
        assert money.ok("POST", "statement", body) == {"added": 0, "repeated": 1}
    assert {line["account"] for line in money.ok("GET", "statement")} == {"Banco A", "Banco B"}


# Fechamento, indicadores e exportação ---------------------------------------------------------


def test_a_closed_period_takes_no_more_entries_and_reopens_with_a_reason(money: Money) -> None:
    charge = money.charge(issued_on=day(-3))
    money.pay(charge, 1_000, occurred_on=day(-2))
    money.refused("day_not_over", 422, "POST", "closings", {"through": day(0)})
    closing = money.ok("POST", "closings", {"through": day(-1)})
    assert closing["entries"] == 2
    money.refused("period_closed", 409, "POST", "closings", {"through": day(-1)})
    late = {"amount": 1, "method": "pix", "occurred_on": day(-1)}
    money.refused("period_closed", 409, "POST", f"charges/{charge['id']}/receipts", late)
    money.pay(charge, 1)
    assert money.clean()
    money.refused("card_data", 422, "POST", "closings/reopen", {"reason": CARD})
    money.ok("POST", "closings/reopen", {"reason": "Faltou um recibo"})
    money.ok("POST", f"charges/{charge['id']}/receipts", late)
    money.refused("nothing_closed", 409, "POST", "closings/reopen", {"reason": "De novo"})
    assert [item["reopen_reason"] for item in money.ok("GET", "closings")] == ["Faltou um recibo"]


def test_changing_the_book_behind_the_system_is_noticed(money: Money) -> None:
    charge = money.pay(money.charge(issued_on=day(-3)), 1_000, occurred_on=day(-2))
    money.ok("POST", "closings", {"through": day(-1)})
    entry = money.db.get(FinanceEntryModel, charge["entries"][1]["id"])
    entry.reference = "outra"
    money.db.commit()
    assert [item["kind"] for item in money.ok("GET", "problems")] == ["closing_differs"]
    posting = money.db.scalars(select(FinancePostingModel).where(
        FinancePostingModel.entry_id == entry.id)).first()  # fmt: skip
    posting.amount += 1
    money.db.get(FinanceChargeModel, charge["id"]).settled = 500
    money.db.commit()
    kinds = {item["kind"] for item in money.ok("GET", "problems")}
    assert kinds == {"closing_differs", "unbalanced_entry", "charge_differs"}
    money.ok("POST", "closings/reopen", {"reason": "Conferir"})
    money.refused("ledger_differs", 409, "POST", "closings", {"through": day(-1)})


def test_only_money_received_offers_a_refund(money: Money) -> None:
    charge = money.pay(money.charge(), 5_000)
    assert [(item["kind"], item["refundable"]) for item in charge["entries"]] == [
        ("charge", 0), ("receipt", 5_000),
    ]  # fmt: skip


def test_the_report_adds_up_from_the_book(money: Money) -> None:
    charge = money.pay(money.charge(), 15_000)
    refund = f"entries/{charge['entries'][1]['id']}/refunds"
    money.ok("POST", refund, {"amount": 2_000, "reason": "Acerto"})
    wrong = money.charge(money.visit(hour=10))
    money.ok("POST", f"charges/{wrong['id']}/cancel", {"reason": "Errada"})
    money.ok("POST", f"patients/{money.clinic.ids['patient']}/credit",
             {"amount": 700, "method": "cash"})  # fmt: skip
    bill = money.ok("POST", "bills", {"payee_name": "Luz", "category": "utilities", "amount": 300,
                                      "due_on": day(0)})  # fmt: skip
    money.ok("POST", f"bills/{bill['id']}/payments", {"amount": 200, "method": "pix"})
    report = money.ok("GET", f"report?since={day(-10)}&until={day(0)}")
    expected = {"charged": 15_000, "adjusted": 0, "received": 15_700, "refunded": 2_000,
                "spent": 200, "paid_out": 0, "credit_held": 700, "open": 2_000, "overdue": 0,
                "owed": 100}
    assert {key: report[key] for key in expected} == expected
    assert {item["key"]: item["amount"] for item in report["by_method"]} == {
        "pix": 13_000, "cash": 700,
    }  # fmt: skip
    assert [(item["label"], item["amount"]) for item in report["by_service"]] == [
        ("Consulta", 15_000)
    ]
    assert sum(item["amount"] for item in report["by_month"]) == 13_700
    empty = money.ok("GET", f"report?since={day(-30)}&until={day(-20)}")
    assert (empty["charged"], empty["received"]) == (0, 0)
    money.refused("invalid_period", 422, "GET", f"report?since={day(0)}&until={day(-1)}")


def test_the_export_is_safe_to_open_and_says_nothing_about_health(money: Money) -> None:
    charge = money.charge(payer_name="=HYPERLINK(1)")
    money.pay(charge, 1_234)
    answer = money.call("POST", f"exports?since={day(-1)}&until={day(0)}")
    assert answer.status_code == 200
    rows = list(csv.DictReader(io.StringIO(answer.content.decode("utf-8-sig"))))
    assert [row["amount"] for row in rows] == ["150.00", "12.34"]
    assert list(rows[0])[:4] == ["entry", "date", "kind", "reverses"]
    accounts = [(row["debit_account"], row["credit_account"]) for row in rows]
    assert accounts == [("receivable", "revenue"), ("money", "receivable")]
    assert rows[0]["party"] == "'=HYPERLINK(1)"
    assert "Consulta" not in answer.text
    assert money.db.scalar(
        select(func.count()).where(AuditEventModel.action == "finance.exported")
    ) == 1  # fmt: skip


# Quem pode ------------------------------------------------------------------------------------


def test_reception_receives_but_does_not_manage(money: Money) -> None:
    charge = money.pay(money.charge(), 1_000)
    entry = charge["entries"][1]["id"]
    period = f"since={day(-1)}&until={day(0)}"
    for method, path, body in (
        ("POST", f"entries/{entry}/refunds", {"amount": 1, "reason": "Teste"}),
        ("POST", f"entries/{entry}/undo", {"reason": "Teste"}),
        ("POST", f"charges/{charge['id']}/adjustments", {"amount": 1, "reason": "Teste"}),
        ("POST", f"charges/{charge['id']}/cancel", {"reason": "Teste"}),
        ("GET", "bills", None),
        ("GET", "payout-rules", None),
        ("GET", "statement", None),
        ("GET", "closings", None),
        ("GET", f"report?{period}", None),
        ("POST", f"exports?{period}", None),
        ("PUT", "settings", {"currency": "EUR"}),
    ):
        assert money.call(method, path, body, who="reception").status_code == 403, path
    for path in ("charges", "settings", f"billable?{period}"):
        assert money.call("GET", path, who="doctor").status_code == 403


def test_another_organization_finds_nothing(money: Money) -> None:
    charge = money.pay(money.charge(), 1_000)
    package = _package(money)
    for method, path, body in (
        ("GET", f"charges/{charge['id']}", None),
        ("POST", f"charges/{charge['id']}/receipts", {"amount": 1, "method": "pix"}),
        ("GET", f"entries/{charge['entries'][1]['id']}/receipt", None),
        ("GET", f"patients/{money.clinic.ids['patient']}", None),
        ("POST", f"patients/{money.clinic.ids['patient']}/credit",
         {"amount": 1, "method": "pix"}),
        ("POST", f"packages/{package['id']}/uses", {"appointment_id": money.visit(hour=8)}),
        ("POST", "charges", {"due_on": day(1), "lines": [{"appointment_id": money.visit(hour=7)}]}),
    ):  # fmt: skip
        assert money.call(method, path, body, who="outsider").status_code == 404, path
    assert money.ok("GET", "charges", who="outsider") == []
    foreign = {"due_on": day(1), "patient_id": money.clinic.ids["foreign_patient"],
               "lines": [{"service_id": money.clinic.ids["service"]}]}  # fmt: skip
    money.refused("patient_not_found", 404, "POST", "charges", foreign)


def test_an_entry_of_another_organization_does_not_exist(
    money: Money, create_test_user, auth_headers
) -> None:
    # Tem as mesmas permissões de quem administra a clínica, só que em outra.
    create_test_user(email="chefe@outra.local", institution_id="outra")
    money.clinic.headers["other_admin"] = auth_headers("chefe@outra.local", "Admin@12345")
    charge = money.pay(money.charge(), 1_000)
    money.ok("POST", f"charges/{charge['id']}/adjustments", {"amount": 500, "reason": "Combinado"})
    patient = money.clinic.ids["patient"]
    money.ok("POST", f"patients/{patient}/credit", {"amount": 700, "method": "pix"})
    entries = {entry.kind: entry.id for entry in money.db.scalars(select(FinanceEntryModel))}
    before = money.db.scalar(select(func.count(FinanceEntryModel.id)))
    reason = {"reason": "Não é minha"}
    for method, path, body in (
        ("POST", f"entries/{entries['receipt']}/refunds", {"amount": 1} | reason),
        ("POST", f"entries/{entries['adjustment']}/undo", reason),
        # Não é "este não se desfaz": quem está fora nem fica sabendo que existe.
        ("POST", f"entries/{entries['receipt']}/undo", reason),
        ("POST", f"entries/{entries['charge']}/refunds", {"amount": 1} | reason),
        ("GET", f"entries/{entries['credit_deposit']}/receipt", None),
    ):
        assert money.call(method, path, body, who="other_admin").status_code == 404, path
    assert money.db.scalar(select(func.count(FinanceEntryModel.id))) == before


def test_without_the_module_there_is_no_finance(money: Money) -> None:
    money.db.get(InstitutionModel, "demo").module_overrides = {"finance": False}
    money.db.commit()
    assert money.call("GET", "charges").json()["detail"]["code"] == "module_disabled"


def test_the_currency_is_chosen_before_the_first_entry(money: Money) -> None:
    content = f"data;valor;descrição\n{day(0)};-9,90;TARIFA\n"
    money.ok("POST", "statement", {"content": content})
    assert money.ok("PUT", "settings", {"currency": "EUR"})["currency"] == "EUR"
    # 150,00 reais não viram 150,00 euros: preço e extrato da moeda anterior saem.
    assert money.ok("GET", "prices") == money.ok("GET", "statement") == []
    money.price()
    assert money.ok("PUT", "settings", {"currency": "EUR"})["currency"] == "EUR"
    assert len(money.ok("GET", "prices")) == 1
    money.charge()
    money.refused("currency_locked", 409, "PUT", "settings", {"currency": "BRL"})
    settings = money.ok("GET", "settings", who="reception")
    assert (settings["currency"], settings["currency_locked"]) == ("EUR", True)


def test_the_audit_trail_carries_no_amount_name_or_reference(money: Money) -> None:
    money.pay(money.charge(payer_name="Mãe da Ana"), 4_321, reference="E123")
    events = money.db.scalars(
        select(AuditEventModel).where(AuditEventModel.action.like("finance.%"))
    ).all()
    assert {event.action for event in events} >= {"finance.charge.posted", "finance.receipt.posted"}
    text_of = " ".join(f"{event.details} {event.resource_id}" for event in events)
    assert not any(word in text_of for word in ("4321", "Mãe", "E123"))


# Concorrência e banco -------------------------------------------------------------------------


def _together(*calls: Callable[[], Any]) -> list[int]:
    barrier, codes = threading.Barrier(len(calls)), []

    def run(call: Callable[[], Any]) -> None:
        barrier.wait()
        codes.append(call().status_code)

    threads = [threading.Thread(target=run, args=(call,)) for call in calls]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return sorted(codes)


def test_two_people_never_settle_the_same_balance(
    concurrent_database: None, money: Money
) -> None:
    charge = money.charge()
    path, body = f"charges/{charge['id']}/receipts", {"amount": 15_000, "method": "pix"}
    codes = _together(*[lambda: money.call("POST", path, body, who="reception")] * 4)
    assert codes == [201, 409, 409, 409]
    assert money.clean()


def test_the_same_visit_and_credit_are_never_used_twice_at_once(
    concurrent_database: None, money: Money
) -> None:
    body = {"due_on": day(1), "lines": [{"appointment_id": money.visit()}]}
    assert _together(*[lambda: money.call("POST", "charges", body)] * 3) == [201, 409, 409]
    ids = money.clinic.ids
    money.ok("POST", f"patients/{ids['patient']}/credit", {"amount": 100, "method": "pix"})
    charges = money.ok("GET", "charges")
    path = f"charges/{charges[0]['id']}/credit"
    assert _together(*[lambda: money.call("POST", path, {"amount": 100})] * 3) == [201, 409, 409]
    numbers = money.db.scalars(select(FinanceChargeModel.number)).all()
    assert len(set(numbers)) == len(numbers)
    assert money.clean()


@pytest.mark.skipif(not POSTGRES, reason="Só o PostgreSQL tem usuário sem permissão de alterar.")
def test_the_application_user_cannot_rewrite_the_book(money: Money) -> None:
    from conftest import runtime_engine

    money.pay(money.charge(), 1_000)
    for statement in (
        "UPDATE finance_entries SET amount = 1",
        "DELETE FROM finance_postings",
    ):
        with runtime_engine.connect() as connection, pytest.raises(DBAPIError, match="denied"):
            connection.execute(text(statement))


def test_an_organization_that_leaves_takes_its_finance_with_it(money: Money) -> None:
    charge = money.pay(money.charge(), 1_000)
    refund = f"entries/{charge['entries'][1]['id']}/refunds"
    money.ok("POST", refund, {"amount": 1, "reason": "Um centavo"})
    _package(money)
    _, manifest = export_bytes(money.db, "demo")
    assert "finance_entries" in str(manifest)
    demo = money.db.get(InstitutionModel, "demo")
    demo.status, demo.purge_after = "deletion_requested", datetime.now(SP)
    money.db.flush()
    removed = purge(money.db, "demo", now=datetime.now(SP) + timedelta(days=1))
    assert (removed["finance_entries"], removed["finance_postings"]) == (4, 8)
    assert money.db.scalar(select(func.count()).select_from(FinanceEntryModel)) == 0
