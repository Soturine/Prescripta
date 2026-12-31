from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.domain.connection import MAX_DAYS, ConnectionScope, ConnectionStatus


class ConnectionRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120, description="O sistema que vai se conectar.")
    purpose: str = Field(min_length=5, max_length=300, description="Para quê, e com que base.")
    scopes: list[ConnectionScope] = Field(min_length=1, max_length=len(ConnectionScope))
    days: int = Field(default=90, ge=1, le=MAX_DAYS)

    @field_validator("scopes")
    @classmethod
    def _once(cls, value: list[ConnectionScope]) -> list[ConnectionScope]:
        return sorted(set(value))


class ConnectionRead(BaseModel):
    id: int
    name: str
    purpose: str
    scopes: list[ConnectionScope]
    status: ConnectionStatus
    owner: str
    mine: bool
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None


class ConnectionIssued(BaseModel):
    connection: ConnectionRead
    token: str = Field(description="Aparece só agora. O servidor guarda apenas um resumo.")
