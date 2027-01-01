"""Linha do tempo do paciente, montada na leitura a partir das tabelas de cada área.

Nada é copiado: cada item aponta para a sua fonte. Quem lê recebe só o que o próprio perfil já lê
na tela de origem, e a resposta diz quais tipos ficaram de fora.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, load_only

from app.database.clinic_models import ClinicAppointmentModel, ClinicEncounterModel
from app.database.models import (
    EmergencyProtocolRunModel,
    PatientClinicalDocumentModel,
    PatientClinicalTimelineEventModel,
    PrescriptionAuditModel,
    UserModel,
)
from app.domain.clinic import AppointmentStatus
from app.domain.instant import as_utc
from app.domain.organization import Module
from app.domain.user import Capability
from app.services.clinical_record_service import ClinicalRecordService
from app.services.organization_service import modules_of

Item = dict[str, Any]

# Com atendimento, o horário já aparece como consulta; cancelado não aconteceu.
_BOOKED = (
    AppointmentStatus.REQUESTED,
    AppointmentStatus.SCHEDULED,
    AppointmentStatus.CONFIRMED,
    AppointmentStatus.CHECKED_IN,
    AppointmentStatus.NO_SHOW,
)


def _item(kind: str, id_: int, occurred_at: datetime, *, system: str | None = None, **rest) -> Item:
    source = {"kind": kind, "id": id_, "system": system}
    return {"kind": kind, "source": source, "occurred_at": as_utc(occurred_at), **rest}


def _dated(event: datetime | None, recorded: datetime) -> Item:
    if event is None:
        return {"occurred_at": recorded, "precision": "recorded"}
    whole_day = as_utc(event).astimezone(UTC).time() == time(0)
    return {"occurred_at": event, "precision": "day" if whole_day else "instant"}


class CareTimelineService:
    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user
        self.modules = modules_of(user.institution)

    def read(self, patient_id: int, *, limit: int, offset: int) -> dict[str, Any]:
        items: list[Item] = []
        not_shown: list[str] = []
        for kind, module, capabilities, source in (
            ("visit", Module.RECORDS, {Capability.RECORD_READ}, self._visits),
            (
                "appointment",
                Module.SCHEDULING,
                {Capability.SCHEDULE_READ_OWN, Capability.SCHEDULE_READ_UNIT},
                self._appointments,
            ),
            ("record", Module.RECORDS, {Capability.RECORD_READ}, self._records),
            ("document", Module.RECORDS, {Capability.PATIENT_READ}, self._documents),
            ("clinical_event", Module.RECORDS, {Capability.PATIENT_TIMELINE_READ}, self._events),
            (
                "prescription_check",
                Module.MEDICATION_SAFETY,
                {Capability.PRESCRIPTION_CHECK},
                self._checks,
            ),
            (
                "protocol",
                Module.MEDICATION_SAFETY,
                {Capability.PATIENT_TIMELINE_READ},
                self._protocols,
            ),
        ):
            if module not in self.modules:
                continue
            if capabilities & set(self.user.capabilities or []):
                items.extend(source(patient_id))
            else:
                not_shown.append(kind)
        items.sort(
            key=lambda item: (item["occurred_at"], item["kind"], item["source"]["id"]),
            reverse=True,
        )
        return {
            "items": items[offset : offset + limit],
            "total": len(items),
            "not_shown": sorted(not_shown),
        }

    def _of(self, model: type, patient_id: int, *conditions, options=()) -> Iterable[Any]:
        return self.db.scalars(
            select(model).where(model.patient_id == patient_id, *conditions).options(*options)
        )

    def _visits(self, patient_id: int) -> Iterator[Item]:
        booked = [joinedload(ClinicEncounterModel.appointment)]
        for visit in self._of(ClinicEncounterModel, patient_id, options=booked):
            yield _item(
                "visit",
                visit.id,
                visit.started_at,
                title=visit.appointment.service.name,
                status="completed" if visit.finished_at else "in_progress",
                author=visit.appointment.practitioner.name,
                visit_id=visit.id,
                follow_up_days=visit.follow_up_days,
            )

    def _appointments(self, patient_id: int) -> Iterator[Item]:
        booked = [ClinicAppointmentModel.status.in_([status.value for status in _BOOKED])]
        if Capability.SCHEDULE_READ_UNIT not in self.user.capabilities:
            booked.append(ClinicAppointmentModel.practitioner_id == self.user.id)
        for hour in self._of(ClinicAppointmentModel, patient_id, *booked):
            yield _item(
                "appointment",
                hour.id,
                hour.starts_at,
                title=hour.service.name,
                status=hour.status,
                author=hour.practitioner.name,
            )

    def _records(self, patient_id: int) -> Iterator[Item]:
        service = ClinicalRecordService(self.db, self.user)
        for record in map(service.summary, service.records(patient_id)):
            yield _item(
                "record",
                record["id"],
                record["signed_at"] or record["created_at"],
                title=record["title"],
                status=record["status"],
                author=record["author_name"],
                visit_id=record["encounter_id"],
                restricted=record["record_class"] == "restricted",
                addenda=record["addenda"],
            )

    def _documents(self, patient_id: int) -> Iterator[Item]:
        for document in self._of(PatientClinicalDocumentModel, patient_id):
            yield _item(
                "document",
                document.id,
                **_dated(document.document_date, document.uploaded_at),
                system=document.source_system,
                title=document.title,
                summary=document.summary or None,
                status=document.review_status,
            )

    def _events(self, patient_id: int) -> Iterator[Item]:
        for event in self._of(PatientClinicalTimelineEventModel, patient_id):
            # Envio e revisão de documento e protocolo executado já aparecem pela própria fonte.
            if {"document_id", "run_id"} & set(event.payload or {}):
                continue
            yield _item(
                "clinical_event",
                event.id,
                **_dated(event.event_date, event.created_at),
                system=event.source_system,
                title=event.title,
                summary=event.summary or None,
                status=event.validation_status,
            )

    def _checks(self, patient_id: int) -> Iterator[Item]:
        check = PrescriptionAuditModel
        # O resto da checagem é um JSON grande, que a linha do tempo não mostra.
        shown = [load_only(check.checked_at, check.medication_name, check.status, check.user_id),
                 joinedload(check.author)]  # fmt: skip
        for check in self._of(PrescriptionAuditModel, patient_id, options=shown):
            yield _item(
                "prescription_check",
                check.id,
                check.checked_at,
                title=check.medication_name,
                status=check.status,
                author=check.user_name,
            )

    def _protocols(self, patient_id: int) -> Iterator[Item]:
        for run in self._of(EmergencyProtocolRunModel, patient_id):
            yield _item(
                "protocol",
                run.id,
                run.created_at,
                title=run.protocol_title,
                status=run.status,
            )
