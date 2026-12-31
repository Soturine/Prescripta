"""Estoque de insumos. Quem usa registra saída; quem cuida recebe, descarta, conta e corrige."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.api.pagination import PageParams
from app.core.auth import require_any_capability, require_capabilities
from app.database.models import UserModel
from app.database.session import get_db
from app.domain.user import Capability
from app.schemas.stock_schema import (
    StockCount,
    StockEntry,
    StockExit,
    StockFilter,
    StockItemRead,
    StockItemWrite,
    StockMovementRead,
    StockRemoval,
    StockUndo,
)
from app.services.stock_service import StockService

router = APIRouter(prefix="/stock", tags=["stock"])
DbSession = Annotated[Session, Depends(get_db)]


def _user(
    db: DbSession,
    user: Annotated[
        UserModel,
        Depends(require_any_capability(Capability.STOCK_USE, Capability.STOCK_MANAGE)),
    ],
) -> StockService:
    return StockService(db, user)


def _keeper(
    db: DbSession,
    user: Annotated[UserModel, Depends(require_capabilities(Capability.STOCK_MANAGE))],
) -> StockService:
    return StockService(db, user)


Uses = Annotated[StockService, Depends(_user)]
Keeps = Annotated[StockService, Depends(_keeper)]
Key = Annotated[str | None, Header(alias="Idempotency-Key", min_length=8, max_length=160)]
CREATED = status.HTTP_201_CREATED


@router.get("/items")
def list_stock(
    stock: Uses,
    show: StockFilter | None = None,
    q: Annotated[str, Query(max_length=100)] = "",
) -> list[StockItemRead]:
    return stock.items(show, q.strip())


@router.post("/items", status_code=CREATED)
def create_stock_item(payload: StockItemWrite, stock: Keeps) -> StockItemRead:
    return stock.save(payload)


@router.put("/items/{item_id}")
def update_stock_item(item_id: int, payload: StockItemWrite, stock: Keeps) -> StockItemRead:
    return stock.save(payload, item_id)


@router.post("/items/{item_id}/entries", status_code=CREATED)
def enter_stock(item_id: int, payload: StockEntry, stock: Keeps, key: Key = None) -> StockItemRead:
    return stock.enter(item_id, payload, key)


@router.post("/items/{item_id}/exits", status_code=CREATED)
def use_stock(item_id: int, payload: StockExit, stock: Uses, key: Key = None) -> StockItemRead:
    return stock.leave(item_id, payload, key)


@router.post("/items/{item_id}/discards", status_code=CREATED)
def discard_stock(
    item_id: int, payload: StockRemoval, stock: Keeps, key: Key = None
) -> StockItemRead:
    return stock.discard(item_id, payload, key)


@router.post("/items/{item_id}/counts", status_code=CREATED)
def count_stock(item_id: int, payload: StockCount, stock: Keeps, key: Key = None) -> StockItemRead:
    return stock.count(item_id, payload, key)


@router.get("/movements")
def list_stock_movements(
    stock: Uses, page: PageParams, item_id: int | None = None
) -> list[StockMovementRead]:
    return stock.read_movements(page.apply(stock.db, stock.movements(item_id)))


@router.post("/movements/{movement_id}/undo", status_code=CREATED)
def undo_stock_movement(movement_id: int, payload: StockUndo, stock: Keeps) -> StockItemRead:
    return stock.undo(movement_id, payload.reason)
