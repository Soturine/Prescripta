"""Contratos do estoque de insumos."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.domain.stock import Move
from app.schemas.clinic_schema import ScheduleDate, StrictModel, UtcDatetime

MAX_QUANTITY = 1_000_000
Quantity = Annotated[int, Field(gt=0, le=MAX_QUANTITY)]
Reason = Annotated[str, Field(min_length=3, max_length=200)]
Code = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40, to_upper=True)
]


class StockItemWrite(StrictModel):
    sku: Code
    name: str = Field(min_length=2, max_length=160)
    unit: str = Field(min_length=1, max_length=20)
    minimum: int = Field(default=0, ge=0, le=MAX_QUANTITY)
    archived: bool = False


class StockLotRead(BaseModel):
    id: int
    code: str
    expires_on: date | None
    quantity: int
    expired: bool


class StockItemRead(BaseModel):
    id: int
    sku: str
    name: str
    unit: str
    minimum: int
    archived: bool
    # Só o que está dentro da validade.
    available: int
    expired: int
    low: bool
    lots: list[StockLotRead]


class StockEntry(StrictModel):
    lot: Code
    expires_on: ScheduleDate | None = None
    quantity: Quantity


class StockExit(StrictModel):
    quantity: Quantity
    reason: Reason | None = None


class StockRemoval(StrictModel):
    lot_id: int
    quantity: Quantity
    reason: Reason


class StockCount(StrictModel):
    lot_id: int
    counted: int = Field(ge=0, le=MAX_QUANTITY)
    reason: Reason


class StockUndo(StrictModel):
    reason: Reason


class StockMovementRead(BaseModel):
    id: int
    kind: Move
    quantity: int
    lot: str
    reason: str | None
    reverses_id: int | None
    undone: bool
    author_name: str
    created_at: UtcDatetime


StockFilter = Literal["low", "expired", "archived"]
