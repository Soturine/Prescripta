"""Extrato em CSV: o valor lido é o valor escrito, e a dúvida é recusada."""

from datetime import date

import pytest

from app.domain.bank_statement import MAX_LINES, parse_amount, parse_statement
from app.domain.finance import FinanceError


@pytest.mark.parametrize(
    ("text", "exponent", "expected"),
    [
        ("150,00", 2, 15_000),
        ("150.00", 2, 15_000),
        ("150", 2, 15_000),
        ("150,5", 2, 15_050),
        ("1.234,56", 2, 123_456),
        ("1,234.56", 2, 123_456),
        ("1.234.567,89", 2, 123_456_789),
        ("-1.234,56", 2, -123_456),
        ("(12,34)", 2, -1_234),
        ("R$ 0,07", 2, 7),
        ("\u22125,00 €", 2, -500),
        ("0,29", 2, 29),
        # Moeda sem centavos: aqui o separador só pode ser de milhar.
        ("1.234", 0, 1_234),
        ("12.500", 0, 12_500),
    ],
)
def test_an_amount_is_read_as_written(text: str, exponent: int, expected: int) -> None:
    assert parse_amount(text, exponent) == expected


@pytest.mark.parametrize(
    ("text", "exponent"),
    [
        ("1.234", 2),  # mil duzentos e trinta e quatro, ou um vírgula duzentos e trinta e quatro?
        ("1,234", 2),
        ("1.234.56", 2),
        ("12.34,5678", 2),
        ("1,50", 0),
        ("abc", 2),
        ("", 2),
        ("1e5", 2),
        ("(12,34", 2),
        ("٣", 0),
    ],
)
def test_a_doubtful_amount_is_refused(text: str, exponent: int) -> None:
    assert parse_amount(text, exponent) is None


def test_a_file_from_the_bank_is_read_in_order() -> None:
    content = (
        "\ufeffData;Histórico;Valor\r\n02/01/2026;PIX  ANA;150,00\r\n\r\n"
        "03/01/2026;Tarifa;-9,90\r\n"
    )
    lines = parse_statement(content, 2)
    assert [(line.occurred_on, line.amount, line.description) for line in lines] == [
        (date(2026, 1, 2), 15_000, "PIX ANA"),
        (date(2026, 1, 3), -990, "Tarifa"),
    ]


def test_two_equal_payments_are_two_and_the_same_file_is_the_same() -> None:
    content = "date,amount,description\n2026-01-02,10.00,Pix\n2026-01-02,10.00,Pix\n"
    first, second = parse_statement(content, 2)
    assert first.sha256 != second.sha256
    assert [line.sha256 for line in parse_statement(content, 2)] == [first.sha256, second.sha256]


@pytest.mark.parametrize(
    ("content", "code"),
    [
        ("", "statement_format"),
        ("dia;quanto\n1;2\n", "statement_format"),
        ("data;valor;descrição\n", "statement_format"),
        ('data;valor;descrição\n"02/01/2026;1,00;x\n', "statement_format"),
        ("data;valor;descrição\n02/01/2026;1,00\n", "statement_columns"),
        ("data;valor;descrição\n02/01/2026;1,00;x;y\n", "statement_columns"),
        ("data;valor;descrição\n31/12/1999;1,00;x\n", "statement_date"),
        ("data;valor;descrição\n01/01/2101;1,00;x\n", "statement_date"),
        ("data;valor;descrição\n02/01/2026;100000000,00;x\n", "statement_amount"),
        ("data;valor;descrição;tipo\n02/01/2026;-0,01;x;C\n", "statement_side"),
        ("data;valor;descrição\n31/02/2026;1,00;x\n", "statement_date"),
        ("data;valor;descrição\n31/12/9999;1,00;x\n", "statement_date"),
        ("data;valor;descrição\n01/01/0001;1,00;x\n", "statement_date"),
        ("data;valor;descrição\n02/01/2026;1.234;x\n", "statement_amount"),
        # O tipo diz crédito e o valor diz débito; ou só parte das linhas diz o tipo.
        ("data;valor;descrição;tipo\n02/01/2026;-1,00;x;C\n", "statement_side"),
        (
            "data;valor;descrição;tipo\n02/01/2026;1,00;x;PIX\n02/01/2026;1,00;x;D\n",
            "statement_side",
        ),
        ("data;valor;descrição\n02/01/2026;0,00;x\n", "statement_amount"),
    ],
)
def test_a_file_with_a_problem_changes_nothing(content: str, code: str) -> None:
    with pytest.raises(FinanceError) as refused:
        parse_statement(content, 2)
    assert refused.value.code == code
    assert refused.value.line == (None if code == "statement_format" else 2)


def test_a_column_that_says_debit_gives_the_sign() -> None:
    content = (
        "data;valor;descrição;tipo\n02/01/2026;50,00;ENERGIA;D\n02/01/2026;-9,90;TARIFA;Débito\n"
        "03/01/2026;20,00;PIX ANA;c\n"
    )
    assert [line.amount for line in parse_statement(content, 2)] == [-5_000, -990, 2_000]


def test_a_column_about_the_channel_says_nothing_about_the_sign() -> None:
    content = "data;valor;descrição;tipo\n02/01/2026;50,00;ANA;PIX\n02/01/2026;-3,00;LUZ;TED\n"
    assert [line.amount for line in parse_statement(content, 2)] == [5_000, -300]


def test_a_card_number_written_by_the_bank_is_hidden_and_the_file_still_comes_in() -> None:
    content = "data;valor;descrição\n02/01/2026;50,00;COMPRA 4111 1111 1111 1111 LOJA\n"
    assert parse_statement(content, 2)[0].description == "COMPRA •••• LOJA"


def test_the_same_movement_in_two_accounts_is_two() -> None:
    content = "data;valor;descrição\n02/01/2026;-9,90;TARIFA\n"
    first, second = (parse_statement(content, 2, account=name)[0] for name in ("Banco A", "B"))
    assert first.sha256 != second.sha256
    assert parse_statement(content, 2, account=" banco  a ")[0].sha256 == first.sha256


def test_the_first_and_last_values_that_fit_are_read() -> None:
    content = "data;valor;descrição\n01/01/2000;0,01;x\n31/12/2100;99.999.999,99;x\n"
    assert [(line.occurred_on, line.amount) for line in parse_statement(content, 2)] == [
        (date(2000, 1, 1), 1),
        (date(2100, 12, 31), 9_999_999_999),
    ]


def test_the_header_tells_the_separator() -> None:
    content = "data;valor;descrição\n02/01/2026;5,00;a, b, c, d, e\n"
    assert parse_statement(content, 2)[0].description == "a, b, c, d, e"


def test_a_file_too_long_is_refused_whole() -> None:
    lines = "02/01/2026;1,00;x\n" * MAX_LINES
    assert len(parse_statement(f"data;valor;descrição\n{lines}", 2)) == MAX_LINES
    with pytest.raises(FinanceError) as refused:
        parse_statement(f"data;valor;descrição\n{lines}02/01/2026;1,00;x\n", 2)
    assert refused.value.code == "statement_format"
