"""Assinatura do Prescripta: aviso do fornecedor, estado e acesso, sem banco nem rede."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import date

import pytest

from app.domain.billing import (
    BillingError,
    Notice,
    Status,
    access_until,
    next_period,
    prorated,
    read_asaas,
    read_stripe,
    signed_by_asaas,
    signed_by_stripe,
    stripe_signature,
)

NOW = 1_800_000_000
# Montado em partes para não parecer uma credencial de verdade.
SHARED = "-".join(["valor", "ficticio", "de", "teste"] * 2)
BODY = json.dumps(
    {
        "id": "evt_1",
        "type": "customer.subscription.updated",
        "data": {"object": {"id": "sub_1", "object": "subscription"}},
    }
).encode()


def _header(body: bytes = BODY, moment: int = NOW, secret: str = SHARED) -> str:
    return stripe_signature(secret, moment, body)


def test_the_signature_is_the_hmac_of_the_moment_and_the_raw_body() -> None:
    expected = hmac.new(SHARED.encode(), f"{NOW}.".encode() + BODY, hashlib.sha256).hexdigest()
    assert _header() == f"t={NOW},v1={expected}"
    assert signed_by_stripe(_header(), BODY, SHARED, NOW)


def test_any_change_in_the_body_breaks_the_signature() -> None:
    # Mesmo significado, outro texto: a conta é sobre os bytes que chegaram.
    assert not signed_by_stripe(_header(), json.dumps(json.loads(BODY), indent=1).encode(),
                                SHARED, NOW)  # fmt: skip


@pytest.mark.parametrize(("apart", "accepted"), [(300, True), (-300, True), (301, False)])
def test_an_old_notice_is_not_accepted_again(apart: int, accepted: bool) -> None:
    assert signed_by_stripe(_header(), BODY, SHARED, NOW + apart) is accepted


def test_during_a_key_change_one_good_signature_is_enough() -> None:
    good = _header().split("v1=")[1]
    assert signed_by_stripe(f"t={NOW},v1={'0' * 64},v1={good}", BODY, SHARED, NOW)
    # `v0` é a assinatura de teste do fornecedor e nunca vale.
    assert not signed_by_stripe(f"t={NOW},v0={good}", BODY, SHARED, NOW)


@pytest.mark.parametrize(
    "header", ["", "t=", "v1=abc", "t=abc,v1=def", f"t={NOW}", "t=1,t=2,v1=é", "t=٣,v1=a"]
)
def test_a_broken_header_is_refused_without_an_error(header: str) -> None:
    assert not signed_by_stripe(header, BODY, SHARED, NOW)


def test_two_moments_in_one_header_are_refused() -> None:
    assert not signed_by_stripe(f"{_header()},t={NOW}", BODY, SHARED, NOW)


def test_without_a_secret_nothing_is_accepted() -> None:
    assert not signed_by_stripe(_header(secret=""), BODY, "", NOW)
    assert not signed_by_asaas("", "")


def test_the_asaas_token_is_compared_whole() -> None:
    assert signed_by_asaas(SHARED, SHARED)
    assert not signed_by_asaas(SHARED[:-1], SHARED)
    assert not signed_by_asaas("é", SHARED)


def test_a_notice_only_says_which_subscription_to_look_up() -> None:
    assert read_stripe(BODY) == Notice("evt_1", "customer.subscription.updated", "sub_1")
    paid = {"id": "evt_2", "event": "PAYMENT_RECEIVED", "payment": {"subscription": "sub_2"}}
    assert read_asaas(json.dumps(paid).encode()) == Notice("evt_2", "PAYMENT_RECEIVED", "sub_2")
    changed = {"id": "evt_3", "event": "SUBSCRIPTION_UPDATED",
               "subscription": {"id": "sub_3", "status": "ACTIVE"}}  # fmt: skip
    assert read_asaas(json.dumps(changed).encode()).subscription_ref == "sub_3"


def test_a_notice_about_something_else_points_to_nothing() -> None:
    other = {"id": "evt_4", "type": "invoice.paid", "data": {"object": {"object": "invoice"}}}
    assert read_stripe(json.dumps(other).encode()).subscription_ref is None
    loose = {"id": "evt_5", "event": "PAYMENT_CREATED", "payment": {"id": "pay_1"}}
    assert read_asaas(json.dumps(loose).encode()).subscription_ref is None


def test_the_longest_name_that_fits_is_read_whole() -> None:
    event = {"id": "e" * 255, "type": "x", "data": {"object": {}}}
    assert read_stripe(json.dumps(event).encode()).event_id == "e" * 255


@pytest.mark.parametrize(
    "body",
    [b"", b"[]", b"{", b'{"id": 1, "type": "x"}', b'{"id": "e"}', b"\xff",
     b'{"id": "", "type": "x", "data": {"object": {}}}', b'{"id": "e", "type": "x", "data": []}',
     b'{"id": "%s", "type": "x", "data": {"object": {}}}' % (b"e" * 256)],
)  # fmt: skip
def test_an_unreadable_notice_is_refused(body: bytes) -> None:
    with pytest.raises(BillingError):
        read_stripe(body)


# Acesso ---------------------------------------------------------------------------------------

END = date(2026, 3, 10)
LATE = date(2026, 3, 1)


@pytest.mark.parametrize(
    ("status", "cancelling", "until"),
    [
        # Renovação que nunca foi avisada não deixa o acesso aberto para sempre.
        (Status.ACTIVE, False, date(2026, 3, 20)),
        (Status.TRIALING, False, date(2026, 3, 20)),
        (Status.ACTIVE, True, END),
        (Status.PAST_DUE, False, date(2026, 3, 11)),
        (Status.UNPAID, False, date(2026, 3, 11)),
        (Status.CANCELED, False, END),
        (Status.PAUSED, False, END),
    ],
)
def test_until_when_the_organization_writes(status: Status, cancelling: bool, until) -> None:
    late = LATE if status in {Status.PAST_DUE, Status.UNPAID} else None
    assert access_until(status, period_end=END, late_since=late, cancelling=cancelling) == until


@pytest.mark.parametrize("status", [Status.CANCELED, Status.PAUSED])
def test_ending_for_lack_of_payment_does_not_give_the_unpaid_period(status: Status) -> None:
    ends = {"period_end": date(2027, 3, 1), "late_since": LATE, "cancelling": False}
    assert access_until(status, **ends) == date(2026, 3, 11)


@pytest.mark.parametrize(
    ("start", "interval", "anchor", "end"),
    [
        (date(2026, 1, 31), "month", 31, date(2026, 2, 28)),
        (date(2026, 2, 28), "month", 31, date(2026, 3, 31)),
        (date(2026, 11, 15), "month", 15, date(2026, 12, 15)),
        (date(2026, 12, 15), "month", 15, date(2027, 1, 15)),
        (date(2026, 12, 31), "year", 31, date(2027, 12, 31)),
        (date(2024, 2, 29), "year", 29, date(2025, 2, 28)),
        (date(2027, 2, 28), "year", 29, date(2028, 2, 29)),
    ],
)
def test_the_due_day_comes_back_after_a_short_month(start, interval, anchor, end) -> None:
    assert next_period(start, interval, anchor) == end


@pytest.mark.parametrize(
    ("old", "new", "left", "whole", "due"),
    [
        (10_000, 25_000, 15, 30, 7_500),
        (10_000, 25_000, 30, 30, 15_000),
        (10_000, 25_000, 0, 30, 0),
        (9_990, 24_990, 10, 31, 4_839),
        (100, 101, 1, 2, 1),
    ],
)
def test_going_up_charges_only_the_days_left(old, new, left, whole, due) -> None:
    assert prorated(old, new, days_left=left, days=whole) == due
