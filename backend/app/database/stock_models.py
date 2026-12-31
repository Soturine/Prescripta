"""Estoque de insumos da organização, sem ligação com o cadastro de medicamentos."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.models import UserModel
from app.database.session import Base


class StockItemModel(Base):
    __tablename__ = "stock_items"
    __table_args__ = (
        UniqueConstraint("institution_id", "sku"),
        CheckConstraint("minimum >= 0", name="ck_stock_item_minimum"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False)
    sku: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    minimum: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    archived: Mapped[bool] = mapped_column(default=False, nullable=False)

    lots: Mapped[list[StockLotModel]] = relationship(
        order_by="StockLotModel.expires_on, StockLotModel.id", lazy="selectin"
    )


class StockLotModel(Base):
    __tablename__ = "stock_lots"
    __table_args__ = (
        UniqueConstraint("item_id", "code"),
        CheckConstraint("quantity >= 0", name="ck_stock_lot_quantity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("stock_items.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(60), nullable=False)
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Igual à soma dos movimentos do lote.
    quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class StockMovementModel(Base):
    """Só recebe linhas. Desfazer é outro movimento, que aponta para este."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        UniqueConstraint("reverses_id"),
        UniqueConstraint("institution_id", "idempotency_key", "lot_id"),
        CheckConstraint("quantity <> 0", name="ck_stock_movement_quantity"),
        Index("ix_stock_movements_item", "item_id", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("stock_items.id"), nullable=False)
    lot_id: Mapped[int] = mapped_column(ForeignKey("stock_lots.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    # Com sinal: negativo é saída.
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reverses_id: Mapped[int | None] = mapped_column(
        ForeignKey("stock_movements.id"), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    request_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )

    lot: Mapped[StockLotModel] = relationship(lazy="joined")
    author: Mapped[UserModel] = relationship(lazy="joined")
