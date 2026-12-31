"""Entradas, saídas e contagem do estoque. A linha do item trava: saldo não fica negativo."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import UserModel
from app.database.stock_models import StockItemModel, StockLotModel, StockMovementModel
from app.domain.stock import Lot, Move, StockError, is_expired, take
from app.schemas.stock_schema import (
    StockCount,
    StockEntry,
    StockExit,
    StockItemRead,
    StockItemWrite,
    StockLotRead,
    StockMovementRead,
    StockRemoval,
)
from app.services.audit_service import AuditService


class StockService:
    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user
        self.institution_id = user.institution_id

    def today(self) -> date:
        return datetime.now(ZoneInfo(self.user.institution.timezone)).date()

    # Itens --------------------------------------------------------------------------------

    def items(self, which: str | None, term: str) -> list[StockItemRead]:
        statement = select(StockItemModel).where(
            StockItemModel.institution_id == self.institution_id,
            StockItemModel.archived.is_(which == "archived"),
        )
        if term:
            statement = statement.where(
                StockItemModel.name.icontains(term, autoescape=True)
                | StockItemModel.sku.icontains(term, autoescape=True)
            )
        found = [self.read(item) for item in self.db.scalars(
            statement.order_by(StockItemModel.name, StockItemModel.id)
        )]  # fmt: skip
        if which == "low":
            return [item for item in found if item.low]
        if which == "expired":
            return [item for item in found if item.expired]
        return found

    def read(self, item: StockItemModel) -> StockItemRead:
        today = self.today()
        lots = [
            StockLotRead(
                id=lot.id, code=lot.code, expires_on=lot.expires_on, quantity=lot.quantity,
                expired=is_expired(lot.expires_on, today),
            )
            for lot in item.lots
            # Lote zerado ainda pode ser contado, enquanto não vence.
            if lot.quantity or not is_expired(lot.expires_on, today)
        ]  # fmt: skip
        available = sum(lot.quantity for lot in lots if not lot.expired)
        return StockItemRead(
            id=item.id,
            sku=item.sku,
            name=item.name,
            unit=item.unit,
            minimum=item.minimum,
            archived=item.archived,
            available=available,
            expired=sum(lot.quantity for lot in lots if lot.expired),
            low=available < item.minimum,
            lots=lots,
        )

    def save(self, payload: StockItemWrite, item_id: int | None = None) -> StockItemRead:
        item = (
            self._item(item_id)
            if item_id is not None
            else StockItemModel(institution_id=self.institution_id)
        )
        if payload.archived and any(lot.quantity for lot in item.lots):
            raise StockError("still_in_stock", "Ainda há quantidade. Zere o estoque antes.")
        for name, value in payload.model_dump().items():
            setattr(item, name, value)
        try:
            with self.db.begin_nested():
                self.db.add(item)
                self.db.flush()
        except IntegrityError as exc:
            raise StockError("sku_exists", "Já existe um item com este código.") from exc
        self._audit("stock.item.saved", item.id)
        return self.read(item)

    def _item(self, item_id: int) -> StockItemModel:
        found = self.db.scalar(
            select(StockItemModel)
            .where(
                StockItemModel.id == item_id,
                StockItemModel.institution_id == self.institution_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if found is None:
            raise StockError("not_found", "Item não encontrado.")
        return found

    # Movimentos ---------------------------------------------------------------------------

    def _once(
        self,
        item_id: int,
        key: str | None,
        request: str,
        act: Callable[[StockItemModel, dict], None],
    ) -> StockItemRead:
        item = self._item(item_id)
        digest = hashlib.sha256(f"{item_id} {request}".encode()).hexdigest()
        known = key and self.db.scalar(
            select(StockMovementModel.request_sha256)
            .where(
                StockMovementModel.institution_id == self.institution_id,
                StockMovementModel.idempotency_key == key,
            )
            .limit(1)
        )
        if known and known != digest:
            raise StockError("idempotency_key_reused", "Esta chave já foi usada em outro pedido.")
        if not known:
            act(item, {"idempotency_key": key, "request_sha256": digest if key else None})
        self.db.flush()
        self.db.refresh(item)
        return self.read(item)

    def _move(
        self, lot: StockLotModel, kind: Move, quantity: int, stamp: dict, **extra: object
    ) -> None:
        lot.quantity += quantity
        movement = StockMovementModel(
            institution_id=self.institution_id, item_id=lot.item_id, lot_id=lot.id,
            kind=kind.value, quantity=quantity, created_by_user_id=self.user.id, **stamp, **extra,
        )  # fmt: skip
        self.db.add(movement)
        self.db.flush()
        self._audit(f"stock.{kind}", movement.id)

    def enter(self, item_id: int, payload: StockEntry, key: str | None) -> StockItemRead:
        def act(item: StockItemModel, stamp: dict) -> None:
            self._refuse_archived(item)
            if is_expired(payload.expires_on, self.today()):
                raise StockError("already_expired", "Este lote já venceu.")
            lot = next((lot for lot in item.lots if lot.code == payload.lot), None)
            if lot is None:
                lot = StockLotModel(
                    item_id=item.id, code=payload.lot, expires_on=payload.expires_on, quantity=0
                )
                self.db.add(lot)
                self.db.flush()
            elif lot.expires_on != payload.expires_on:
                if lot.quantity:
                    raise StockError(
                        "lot_differs", "Este lote já está registrado com outra validade."
                    )
                # Vazio, dá para corrigir a validade digitada errado.
                lot.expires_on = payload.expires_on
                self._audit("stock.lot.expiry_corrected", lot.id)
            self._move(lot, Move.ENTRY, payload.quantity, stamp)

        return self._once(item_id, key, f"entry {payload.model_dump_json()}", act)

    def leave(self, item_id: int, payload: StockExit, key: str | None) -> StockItemRead:
        def act(item: StockItemModel, stamp: dict) -> None:
            lots = {lot.id: lot for lot in item.lots}
            for lot_id, part in take(
                [Lot(lot.id, lot.quantity, lot.expires_on) for lot in item.lots],
                payload.quantity,
                self.today(),
            ):
                self._move(lots[lot_id], Move.EXIT, -part, stamp, reason=payload.reason)

        return self._once(item_id, key, f"exit {payload.model_dump_json()}", act)

    @staticmethod
    def _refuse_archived(item: StockItemModel) -> None:
        """Voltaria a ter quantidade fora da lista que todos veem."""

        if item.archived:
            raise StockError("archived", "Este item está arquivado.")

    @staticmethod
    def _lot(item: StockItemModel, lot_id: int) -> StockLotModel:
        lot = next((lot for lot in item.lots if lot.id == lot_id), None)
        if lot is None:
            raise StockError("not_found", "Lote não encontrado.")
        return lot

    def discard(self, item_id: int, payload: StockRemoval, key: str | None) -> StockItemRead:
        def act(item: StockItemModel, stamp: dict) -> None:
            lot = self._lot(item, payload.lot_id)
            if payload.quantity > lot.quantity:
                raise StockError("not_enough", "O lote não tem essa quantidade.")
            self._move(lot, Move.DISCARD, -payload.quantity, stamp, reason=payload.reason)

        return self._once(item_id, key, f"discard {payload.model_dump_json()}", act)

    def count(self, item_id: int, payload: StockCount, key: str | None) -> StockItemRead:
        def act(item: StockItemModel, stamp: dict) -> None:
            self._refuse_archived(item)
            lot = self._lot(item, payload.lot_id)
            if payload.counted == lot.quantity:
                raise StockError("count_matches", "A contagem é igual ao registrado.")
            self._move(
                lot, Move.COUNT, payload.counted - lot.quantity, stamp, reason=payload.reason
            )

        return self._once(item_id, key, f"count {payload.model_dump_json()}", act)

    def undo(self, movement_id: int, reason: str) -> StockItemRead:
        movement = self.db.scalar(
            select(StockMovementModel).where(
                StockMovementModel.id == movement_id,
                StockMovementModel.institution_id == self.institution_id,
            )
        )
        if movement is None:
            raise StockError("not_found", "Movimento não encontrado.")
        item = self._item(movement.item_id)
        if movement.kind == Move.UNDO or self.db.scalar(
            select(StockMovementModel.id).where(StockMovementModel.reverses_id == movement.id)
        ):
            raise StockError("already_undone", "Este movimento já foi desfeito.")
        self._refuse_archived(item)
        lot = self._lot(item, movement.lot_id)
        if lot.quantity < movement.quantity:
            raise StockError("not_enough", "Parte desta entrada já saiu.")
        self._move(lot, Move.UNDO, -movement.quantity, {}, reason=reason, reverses_id=movement.id)
        self.db.refresh(item)
        return self.read(item)

    def movements(self, item_id: int | None):
        statement = select(StockMovementModel).where(
            StockMovementModel.institution_id == self.institution_id
        )
        if item_id is not None:
            statement = statement.where(StockMovementModel.item_id == item_id)
        return statement.order_by(StockMovementModel.id.desc())

    def read_movements(self, movements: list[StockMovementModel]) -> list[StockMovementRead]:
        undone = set(
            self.db.scalars(
                select(StockMovementModel.reverses_id).where(
                    StockMovementModel.reverses_id.in_([item.id for item in movements])
                )
            )
        )
        return [
            StockMovementRead(
                id=item.id,
                kind=Move(item.kind),
                quantity=item.quantity,
                lot=item.lot.code,
                reason=item.reason,
                reverses_id=item.reverses_id,
                undone=item.id in undone,
                author_name=item.author.name,
                created_at=item.created_at,
            )
            for item in movements
        ]

    def _audit(self, action: str, resource_id: int) -> None:
        AuditService(self.db, auto_commit=False).record_action(
            user=self.user,
            action=action,
            resource_type="stock",
            resource_id=str(resource_id),
            details={},
        )
