"""Séries da agenda: repetir, mover e encerrar o que falta, sem pular nem sobrescrever em silêncio.

Cada data da série é um agendamento comum. Remarcar uma só a solta das próximas mudanças em bloco.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Any

from sqlalchemy import select

from app.database.clinic_models import (
    ClinicAppointmentModel,
    ClinicLocationModel,
    ClinicResourceModel,
    ClinicSeriesModel,
    ClinicServiceModel,
)
from app.database.models import PatientModel
from app.domain.clinic import (
    RELEASED,
    RESCHEDULABLE,
    AppointmentAction,
    AppointmentStatus,
    ClinicError,
    SeriesConflictError,
    local_instant,
    next_status,
    series_dates,
    zone,
)
from app.domain.instant import as_utc
from app.schemas.clinic_schema import SeriesCancel, SeriesMove, SeriesPlan
from app.services.clinic_service import ClinicService

Problem = dict[str, str]


class ClinicSeries:
    def __init__(self, clinic: ClinicService) -> None:
        self.clinic = clinic
        self.db = clinic.db

    def preview(self, plan: SeriesPlan) -> list[dict[str, Any]]:
        template, service, location = self._open(plan)
        result = []
        for day, instant in self._dates(plan, location):
            problem = None
            try:
                self._check(template(), service, location, instant)
            except ClinicError as exc:
                problem = exc.code
            result.append({"date": day, "starts_at": instant, "problem": problem})
        return result

    def create(
        self, plan: SeriesPlan, idempotency_key: str | None = None
    ) -> list[ClinicAppointmentModel]:
        template, service, location = self._open(plan)
        self._serialize(plan.resource_id, plan.practitioner_id, plan.patient_id)
        fingerprint, previous = self.clinic.replay(idempotency_key, plan, kind="series")
        if previous is not None:
            return self._members(previous.series_id)

        dates = self._dates(plan, location)
        skipped = set(plan.skip_dates)
        if skipped - {day for day, _ in dates}:
            raise ClinicError("unknown_date", "Uma das datas a pular não faz parte da série.")
        if len(skipped) == len(dates):
            raise ClinicError("empty_series", "Não sobrou nenhuma data para marcar.")
        first = as_utc(plan.starts_at).astimezone(zone(location.timezone))
        series = ClinicSeriesModel(
            institution_id=self.clinic.institution_id,
            every_weeks=plan.every_weeks,
            count=plan.count,
            first_date=first.date(),
            created_by_user_id=self.clinic._actor_id(),
        )
        self.db.add(series)
        self.db.flush()

        booked: list[ClinicAppointmentModel] = []
        problems: list[Problem] = []
        for position, (day, instant) in enumerate(dates, start=1):
            if day in skipped:
                continue
            record = template()
            record.series_id, record.series_position = series.id, position
            try:
                if instant is None:
                    raise ClinicError("nonexistent_time", "Este horário não existe nesta data.")
                self.clinic._reserve(record, service, location, instant, fit_in=False)
            except ClinicError as exc:
                problems.append({"date": day.isoformat(), "problem": exc.code})
                continue
            booked.append(record)
        self._refuse(problems)
        for record in booked:
            self.clinic._event(record, "create", None, details={"series_id": series.id})
            self.clinic._plan_reminder(record)
        self.clinic.remember(idempotency_key, fingerprint, booked[0])
        self.clinic._audit(
            "clinic.series.created",
            "clinic_series",
            series.id,
            {"appointments": len(booked), "skipped": len(skipped)},
        )
        self.db.flush()
        return self._members(series.id)

    def move(self, appointment_id: int, payload: SeriesMove) -> dict[str, Any]:
        """Desloca esta data e as próximas em dias e hora local. Falhou uma, não muda nenhuma."""

        known = self.clinic.appointment(appointment_id)
        practitioner = self.clinic._practitioner(payload.practitioner_id or known.practitioner_id)
        self._serialize(
            known.resource_id, practitioner.id, known.patient_id, known.practitioner_id
        )
        anchor = self.clinic._current(appointment_id, payload.expected_version)
        if anchor.status not in RESCHEDULABLE:
            next_status(anchor.status, "reschedule")
        tz = zone(anchor.location.timezone)
        target = as_utc(payload.starts_at).astimezone(tz)
        shift = target.date() - self._regular_date(anchor, tz)
        rest, kept = self._rest(anchor)
        moving = [record for record in rest if record is anchor or not record.series_detached]
        kept += [record.id for record in rest if record not in moving]
        # Indo para a frente, a última data sai primeiro e libera o lugar da anterior.
        moving.sort(key=lambda record: as_utc(record.starts_at), reverse=shift > timedelta(0))
        problems: list[Problem] = []
        with self.db.no_autoflush:
            for record in moving:
                before = as_utc(record.starts_at)
                details = {
                    "previous_starts_at": before.isoformat(),
                    "previous_practitioner_id": record.practitioner_id,
                    "series_id": record.series_id,
                }
                day = before.astimezone(tz).date() + shift
                if record is anchor:
                    day = target.date()
                try:
                    # Se o banco recusar uma data, só ela é desfeita e as outras ainda são
                    # conferidas: a resposta nomeia todas.
                    with self.db.begin_nested():
                        record.practitioner_id = practitioner.id
                        instant = local_instant(day, target.time(), tz)
                        if instant is None:
                            raise ClinicError(
                                "nonexistent_time", "Este horário não existe nesta data."
                            )
                        self.clinic._reserve(
                            record, record.service, record.location, instant, fit_in=False
                        )
                except ClinicError as exc:
                    problems.append({"date": day.isoformat(), "problem": exc.code})
                    continue
                self.clinic.moved(record, payload.reason_code, details)
                record.series_detached = False
        self._refuse(problems)
        self._audit("clinic.series.moved", anchor, len(moving), payload.reason_code)
        # Um aviso pela série, não um por encontro.
        for record in moving[:1]:
            self.clinic._tell(record)
        self.db.flush()
        return {"changed": len(moving), "kept": sorted(kept)}

    def cancel(self, appointment_id: int, payload: SeriesCancel) -> dict[str, Any]:
        anchor = self.clinic._current(appointment_id, payload.expected_version)
        next_status(anchor.status, AppointmentAction.CANCEL)
        rest, kept = self._rest(anchor)
        for record in rest:
            previous = record.status
            record.status = AppointmentStatus.CANCELLED.value
            record.version += 1
            self.clinic._drop_reminders(record.id)
            self.clinic._event(
                record,
                AppointmentAction.CANCEL,
                previous,
                reason=payload.reason_code,
                details={"series_id": record.series_id},
            )
        self._audit("clinic.series.cancelled", anchor, len(rest), payload.reason_code)
        for record in rest[:1]:
            self.clinic._tell(record)
        self.db.flush()
        return {"changed": len(rest), "kept": sorted(kept)}

    # Apoio --------------------------------------------------------------------------------

    def _open(self, plan: SeriesPlan):
        self.clinic._owned(PatientModel, plan.patient_id)
        self.clinic._practitioner(plan.practitioner_id)
        service, location = self.clinic._bookable(plan.service_id, plan.location_id)
        self.clinic._room(plan.resource_id, location)

        def template() -> ClinicAppointmentModel:
            return ClinicAppointmentModel(
                institution_id=self.clinic.institution_id,
                patient_id=plan.patient_id,
                practitioner_id=plan.practitioner_id,
                location_id=location.id,
                service_id=service.id,
                resource_id=plan.resource_id,
                status=AppointmentStatus.SCHEDULED.value,
                reminder_opt_in=plan.reminder_opt_in,
                created_by_user_id=self.clinic._actor_id(),
            )

        return template, service, location

    @staticmethod
    def _dates(
        plan: SeriesPlan, location: ClinicLocationModel
    ) -> list[tuple[date, datetime | None]]:
        tz = zone(location.timezone)
        first = as_utc(plan.starts_at).astimezone(tz)
        return series_dates(
            first.date(), first.time(), every_weeks=plan.every_weeks, count=plan.count, tz=tz
        )

    def _check(
        self,
        record: ClinicAppointmentModel,
        service: ClinicServiceModel,
        location: ClinicLocationModel,
        instant: datetime | None,
    ) -> None:
        if instant is None:
            raise ClinicError("nonexistent_time", "Este horário não existe nesta data.")
        self.clinic._check_slot(record, service, location, instant, fit_in=False)

    def _serialize(self, resource_id: int | None, *people: int) -> None:
        practitioner_id, patient_id, *others = people
        self.clinic._serialize(practitioner_id, patient_id, *others)
        if resource_id is not None:
            # Duas séries na mesma sala disputariam data por data e poderiam travar uma à outra.
            self.db.execute(
                select(ClinicResourceModel.id)
                .where(ClinicResourceModel.id == resource_id)
                .with_for_update(key_share=True)
            )

    def _members(self, series_id: int | None) -> list[ClinicAppointmentModel]:
        return list(
            self.db.scalars(
                select(ClinicAppointmentModel)
                .where(
                    ClinicAppointmentModel.institution_id == self.clinic.institution_id,
                    ClinicAppointmentModel.series_id == series_id,
                )
                .order_by(ClinicAppointmentModel.series_position)
            )
        )

    def _regular_date(self, anchor: ClinicAppointmentModel, tz: tzinfo) -> date:
        """Dia que esta data teria na série.

        Uma data mudada à mão saiu do ritmo. Contar o deslocamento a partir dela levaria as próximas
        a um dia da semana que ninguém escolheu.
        """

        own = as_utc(anchor.starts_at).astimezone(tz).date()
        if not anchor.series_detached:
            return own
        regular = [item for item in self._members(anchor.series_id) if not item.series_detached]
        if not regular:
            return own
        near = min(
            regular,
            key=lambda item: (
                item.series_position < anchor.series_position,
                abs(item.series_position - anchor.series_position),
            ),
        )
        weeks = self.db.get_one(ClinicSeriesModel, anchor.series_id).every_weeks
        gap = (anchor.series_position - near.series_position) * weeks
        return as_utc(near.starts_at).astimezone(tz).date() + timedelta(weeks=gap)

    def _rest(
        self, anchor: ClinicAppointmentModel
    ) -> tuple[list[ClinicAppointmentModel], list[int]]:
        """Esta data e as próximas ainda por acontecer, e os ids das que já não podem mudar."""

        if anchor.series_id is None:
            raise ClinicError("not_a_series", "Este compromisso não faz parte de uma série.")
        rows = self.db.scalars(
            select(ClinicAppointmentModel)
            .where(
                ClinicAppointmentModel.institution_id == self.clinic.institution_id,
                ClinicAppointmentModel.series_id == anchor.series_id,
                ClinicAppointmentModel.series_position >= anchor.series_position,
                ClinicAppointmentModel.status.not_in(RELEASED),
            )
            .order_by(ClinicAppointmentModel.id)
            .with_for_update(of=ClinicAppointmentModel)
            .execution_options(populate_existing=True)
        ).all()
        now = datetime.now(UTC)
        rest = [
            record
            for record in rows
            if record.id == anchor.id
            or (record.status in RESCHEDULABLE and as_utc(record.starts_at) > now)
        ]
        return rest, [record.id for record in rows if record not in rest]

    @staticmethod
    def _refuse(problems: list[Problem]) -> None:
        if problems:
            raise SeriesConflictError(sorted(problems, key=lambda item: item["date"]))

    def _audit(
        self, action: str, anchor: ClinicAppointmentModel, changed: int, reason: str
    ) -> None:
        self.clinic._audit(
            action,
            "clinic_series",
            anchor.series_id,
            {"from_position": anchor.series_position, "changed": changed, "reason_code": reason},
        )
