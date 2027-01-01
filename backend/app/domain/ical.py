"""Arquivo de calendário (RFC 5545). Os nomes são digitados por pessoas e passam por `escape`."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta


@dataclass(frozen=True)
class Event:
    uid: str
    version: int
    starts_at: datetime
    ends_at: datetime
    title: str
    place: str
    cancelled: bool = False


def escape(value: str) -> str:
    """Sem isto, uma quebra de linha no nome criaria outro campo."""

    clean = " ".join(value.split())
    return clean.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")


def fold(line: str) -> str:
    """Linhas de até 75 octetos. A continuação começa com espaço e não corta uma letra ao meio."""

    parts, current = [], ""
    for letter in line:
        if len((current + letter).encode()) > 74:
            parts.append(current)
            current = ""
        current += letter
    return "\r\n ".join([*parts, current])


def calendar(
    events: Iterable[Event],
    *,
    now: datetime,
    name: str | None = None,
    refresh: timedelta | None = None,
) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Prescripta//Agenda//PT"]
    if name:
        lines += [f"NAME:{escape(name)}", f"X-WR-CALNAME:{escape(name)}"]
    if refresh:
        every = f"PT{int(refresh.total_seconds() // 60)}M"
        lines += [f"REFRESH-INTERVAL;VALUE=DURATION:{every}", f"X-PUBLISHED-TTL:{every}"]
    for event in events:
        moments = {"DTSTAMP": now, "DTSTART": event.starts_at, "DTEND": event.ends_at}
        lines += [
            "BEGIN:VEVENT",
            f"UID:{event.uid}",
            f"SEQUENCE:{event.version}",
            *(f"{key}:{at.astimezone(UTC):%Y%m%dT%H%M%SZ}" for key, at in moments.items()),
            f"SUMMARY:{escape(event.title)}",
            f"LOCATION:{escape(event.place)}",
            f"STATUS:{'CANCELLED' if event.cancelled else 'CONFIRMED'}",
            "END:VEVENT",
        ]
    return "\r\n".join([*map(fold, [*lines, "END:VCALENDAR"]), ""])
