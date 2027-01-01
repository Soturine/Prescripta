"""Endereço que recebe avisos de uma conexão e o que já foi enviado a ele."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection_models import ApiConnectionModel
from app.database.session import Base


class WebhookModel(Base):
    __tablename__ = "webhooks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    # Um endereço por conexão: encerrou a conexão, os avisos param junto.
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("api_connections.id"), nullable=False, unique=True
    )
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    events: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    secret_encrypted: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    # Parado depois de falhar em todas as tentativas. O que está na fila espera.
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    connection: Mapped[ApiConnectionModel] = relationship()


class WebhookDeliveryModel(Base):
    __tablename__ = "webhook_deliveries"
    __table_args__ = (Index("ix_webhook_deliveries_due", "status", "next_attempt_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    webhook_id: Mapped[int] = mapped_column(ForeignKey("webhooks.id"), nullable=False, index=True)
    # Vai em toda tentativa: quem recebe usa para não tratar o mesmo aviso duas vezes.
    message_id: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    event: Mapped[str] = mapped_column(String(40), nullable=False)
    subject: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    response_code: Mapped[int | None] = mapped_column(Integer)
    problem: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    webhook: Mapped[WebhookModel] = relationship()
