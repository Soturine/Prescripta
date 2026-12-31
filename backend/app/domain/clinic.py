"""Regras puras da agenda: estados, fuso IANA e geração de horários.

Reserva não é atendimento: `Appointment` descreve o compromisso; `Encounter` só existe quando o
atendimento começa. Instantes são guardados em UTC e a regra semanal em hora local, porque o
deslocamento de um fuso muda e não pode ser gravado como verdade.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class AppointmentStatus(StrEnum):
    REQUESTED = "requested"
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    CHECKED_IN = "checked_in"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class AppointmentAction(StrEnum):
    APPROVE = "approve"
    CONFIRM = "confirm"
    CHECK_IN = "check_in"
    CANCEL = "cancel"
    NO_SHOW = "no_show"


S, A = AppointmentStatus, AppointmentAction
# `in_progress` e `completed` não têm ação própria: só o Encounter os produz.
TRANSITIONS: dict[tuple[str, str], str] = {
    (S.REQUESTED, A.APPROVE): S.SCHEDULED,
    (S.REQUESTED, A.CANCEL): S.CANCELLED,
    (S.SCHEDULED, A.CONFIRM): S.CONFIRMED,
    (S.SCHEDULED, A.CHECK_IN): S.CHECKED_IN,
    (S.SCHEDULED, A.CANCEL): S.CANCELLED,
    (S.SCHEDULED, A.NO_SHOW): S.NO_SHOW,
    (S.CONFIRMED, A.CHECK_IN): S.CHECKED_IN,
    (S.CONFIRMED, A.CANCEL): S.CANCELLED,
    (S.CONFIRMED, A.NO_SHOW): S.NO_SHOW,
    (S.CHECKED_IN, A.CANCEL): S.CANCELLED,
}
RESCHEDULABLE = frozenset({S.REQUESTED.value, S.SCHEDULED.value, S.CONFIRMED.value})
RELEASED = frozenset({S.CANCELLED.value, S.NO_SHOW.value})
# Motivos administrativos fechados: texto livre viraria depósito de informação clínica.
REASON_CODES = frozenset(
    {
        "patient_request",
        "practitioner_unavailable",
        "clinic_unavailable",
        "duplicate",
        "fit_in",
        "other",
    }
)


class ClinicError(ValueError):
    """Pedido inválido segundo as regras da agenda."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class SlotConflictError(ClinicError):
    """O horário já está ocupado, ou o registro mudou desde a leitura."""


class SeriesConflictError(SlotConflictError):
    """Nada foi marcado: quem chama decide o que fazer com cada data."""

    def __init__(self, dates: list[dict[str, str]]) -> None:
        super().__init__("series_conflict", "Algumas datas da série não podem ser marcadas.")
        self.dates = dates


def next_status(current: str, action: str) -> str:
    target = TRANSITIONS.get((current, action))
    if target is None:
        raise SlotConflictError(
            "invalid_transition", "Esta ação não se aplica ao estado atual do agendamento."
        )
    return str(target)


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ClinicError("invalid_timezone", "Fuso horário IANA desconhecido.") from exc


def as_utc(value: datetime) -> datetime:
    """SQLite devolve datetime sem fuso; o que foi gravado sempre é UTC."""

    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def local_instant(day: date, clock: time, tz: ZoneInfo) -> datetime | None:
    """Instante UTC da hora local; None quando a hora não existe (salto do horário de verão)."""

    local = datetime.combine(day, clock, tzinfo=tz)
    instant = local.astimezone(UTC)
    return instant if instant.astimezone(tz).replace(tzinfo=None) == datetime.combine(
        day, clock
    ) else None


def series_dates(
    first: date, clock: time, *, every_weeks: int, count: int, tz: ZoneInfo
) -> list[tuple[date, datetime | None]]:
    """Mesma hora local em toda data. None marca o dia em que essa hora não existe."""

    days = (first + timedelta(weeks=every_weeks * index) for index in range(count))
    return [(day, local_instant(day, clock, tz)) for day in days]


@dataclass(frozen=True)
class WeeklyWindow:
    weekday: int
    start: time
    end: time
    valid_from: date
    valid_until: date | None


Interval = tuple[datetime, datetime]


def windows_on(day: date, windows: Iterable[WeeklyWindow], tz: ZoneInfo) -> list[Interval]:
    """Janelas do dia em UTC, unindo as contíguas."""

    found: list[Interval] = []
    for window in windows:
        if window.weekday != day.weekday() or day < window.valid_from:
            continue
        if window.valid_until is not None and day > window.valid_until:
            continue
        start = local_instant(day, window.start, tz)
        end = local_instant(day, window.end, tz)
        if start is None or end is None:
            # Borda inexistente: usa a conversão normalizada, que cai logo após o salto.
            start = start or datetime.combine(day, window.start, tzinfo=tz).astimezone(UTC)
            end = end or datetime.combine(day, window.end, tzinfo=tz).astimezone(UTC)
        if end > start:
            found.append((start, end))
    merged: list[Interval] = []
    for start, end in sorted(found):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def overlaps(first: Interval, second: Interval) -> bool:
    """Intervalos semiabertos: encostar não é sobrepor."""

    return first[0] < second[1] and second[0] < first[1]


def free_slots(
    windows: Iterable[Interval],
    busy: list[Interval],
    *,
    duration: timedelta,
    buffer: timedelta,
    not_before: datetime,
) -> Iterator[Interval]:
    step = timedelta(minutes=15 if duration < timedelta(minutes=30) else 30)
    for start, end in windows:
        cursor = start
        while cursor + duration <= end:
            occupied = (cursor, cursor + duration + buffer)
            if cursor >= not_before and not any(overlaps(occupied, item) for item in busy):
                yield (cursor, cursor + duration)
            cursor += step


def neutral_reminder(starts_at: datetime, tz: ZoneInfo, location_name: str) -> str:
    """Sem serviço, especialidade, profissional ou paciente: quem lê a tela não infere nada."""

    local = as_utc(starts_at).astimezone(tz)
    return f"Você tem um compromisso em {local:%d/%m/%Y} às {local:%H:%M}, {location_name}."
