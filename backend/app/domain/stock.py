"""Estoque de insumos: item, lote e quantidade. Não conhece medicamento, dose nem paciente."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class StockError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class Move(StrEnum):
    ENTRY = "entry"
    EXIT = "exit"
    DISCARD = "discard"
    # Diferença encontrada ao contar a prateleira.
    COUNT = "count"
    UNDO = "undo"


@dataclass(frozen=True)
class Lot:
    id: int
    quantity: int
    expires_on: date | None


def is_expired(expires_on: date | None, today: date) -> bool:
    """O último dia da validade ainda vale."""

    return expires_on is not None and expires_on < today


def take(lots: Iterable[Lot], quantity: int, today: date) -> list[tuple[int, int]]:
    """Sai primeiro o que vence antes. Lote vencido não sai para uso, só para descarte."""

    usable = sorted(
        (lot for lot in lots if lot.quantity > 0 and not is_expired(lot.expires_on, today)),
        key=lambda lot: (lot.expires_on or date.max, lot.id),
    )
    taken = []
    for lot in usable:
        if quantity == 0:
            break
        part = min(lot.quantity, quantity)
        taken.append((lot.id, part))
        quantity -= part
    if quantity:
        raise StockError("not_enough", "Não há quantidade suficiente dentro da validade.")
    return taken
