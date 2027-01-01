from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HookSource(BaseModel):
    label: str


class HookCard(BaseModel):
    uuid: str
    summary: str = Field(max_length=140)
    detail: str
    indicator: Literal["info", "warning", "critical"]
    source: HookSource


class HookAnswer(BaseModel):
    cards: list[HookCard]


class HookOverrideCode(BaseModel):
    code: str = Field(max_length=80)


class HookOverride(BaseModel):
    # O comentário livre pode trazer dado do paciente: é aceito e não é guardado.
    reason: HookOverrideCode | None = None


class HookFeedbackItem(BaseModel):
    card: str = Field(min_length=8, max_length=64)
    outcome: Literal["accepted", "overridden"]
    outcomeTimestamp: datetime | None = None
    overrideReason: HookOverride | None = None


class HookFeedback(BaseModel):
    feedback: list[HookFeedbackItem] = Field(min_length=1, max_length=50)
