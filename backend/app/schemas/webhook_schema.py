from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.domain.webhook import DeliveryStatus, WebhookEvent

Chosen = Literal[WebhookEvent.PATIENT_CHANGED, WebhookEvent.IMPORT_REVIEWED]


class WebhookWrite(BaseModel):
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=500)]
    events: list[Chosen] = Field(min_length=1, max_length=2)


class WebhookRead(BaseModel):
    connection_id: int
    url: str
    events: list[WebhookEvent]
    created_at: datetime
    paused_at: datetime | None


class WebhookIssued(BaseModel):
    webhook: WebhookRead
    secret: str | None = Field(
        description="Aparece só agora. Vazio se o endereço não mudou: o segredo é o mesmo."
    )


class WebhookOverview(BaseModel):
    hosts: list[str] = Field(description="Endereços que quem opera a instalação permitiu.")
    webhooks: list[WebhookRead]


class WebhookDeliveryRead(BaseModel):
    message_id: str
    event: WebhookEvent
    status: DeliveryStatus
    attempts: int
    response_code: int | None
    problem: str | None
    created_at: datetime
    finished_at: datetime | None
    next_attempt_at: datetime | None
