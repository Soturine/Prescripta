"""Leitura de extrato em CSV: data, valor e descrição. Dúvida vira recusa, nunca palpite."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from app.domain.finance import MAX_AMOUNT, FinanceError, hide_card_data

MAX_LINES = 5_000
_COLUMNS = {
    "date": {"data", "date", "fecha", "data lancamento", "data lançamento"},
    "amount": {"valor", "amount", "importe", "value"},
    "description": {"descricao", "descrição", "description", "historico", "histórico", "concepto"},
}
# Alguns bancos escrevem todo valor positivo e dizem o sentido em outra coluna.
_SIDE_COLUMNS = {
    "tipo", "type", "natureza", "d/c", "c/d", "dc", "cd", "débito/crédito", "debito/credito",
    "crédito/débito", "credito/debito", "tipo lancamento", "tipo lançamento",
}  # fmt: skip
_SIDES = dict.fromkeys(("d", "deb", "debito", "débito", "debit", "saida", "saída", "cargo"), -1)
_SIDES |= dict.fromkeys(("c", "cred", "credito", "crédito", "credit", "entrada", "abono"), 1)


@dataclass(frozen=True)
class StatementLine:
    occurred_on: date
    amount: int
    description: str
    sha256: str


def _fail(line: int, what: str, message: str) -> FinanceError:
    return FinanceError(f"statement_{what}", f"Linha {line}: {message}", line=line)


def parse_amount(text: str, exponent: int) -> int | None:
    """`1.234,56`, `1,234.56` e `-1234.5` são claros. `1,234` em moeda com centavos não é."""

    value = re.sub(r"[\s\u00a0]|R\$|US\$|[€$£]", "", text).replace("\u2212", "-")
    if value.startswith("(") and value.endswith(")"):
        value = f"-{value[1:-1]}"
    match = re.fullmatch(r"([+-]?)(\d{1,3}(?:([.,])\d{3})+|\d+)(?:([.,])(\d{1,2}))?", value, re.A)
    if match is None:
        return None
    sign, whole, thousands, decimal, cents = match.groups()
    if thousands and (thousands == decimal or (decimal is None and exponent)):
        return None
    if cents and len(cents) > exponent:
        return None
    number = Decimal(re.sub(r"\D", "", whole) + "." + (cents or "0"))
    amount = int(number * 10**exponent)
    return -amount if sign == "-" else amount


def _parse_day(text: str) -> date | None:
    for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            day = datetime.strptime(text.strip(), pattern).date()
        except ValueError:
            continue
        # Fora disso é erro de digitação, e as contas de dias perto dela estourariam.
        return day if 2000 <= day.year <= 2100 else None
    return None


def _side_of(rows: list[list[str]], names: list[str]) -> int | None:
    """A coluna que diz débito ou crédito. `tipo` também pode dizer Pix ou TED: aí não serve."""

    for place, name in enumerate(names):
        if name in _SIDE_COLUMNS and any(
            len(row) == len(names) and row[place].strip().casefold() in _SIDES for row in rows
        ):
            return place
    return None


def parse_statement(content: str, exponent: int, *, account: str = "") -> list[StatementLine]:
    text = content.removeprefix("\ufeff").strip("\r\n")
    header = text.split("\n", 1)[0]
    delimiter = max(";\t,", key=header.count)
    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter, strict=True))
    except csv.Error as exc:
        raise FinanceError("statement_format", "O arquivo não é um CSV que dê para ler.") from exc
    names = [cell.strip().casefold() for cell in rows[0]] if rows else []
    places = {
        field: next((index for index, name in enumerate(names) if name in known), None)
        for field, known in _COLUMNS.items()
    }
    if None in places.values():
        raise FinanceError(
            "statement_format", "A primeira linha precisa ter as colunas data, valor e descrição."
        )
    if len(rows) > MAX_LINES + 1:
        raise FinanceError("statement_format", f"Envie até {MAX_LINES} linhas por vez.")
    side = _side_of(rows[1:], names)
    seen: Counter[tuple] = Counter()
    lines = []
    for number, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row):
            continue
        if len(row) != len(names):
            raise _fail(number, "columns", "o número de colunas não confere.")
        day = _parse_day(row[places["date"]])
        amount = parse_amount(row[places["amount"]], exponent)
        description = hide_card_data(" ".join(row[places["description"]].split()))[:200]
        if day is None:
            raise _fail(number, "date", "data não reconhecida.")
        if amount is None or not 0 < abs(amount) <= MAX_AMOUNT:
            raise _fail(number, "amount", "valor não reconhecido.")
        if side is not None:
            sign = _SIDES.get(row[side].strip().casefold())
            if sign is None or (sign > 0 > amount):
                raise _fail(number, "side", "não dá para saber se é débito ou crédito.")
            amount = sign * abs(amount)
        # Dois Pix iguais no mesmo dia são dois. O mesmo arquivo trazido de novo, não.
        fact = (day, amount, description.casefold())
        seen[fact] += 1
        # A mesma tarifa em duas contas também são duas.
        origin = " ".join(account.split()).casefold()
        key = "\n".join((origin, *map(str, fact), str(seen[fact])))
        digest = hashlib.sha256(key.encode()).hexdigest()
        lines.append(StatementLine(day, amount, description, digest))
    if not lines:
        raise FinanceError("statement_format", "O arquivo não tem nenhuma linha de movimento.")
    return lines
