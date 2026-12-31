"""Dinheiro da clínica: conta exata, partidas que fecham e limites, sem banco."""

from datetime import date
from decimal import Decimal

import pytest

from app.domain.finance import (
    Account,
    EntryKind,
    FinanceError,
    check_card_data,
    check_open,
    check_part,
    hide_card_data,
    line_total,
    postings_for,
    price_on,
    reverse,
    share_of,
    split,
    state_of,
)


def _refused(call, code: str) -> None:
    with pytest.raises(FinanceError) as refused:
        call()
    assert refused.value.code == code


@pytest.mark.parametrize("kind", list(EntryKind))
def test_every_kind_of_entry_balances_and_its_reverse_undoes_it(kind: EntryKind) -> None:
    postings = postings_for(kind, 12_345)
    assert len(postings) == 2 and sum(postings.values()) == 0
    assert {abs(value) for value in postings.values()} == {12_345}
    undone = reverse(postings)
    assert all(postings[account] + undone[account] == 0 for account in postings)


def test_money_moves_only_when_money_moves() -> None:
    moves = {kind for kind in EntryKind if Account.MONEY in postings_for(kind, 1)}
    assert moves == {
        EntryKind.RECEIPT,
        EntryKind.REFUND,
        EntryKind.CREDIT_DEPOSIT,
        EntryKind.CREDIT_RETURN,
        EntryKind.PAYMENT,
    }
    assert postings_for(EntryKind.RECEIPT, 5)[Account.MONEY] == 5
    assert postings_for(EntryKind.REFUND, 5)[Account.MONEY] == -5


@pytest.mark.parametrize("amount", [0, -1, 10_000_000_000])
def test_an_entry_needs_a_positive_and_plausible_amount(amount: int) -> None:
    _refused(lambda: postings_for(EntryKind.CHARGE, amount), "invalid_amount")


def test_the_largest_amount_is_still_an_amount() -> None:
    assert postings_for(EntryKind.CHARGE, 9_999_999_999)


def test_a_part_never_passes_what_is_left() -> None:
    check_part(100, left=100)
    check_part(1, left=100)
    _refused(lambda: check_part(101, left=100), "above_balance")
    _refused(lambda: check_part(1, left=0), "above_balance")
    _refused(lambda: check_part(0, left=100), "invalid_amount")


def test_a_line_total_is_exact_and_the_discount_never_passes_it() -> None:
    assert line_total(3, 3_333, 0) == 9_999
    assert line_total(1, 100, 100) == 0
    assert line_total(1_000, 5, 1) == 4_999
    _refused(lambda: line_total(1, 100, 101), "discount_above_total")
    _refused(lambda: line_total(1, 100, -1), "discount_above_total")
    _refused(lambda: line_total(0, 100, 0), "invalid_quantity")


@pytest.mark.parametrize(
    ("amount", "percent", "expected"),
    [
        (10_000, "50", 5_000),
        (10_001, "50", 5_001),  # meio centavo sobe
        (9_999, "33.33", 3_333),
        (1, "0.01", 0),
        (10_000, "0", 0),
        (10_000, "100", 10_000),
        # Em ponto flutuante, 1,15 × 100 dá 114,99999999999999.
        (115, "100", 115),
        (10_050, "1.5", 151),
    ],
)
def test_a_share_rounds_half_a_cent_up(amount: int, percent: str, expected: int) -> None:
    assert share_of(amount, Decimal(percent)) == expected


@pytest.mark.parametrize("percent", ["-0.01", "100.01", "NaN"])
def test_a_share_stays_between_nothing_and_everything(percent: str) -> None:
    _refused(lambda: share_of(100, Decimal(percent)), "invalid_percent")


def test_the_price_is_the_one_in_force_on_the_day() -> None:
    prices = [(date(2026, 3, 1), 200), (date(2026, 1, 1), 100)]
    assert price_on(prices, date(2025, 12, 31)) is None
    assert price_on(prices, date(2026, 1, 1)) == 100
    assert price_on(prices, date(2026, 2, 28)) == 100
    assert price_on(prices, date(2026, 3, 1)) == 200


def test_a_closed_month_takes_no_entry() -> None:
    closed = date(2026, 1, 31)
    check_open(date(2026, 2, 1), closed, today=date(2026, 2, 5))
    check_open(date(2026, 1, 1), None, today=date(2026, 2, 5))
    check_open(date(2026, 2, 5), closed, today=date(2026, 2, 5))
    for day in (closed, date(2025, 6, 1)):
        _refused(lambda day=day: check_open(day, closed, today=date(2026, 2, 5)), "period_closed")
    _refused(
        lambda: check_open(date(2026, 2, 6), closed, today=date(2026, 2, 5)), "future_date"
    )


@pytest.mark.parametrize(
    "text", ["4111 1111 1111 1111", "cartão 5555-5555-5555-4444", "pago 378282246310005 ok",
             "4111\u00a01111  1111/1111",
             # Números de teste publicados: 13 e 19 dígitos, começos 2 e 6, e os outros formatos.
             "4222222222222", "6304000000000000000", "2223003122003222", "3782 822463 10005",
             "3056 930902 5904"]
)
def test_a_card_number_is_never_kept(text: str) -> None:
    _refused(lambda: check_card_data(text), "card_data")


@pytest.mark.parametrize(
    "text",
    [
        None, "", "NSU 004512", "E1234567820261231abcdef", "4111 1111 1111 1112",
        # A conta fecha, mas o tamanho ou o começo não são de cartão.
        "400000000002", "40000000000000000002", "1000000000000008",
        # CNPJ inventado que também passa na conta do cartão.
        "30000000979140",
        "30000000984900",
        "30000000985469",
        "30000000993992",
        "30000000994107",
        "30000000995260",
        "30000000999338",
    ],  # fmt: skip
)
def test_a_common_reference_is_accepted(text: str | None) -> None:
    check_card_data(text)


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("pago 4111 1111 1111 1111 ok", "pago •••• ok"),
        # O cartão vem depois de outros números, ou há mais de um.
        ("NSU 12 98 4111 1111 1111 1111", "NSU 12 98 ••••"),
        ("12 3782 822463 10005 77 de 4222222222222", "12 •••• 77 de ••••"),
        ("4111 1111 1111 1111 22", "•••• 22"),
        ("NSU 12 3056 930902 5904", "NSU 12 ••••"),
        ("4111111111111111 22", "•••• 22"),
        ("4222222222222 e 4111 1111 1111 1111", "•••• e ••••"),
        ("NSU 004512", "NSU 004512"),
    ],
)
def test_only_the_card_number_is_hidden(text: str, shown: str) -> None:
    assert hide_card_data(text) == shown


@pytest.mark.parametrize(
    ("amount", "weights", "parts"),
    [
        (100, [1, 1, 1], [33, 33, 34]),
        (10_000, [15_000, 5_000], [7_500, 2_500]),
        (0, [3, 4], [0, 0]),
        (7, [0, 1], [0, 7]),
    ],
)
def test_a_split_neither_loses_nor_creates_a_cent(amount, weights, parts) -> None:
    assert split(amount, weights) == parts and sum(parts) == amount


def test_a_balance_has_one_name_at_a_time() -> None:
    due, before, after = date(2026, 1, 10), date(2026, 1, 10), date(2026, 1, 11)

    def name(settled: int, today: date, cancelled: bool = False) -> str:
        return state_of(100, settled, due, cancelled=cancelled, today=today)

    assert name(0, date(2026, 1, 9)) == "open"
    assert [name(0, before), name(1, before), name(100, after)] == ["open", "partial", "paid"]
    # Vence no dia seguinte ao vencimento, tenha ou não baixa parcial.
    assert [name(0, after), name(99, after)] == ["overdue", "overdue"]
    assert name(0, after, cancelled=True) == "cancelled"
