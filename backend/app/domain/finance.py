"""Dinheiro da clínica: o que ela cobra de quem atende e o que ela paga.

Não é a assinatura do Prescripta, que tem domínio próprio, e não é escrituração fiscal. Valores são
inteiros na menor unidade da moeda. Nada é editado: cada correção é outro lançamento.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

# Dez dígitos na menor unidade: acima disso é erro de digitação, não uma cobrança.
MAX_AMOUNT = 9_999_999_999


class FinanceError(ValueError):
    def __init__(self, code: str, message: str, *, line: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        # Linha do arquivo enviado, quando o problema está em uma.
        self.line = line


class Account(StrEnum):
    """Conta do livro. Positivo aumenta o que a clínica tem a receber, tem ou gastou."""

    MONEY = "money"
    RECEIVABLE = "receivable"
    REVENUE = "revenue"
    # O que a clínica deve ao paciente, porque ele pagou adiantado.
    PATIENT_CREDIT = "patient_credit"
    PAYABLE = "payable"
    EXPENSE = "expense"


class EntryKind(StrEnum):
    CHARGE = "charge"
    # Abatimento depois de emitida: diminui o que falta receber.
    ADJUSTMENT = "adjustment"
    RECEIPT = "receipt"
    REFUND = "refund"
    CREDIT_DEPOSIT = "credit_deposit"
    CREDIT_USE = "credit_use"
    CREDIT_RETURN = "credit_return"
    BILL = "bill"
    PAYMENT = "payment"


class Method(StrEnum):
    CASH = "cash"
    PIX = "pix"
    # A maquininha é da clínica: aqui só fica que houve pagamento, nunca o cartão.
    CARD_TERMINAL = "card_terminal"
    TRANSFER = "transfer"
    OTHER = "other"


# De onde sai e para onde vai: (conta que aumenta, conta que diminui).
_POSTINGS: dict[EntryKind, tuple[Account, Account]] = {
    EntryKind.CHARGE: (Account.RECEIVABLE, Account.REVENUE),
    EntryKind.ADJUSTMENT: (Account.REVENUE, Account.RECEIVABLE),
    EntryKind.RECEIPT: (Account.MONEY, Account.RECEIVABLE),
    EntryKind.REFUND: (Account.RECEIVABLE, Account.MONEY),
    EntryKind.CREDIT_DEPOSIT: (Account.MONEY, Account.PATIENT_CREDIT),
    EntryKind.CREDIT_USE: (Account.PATIENT_CREDIT, Account.RECEIVABLE),
    EntryKind.CREDIT_RETURN: (Account.PATIENT_CREDIT, Account.MONEY),
    EntryKind.BILL: (Account.EXPENSE, Account.PAYABLE),
    EntryKind.PAYMENT: (Account.PAYABLE, Account.MONEY),
}
MONEY_KINDS = frozenset(kind for kind, pair in _POSTINGS.items() if Account.MONEY in pair)


def check_amount(amount: int) -> None:
    if not 0 < amount <= MAX_AMOUNT:
        raise FinanceError("invalid_amount", "Informe um valor maior que zero.")


def postings_for(kind: EntryKind, amount: int) -> dict[Account, int]:
    check_amount(amount)
    up, down = _POSTINGS[kind]
    return {up: amount, down: -amount}


def reverse(postings: dict[Account, int]) -> dict[Account, int]:
    return {account: -value for account, value in postings.items()}


def check_part(amount: int, *, left: int) -> None:
    """Baixa parcial: nunca passa do que falta, que é o que impede baixa em dobro."""

    check_amount(amount)
    if amount > left:
        raise FinanceError("above_balance", "O valor passa do que falta.")


def line_total(quantity: int, unit: int, discount: int) -> int:
    if not 1 <= quantity <= 1_000:
        raise FinanceError("invalid_quantity", "Informe a quantidade.")
    total = quantity * unit
    if not 0 <= discount <= total:
        raise FinanceError("discount_above_total", "O desconto não pode passar do valor.")
    return total - discount


def share_of(amount: int, percent: Decimal) -> int:
    """Parte de um valor, com meio centavo para cima. Nunca passa por ponto flutuante."""

    if not percent.is_finite() or not 0 <= percent <= 100:
        raise FinanceError("invalid_percent", "Informe um percentual entre 0 e 100.")
    return int((Decimal(amount) * percent / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def split(amount: int, weights: list[int]) -> list[int]:
    """Reparte sem perder nem criar centavo: a soma das partes é sempre o valor."""

    whole, done, given = sum(weights), 0, 0
    parts = []
    for weight in weights:
        done += weight
        parts.append(amount * done // whole - given)
        given += parts[-1]
    return parts


def state_of(total: int, settled: int, due_on: date, *, cancelled: bool, today: date) -> str:
    if cancelled:
        return "cancelled"
    if settled == total:
        return "paid"
    if due_on < today:
        return "overdue"
    return "partial" if settled else "open"


def price_on(prices: Iterable[tuple[date, int]], day: date) -> int | None:
    valid = [price for price in prices if price[0] <= day]
    return max(valid)[1] if valid else None


def check_open(day: date, closed_through: date | None, *, today: date) -> None:
    if closed_through is not None and day <= closed_through:
        raise FinanceError("period_closed", "Este período já foi fechado. Use uma data posterior.")
    if day > today:
        raise FinanceError("future_date", "A data não pode ser futura.")


_DIGITS = re.compile(r"\d+")
# Dígitos em grupos, com espaço, ponto, barra ou traço no meio.
_RUN = re.compile(r"\d+(?:[\s./-]{1,3}\d+)*")
_CARD_SHAPES = {(4, 4, 4, 4), (4, 6, 5), (4, 6, 4)}


def _is_card(number: str) -> bool:
    digits = [int(character) for character in number]
    if not 13 <= len(digits) <= 19 or not 2 <= digits[0] <= 6 or _is_cnpj(digits):
        return False
    doubled = [value * 2 for value in digits[-2::-2]]
    return (sum(digits[-1::-2]) + sum(value // 10 + value % 10 for value in doubled)) % 10 == 0


def _is_cnpj(digits: list[int]) -> bool:
    if len(digits) != 14:
        return False
    for size in (12, 13):
        weights = [(size - 1 - place) % 8 + 2 for place in range(size)]
        rest = sum(value * weight for value, weight in zip(digits, weights, strict=False)) % 11
        if digits[size] != (0 if rest < 2 else 11 - rest):
            return False
    return True


def _cards(text: str) -> list[tuple[int, int]]:
    """Onde há número de cartão: a sequência inteira ou um pedaço com cara de cartão."""

    found = []
    for run in _RUN.finditer(text):
        groups = [(run.start() + g.start(), run.start() + g.end(), g[0])
                  for g in _DIGITS.finditer(run[0])]  # fmt: skip
        if _is_card("".join(number for _, _, number in groups)):
            found.append((run.start(), run.end()))
            continue
        first = 0
        while first < len(groups):
            size = 1
            for wanted in (1, 3, 4):
                part = [number for _, _, number in groups[first : first + wanted]]
                shaped = wanted == 1 or tuple(map(len, part)) in _CARD_SHAPES
                if shaped and _is_card("".join(part)):
                    found.append((groups[first][0], groups[first + wanted - 1][1]))
                    size = wanted
                    break
            first += size
    return found


def check_card_data(text: str | None) -> None:
    """Número de cartão não pode ser guardado nem por engano, em campo nenhum."""

    if _cards(text or ""):
        raise FinanceError("card_data", "Não escreva número de cartão aqui.")


def hide_card_data(text: str) -> str:
    """Para texto que a pessoa não escreveu, como o do banco: esconde em vez de recusar."""

    for start, end in reversed(_cards(text)):
        text = f"{text[:start]}••••{text[end:]}"
    return text