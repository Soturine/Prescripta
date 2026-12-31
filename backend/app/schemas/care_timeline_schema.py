from datetime import datetime
from typing import Literal

from pydantic import BaseModel

TimelineKind = Literal[
    "visit",
    "appointment",
    "record",
    "document",
    "clinical_event",
    "prescription_check",
    "protocol",
]


class TimelineSource(BaseModel):
    """Onde o fato está guardado. A linha do tempo só aponta; a fonte continua sendo uma só."""

    kind: TimelineKind
    id: int
    system: str | None = None


class TimelineItem(BaseModel):
    kind: TimelineKind
    source: TimelineSource
    title: str
    summary: str | None = None
    occurred_at: datetime
    # `day`: só o dia é conhecido. `recorded`: o dia do fato é desconhecido; vale o do registro.
    precision: Literal["instant", "day", "recorded"] = "instant"
    status: str
    author: str | None = None
    visit_id: int | None = None
    restricted: bool = False
    addenda: int = 0
    follow_up_days: int | None = None


class CareTimeline(BaseModel):
    items: list[TimelineItem]
    total: int
    # Tipos que este perfil não lê. A lista não depende de haver conteúdo.
    not_shown: list[TimelineKind]
