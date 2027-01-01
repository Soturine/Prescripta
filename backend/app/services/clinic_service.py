"""Agenda clínica: disponibilidade, reserva sem sobreposição e passagem ao atendimento.

Toda leitura parte da instituição do usuário; id de outra instituição responde como inexistente.
"""

from __future__ import annotations

import hashlib
import secrets
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from statistics import median
from typing import Any, TypeVar

from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.clinic_models import (
    ClinicAppointmentEventModel,
    ClinicAppointmentModel,
    ClinicAvailabilityModel,
    ClinicBlockModel,
    ClinicBookingInviteModel,
    ClinicEncounterModel,
    ClinicIdempotencyModel,
    ClinicLocationModel,
    ClinicReminderModel,
    ClinicResourceModel,
    ClinicServiceModel,
    ClinicWaitlistModel,
)
from app.database.models import (
    CareEpisodeAssignmentModel,
    CareTeamMembershipModel,
    InstitutionModel,
    PatientModel,
    UserModel,
)
from app.database.tenancy import act_for_institution, declare
from app.database.text_search import mentions
from app.domain.clinic import (
    RELEASED,
    RESCHEDULABLE,
    AppointmentAction,
    AppointmentStatus,
    ClinicError,
    Interval,
    SlotConflictError,
    WeeklyWindow,
    free_slots,
    next_status,
    overlaps,
    windows_on,
    zone,
)
from app.domain.instant import as_utc
from app.domain.messaging import MessageKind
from app.domain.organization import Access, Limit, Module
from app.domain.user import Capability
from app.schemas.clinic_schema import (
    AppointmentCreate,
    AppointmentReschedule,
    AppointmentTransition,
    AvailabilityCreate,
    BlockCreate,
    EncounterFinish,
    InviteCreate,
    LocationCreate,
    PatientRegistration,
    ResourceCreate,
    ServiceCreate,
    WaitlistCreate,
)
from app.services.audit_service import AuditService
from app.services.clinical_access_service import FOLLOW_UP_TEAM
from app.services.message_outbox import MessageOutbox
from app.services.normalizer import normalize_text
from app.services.organization_service import OrganizationService, access_to, modules_of

SCHEDULE_CAPABILITIES = (
    Capability.SCHEDULE_READ_OWN,
    Capability.SCHEDULE_READ_UNIT,
    Capability.SCHEDULE_MANAGE,
    Capability.SCHEDULE_CONFIGURE,
)
MAX_RANGE_DAYS = 62
MAX_SLOTS = 400
REMINDER_LEAD = timedelta(hours=24)
# Acesso clínico aberto pelo atendimento: só o necessário, só para quem atende, por tempo curto.
ENCOUNTER_ACCESS = timedelta(hours=12)
ENCOUNTER_CAPABILITIES = frozenset(
    {
        "patient.read",
        "patient.write",
        "prescription.check",
        "report.read",
        "report.create",
        "patient_guidance.create",
    }
)

Owned = TypeVar(
    "Owned",
    ClinicLocationModel,
    ClinicServiceModel,
    ClinicResourceModel,
    ClinicAppointmentModel,
    ClinicWaitlistModel,
    ClinicEncounterModel,
    ClinicAvailabilityModel,
    ClinicBlockModel,
    PatientModel,
)


class ClinicNotFoundError(LookupError):
    """Inexistente ou de outra instituição; a resposta não diferencia os dois casos."""


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class ClinicService:
    def __init__(self, db: Session, user: UserModel | None, institution_id: str) -> None:
        self.db = db
        self.user = user
        self.institution_id = institution_id

    # Cadastro -----------------------------------------------------------------------------

    def setup(self) -> dict[str, Any]:
        today = datetime.now(UTC).date() - timedelta(days=1)
        return {
            "locations": self._active(ClinicLocationModel),
            "services": self._active(ClinicServiceModel),
            "resources": self._active(ClinicResourceModel),
            "practitioners": [
                user
                for user in self.db.scalars(
                    select(UserModel)
                    .where(
                        UserModel.institution_id == self.institution_id,
                        UserModel.is_active.is_(True),
                    )
                    .order_by(UserModel.name)
                )
                if Capability.ENCOUNTER_CONDUCT in (user.capabilities or [])
            ],
            "availabilities": list(
                self.db.scalars(
                    select(ClinicAvailabilityModel)
                    .where(
                        ClinicAvailabilityModel.institution_id == self.institution_id,
                        or_(
                            ClinicAvailabilityModel.valid_until.is_(None),
                            ClinicAvailabilityModel.valid_until >= today,
                        ),
                    )
                    .order_by(ClinicAvailabilityModel.weekday, ClinicAvailabilityModel.start_time)
                )
            ),
            "blocks": list(
                self.db.scalars(
                    select(ClinicBlockModel)
                    .where(
                        ClinicBlockModel.institution_id == self.institution_id,
                        ClinicBlockModel.ends_at >= datetime.now(UTC) - timedelta(days=1),
                    )
                    .order_by(ClinicBlockModel.starts_at)
                    .limit(200)
                )
            ),
        }

    def create_location(self, payload: LocationCreate) -> ClinicLocationModel:
        organization = self.db.get_one(InstitutionModel, self.institution_id)
        timezone = payload.timezone or organization.timezone
        zone(timezone)
        return self._add_named(
            ClinicLocationModel(name=payload.name, timezone=timezone), "clinic_location"
        )

    def create_service(self, payload: ServiceCreate) -> ClinicServiceModel:
        return self._add_named(ClinicServiceModel(**payload.model_dump()), "clinic_service")

    def offer_in_portal(self, service_id: int, offered: bool) -> ClinicServiceModel:
        service = self._owned(ClinicServiceModel, service_id)
        service.portal_bookable = offered
        self._audit(
            "clinic.service.portal_changed", "clinic_service", service.id, {"offered": offered}
        )
        return service

    def create_resource(self, payload: ResourceCreate) -> ClinicResourceModel:
        self._owned(ClinicLocationModel, payload.location_id)
        return self._add_named(ClinicResourceModel(**payload.model_dump()), "clinic_resource")

    def deactivate(
        self,
        model: type[ClinicLocationModel] | type[ClinicServiceModel] | type[ClinicResourceModel],
        record_id: int,
    ) -> None:
        record = self._owned(model, record_id)
        record.active = False
        self._audit("clinic.setup.deactivated", model.__tablename__, record_id)

    def create_availability(self, payload: AvailabilityCreate) -> ClinicAvailabilityModel:
        self._owned(ClinicLocationModel, payload.location_id)
        self._practitioner(payload.practitioner_id)
        record = ClinicAvailabilityModel(
            institution_id=self.institution_id, **payload.model_dump()
        )
        self.db.add(record)
        self.db.flush()
        self._audit("clinic.availability.created", "clinic_availability", record.id)
        return record

    def remove_availability(self, record_id: int) -> None:
        self.db.delete(self._owned(ClinicAvailabilityModel, record_id))
        self._audit("clinic.availability.removed", "clinic_availability", record_id)

    def create_block(self, payload: BlockCreate) -> tuple[ClinicBlockModel, int]:
        """Bloquear não cancela reservas: devolve quantas precisam ser tratadas por alguém."""

        if payload.location_id is not None:
            self._owned(ClinicLocationModel, payload.location_id)
        if payload.practitioner_id is not None:
            self._practitioner(payload.practitioner_id)
        values = payload.model_dump()
        values["starts_at"], values["ends_at"] = as_utc(payload.starts_at), as_utc(payload.ends_at)
        record = ClinicBlockModel(
            institution_id=self.institution_id, created_by_user_id=self._actor_id(), **values
        )
        self.db.add(record)
        self.db.flush()
        statement = self.occupying(record.starts_at, record.ends_at)
        if record.location_id is not None:
            statement = statement.where(ClinicAppointmentModel.location_id == record.location_id)
        if record.practitioner_id is not None:
            statement = statement.where(
                ClinicAppointmentModel.practitioner_id == record.practitioner_id
            )
        affected = len(list(self.db.scalars(statement)))
        self._audit(
            "clinic.block.created", "clinic_block", record.id, {"affected_appointments": affected}
        )
        return record, affected

    def remove_block(self, record_id: int) -> None:
        self.db.delete(self._owned(ClinicBlockModel, record_id))
        self._audit("clinic.block.removed", "clinic_block", record_id)

    def directory(self, query: str) -> list[PatientModel]:
        found = list(
            self.db.scalars(
                select(PatientModel)
                .where(
                    PatientModel.institution_id == self.institution_id,
                    mentions(PatientModel.name, query),
                )
                .order_by(PatientModel.name)
                .limit(20)
            )
        )
        # O termo buscado é nome de pessoa e fica fora da auditoria.
        self._audit("clinic.directory.searched", "patient_directory", None, {"count": len(found)})
        return found

    def register_patient(self, payload: PatientRegistration) -> PatientModel:
        """Cadastro administrativo: identifica a pessoa e não dá acesso clínico a quem cadastrou."""

        # Dois envios do mesmo formulário entram em fila e o segundo encontra o primeiro.
        self.db.execute(
            select(InstitutionModel.id)
            .where(InstitutionModel.id == self.institution_id)
            .with_for_update()
        )
        known = self.db.scalars(
            select(PatientModel.name).where(
                PatientModel.institution_id == self.institution_id,
                PatientModel.birth_date == payload.birth_date,
            )
        )
        if normalize_text(payload.name) in map(normalize_text, known):
            raise SlotConflictError(
                "duplicate_patient", "Já existe alguém com este nome e esta data de nascimento."
            )
        OrganizationService(self.db, self.institution_id).reserve(Limit.PATIENTS)
        patient = PatientModel(
            institution_id=self.institution_id,
            created_by_user_id=self._actor_id(),
            **payload.model_dump(),
        )
        self.db.add(patient)
        self.db.flush()
        self._audit("clinic.patient.registered", "patient", patient.id)
        return patient

    # Horários -----------------------------------------------------------------------------

    def slots(
        self,
        *,
        service_id: int,
        location_id: int,
        practitioner_id: int | None,
        date_from: date,
        days: int,
    ) -> list[dict[str, Any]]:
        service = self._owned(ClinicServiceModel, service_id)
        location = self._owned(ClinicLocationModel, location_id)
        tz = zone(location.timezone)
        practitioners = (
            [self._practitioner(practitioner_id)]
            if practitioner_id is not None
            else self.setup()["practitioners"]
        )
        result: list[dict[str, Any]] = []
        for practitioner in practitioners:
            windows = self._windows(practitioner.id, location.id)
            intervals = [
                interval
                for offset in range(days)
                for interval in windows_on(date_from + timedelta(days=offset), windows, tz)
            ]
            if not intervals:
                continue
            busy = self._busy(
                practitioner.id, location.id, intervals[0][0], intervals[-1][1]
            )
            for start, end in free_slots(
                intervals,
                busy,
                duration=timedelta(minutes=service.duration_minutes),
                buffer=timedelta(minutes=service.buffer_minutes),
                not_before=datetime.now(UTC),
            ):
                result.append({"starts_at": start, "ends_at": end, "practitioner": practitioner})
                if len(result) >= MAX_SLOTS * len(practitioners):
                    break
        return sorted(result, key=lambda item: (item["starts_at"], item["practitioner"].name))[
            :MAX_SLOTS
        ]

    def appointments(
        self,
        *,
        starts_from: datetime,
        starts_until: datetime,
        practitioner_id: int | None = None,
        location_id: int | None = None,
        service_id: int | None = None,
        status: str | None = None,
    ) -> list[ClinicAppointmentModel]:
        begin, end = as_utc(starts_from), as_utc(starts_until)
        if not begin < end <= begin + timedelta(days=MAX_RANGE_DAYS):
            raise ClinicError("invalid_range", f"Escolha um período de até {MAX_RANGE_DAYS} dias.")
        statement = select(ClinicAppointmentModel).where(
            ClinicAppointmentModel.institution_id == self.institution_id,
            ClinicAppointmentModel.starts_at >= begin,
            ClinicAppointmentModel.starts_at < end,
        )
        if not self._can(Capability.SCHEDULE_READ_UNIT):
            statement = statement.where(ClinicAppointmentModel.practitioner_id == self._actor_id())
        for column, value in (
            (ClinicAppointmentModel.practitioner_id, practitioner_id),
            (ClinicAppointmentModel.location_id, location_id),
            (ClinicAppointmentModel.service_id, service_id),
            (ClinicAppointmentModel.status, status),
        ):
            if value is not None:
                statement = statement.where(column == value)
        return list(
            self.db.scalars(
                statement.order_by(ClinicAppointmentModel.starts_at, ClinicAppointmentModel.id)
            )
        )

    def requested(self) -> list[ClinicAppointmentModel]:
        """Tudo o que ainda espera resposta, em qualquer unidade e data."""

        return list(
            self.db.scalars(
                select(ClinicAppointmentModel)
                .where(
                    ClinicAppointmentModel.institution_id == self.institution_id,
                    ClinicAppointmentModel.status == AppointmentStatus.REQUESTED.value,
                    ClinicAppointmentModel.starts_at > datetime.now(UTC),
                )
                .order_by(ClinicAppointmentModel.starts_at, ClinicAppointmentModel.id)
                .limit(200)
            )
        )

    def events(self, appointment_id: int) -> list[ClinicAppointmentEventModel]:
        self.appointment(appointment_id)
        return list(
            self.db.scalars(
                select(ClinicAppointmentEventModel)
                .where(ClinicAppointmentEventModel.appointment_id == appointment_id)
                .order_by(ClinicAppointmentEventModel.id)
            )
        )

    def appointment(self, appointment_id: int, *, lock: bool = False) -> ClinicAppointmentModel:
        statement = select(ClinicAppointmentModel).where(
            ClinicAppointmentModel.id == appointment_id,
            ClinicAppointmentModel.institution_id == self.institution_id,
        )
        if lock:
            statement = statement.with_for_update(
                of=ClinicAppointmentModel
            ).execution_options(populate_existing=True)
        record = self.db.scalar(statement)
        if record is None or not (
            self._can(Capability.SCHEDULE_READ_UNIT) or record.practitioner_id == self._actor_id()
        ):
            raise ClinicNotFoundError("Agendamento não encontrado.")
        return record

    # Reserva ------------------------------------------------------------------------------

    def book(
        self, payload: AppointmentCreate, idempotency_key: str | None = None
    ) -> ClinicAppointmentModel:
        patient = self._owned(PatientModel, payload.patient_id)
        practitioner = self._practitioner(payload.practitioner_id)
        self._serialize(practitioner.id, patient.id)
        fingerprint, previous = self.replay(idempotency_key, payload)
        if previous is not None:
            return previous

        service, location = self._bookable(payload.service_id, payload.location_id)
        self._room(payload.resource_id, location)
        waiting = None
        if payload.waitlist_id:
            waiting = self._owned(ClinicWaitlistModel, payload.waitlist_id)
            self.db.refresh(waiting, with_for_update={"of": ClinicWaitlistModel})
            if waiting.patient_id != patient.id or waiting.status != "waiting":
                raise SlotConflictError(
                    "waitlist_closed", "Este pedido de espera já foi encerrado."
                )

        record = self._reserve(
            ClinicAppointmentModel(
                institution_id=self.institution_id,
                patient_id=patient.id,
                practitioner_id=practitioner.id,
                location_id=location.id,
                service_id=service.id,
                resource_id=payload.resource_id,
                status=AppointmentStatus.SCHEDULED.value,
                reminder_opt_in=payload.reminder_opt_in,
                created_by_user_id=self._actor_id(),
            ),
            service,
            location,
            as_utc(payload.starts_at),
            fit_in=payload.fit_in,
        )
        self._event(record, "create", None, reason="fit_in" if payload.fit_in else None)
        self._plan_reminder(record)
        if waiting:
            waiting.status, waiting.appointment_id = "booked", record.id
            waiting.closed_at = datetime.now(UTC)
        self.remember(idempotency_key, fingerprint, record)
        self.db.flush()
        return record

    def replay(
        self, key: str | None, payload: BaseModel, kind: str = ""
    ) -> tuple[str, ClinicAppointmentModel | None]:
        """Pedido repetido responde antes de qualquer regra: o primeiro já mudou o estado."""

        fingerprint = _digest(kind + payload.model_dump_json())
        if not key:
            return fingerprint, None
        previous = self.db.scalar(
            select(ClinicIdempotencyModel).where(
                ClinicIdempotencyModel.user_id == self._actor_id(),
                ClinicIdempotencyModel.idempotency_key == key,
            )
        )
        if previous is None:
            return fingerprint, None
        if previous.request_sha256 != fingerprint:
            raise SlotConflictError(
                "idempotency_key_reused", "Esta chave já foi usada em outro pedido."
            )
        return fingerprint, self.appointment(previous.appointment_id)

    def remember(
        self, key: str | None, fingerprint: str, record: ClinicAppointmentModel
    ) -> None:
        if key:
            self.db.add(
                ClinicIdempotencyModel(
                    user_id=self._actor_id(),
                    idempotency_key=key,
                    request_sha256=fingerprint,
                    appointment_id=record.id,
                )
            )

    def transition(
        self, appointment_id: int, payload: AppointmentTransition
    ) -> ClinicAppointmentModel:
        record = self._current(appointment_id, payload.expected_version)
        previous, now = record.status, datetime.now(UTC)
        target = next_status(previous, payload.action)
        if payload.action == AppointmentAction.CANCEL and payload.reason_code is None:
            raise ClinicError("reason_required", "Informe o motivo administrativo.")
        if payload.action == AppointmentAction.NO_SHOW and now < as_utc(record.starts_at):
            raise ClinicError("too_early", "A falta só pode ser registrada depois do horário.")
        if payload.action == AppointmentAction.CHECK_IN:
            tz = zone(record.location.timezone)
            if as_utc(record.starts_at).astimezone(tz).date() != now.astimezone(tz).date():
                raise ClinicError("wrong_day", "O check-in vale apenas no dia do agendamento.")
        record.status = target
        record.version += 1
        if target in RELEASED:
            self._drop_reminders(record.id)
        if payload.action == AppointmentAction.APPROVE:
            self._plan_reminder(record)
        self._event(record, payload.action, previous, reason=payload.reason_code)
        if payload.action in {AppointmentAction.APPROVE, AppointmentAction.CANCEL}:
            self._tell(record)
        self.db.flush()
        return record

    def reschedule(
        self, appointment_id: int, payload: AppointmentReschedule
    ) -> ClinicAppointmentModel:
        """Troca o horário na mesma transação: se o novo falhar, o antigo continua reservado."""

        known = self.appointment(appointment_id)
        practitioner = self._practitioner(payload.practitioner_id or known.practitioner_id)
        self._serialize(practitioner.id, known.patient_id, known.practitioner_id)
        record = self._current(appointment_id, payload.expected_version)
        if record.status not in RESCHEDULABLE:
            raise SlotConflictError(
                "invalid_transition", "Este agendamento não pode mais ser remarcado."
            )
        details = {
            "previous_starts_at": as_utc(record.starts_at).isoformat(),
            "previous_practitioner_id": record.practitioner_id,
        }
        with self.db.no_autoflush:
            record.practitioner_id = practitioner.id
            self._reserve(
                record,
                record.service,
                record.location,
                as_utc(payload.starts_at),
                fit_in=payload.fit_in,
            )
        record.series_detached = record.series_id is not None
        self.moved(record, payload.reason_code, details)
        self._tell(record)
        self.db.flush()
        self.db.refresh(record)
        return record

    def moved(
        self, record: ClinicAppointmentModel, reason: str, details: dict[str, Any]
    ) -> None:
        previous = record.status
        # O novo horário ainda não foi confirmado por ninguém.
        if previous == AppointmentStatus.CONFIRMED:
            record.status = AppointmentStatus.SCHEDULED.value
        record.version += 1
        self._event(record, "reschedule", previous, reason=reason, details=details)
        self._drop_reminders(record.id)
        self._plan_reminder(record)

    # Atendimento --------------------------------------------------------------------------

    def start_encounter(self, appointment_id: int, expected_version: int) -> ClinicAppointmentModel:
        record = self._current(appointment_id, expected_version)
        if record.practitioner_id != self._actor_id():
            raise ClinicNotFoundError("Agendamento não encontrado.")
        if record.status != AppointmentStatus.CHECKED_IN:
            raise SlotConflictError(
                "invalid_transition", "Registre a chegada antes de abrir o atendimento."
            )
        now = datetime.now(UTC)
        encounter = ClinicEncounterModel(
            institution_id=self.institution_id,
            appointment_id=record.id,
            patient_id=record.patient_id,
            practitioner_id=record.practitioner_id,
            started_at=now,
        )
        record.encounter = encounter
        record.status = AppointmentStatus.IN_PROGRESS.value
        record.version += 1
        self.db.flush()
        self.db.add(
            CareEpisodeAssignmentModel(
                episode_id=f"encounter:{encounter.id}",
                patient_id=record.patient_id,
                user_id=self._actor_id(),
                institution_id=self.institution_id,
                capabilities=sorted(ENCOUNTER_CAPABILITIES & set(self.user.capabilities or [])),
                purpose="treatment",
                starts_at=now,
                expires_at=now + ENCOUNTER_ACCESS,
                granted_by_user_id=self._actor_id(),
            )
        )
        self._event(record, "start_encounter", AppointmentStatus.CHECKED_IN.value)
        self.db.flush()
        return record

    def finish_encounter(
        self, encounter_id: int, payload: EncounterFinish
    ) -> ClinicAppointmentModel:
        encounter = self._owned(ClinicEncounterModel, encounter_id)
        if encounter.practitioner_id != self._actor_id():
            raise ClinicNotFoundError("Atendimento não encontrado.")
        record = self.appointment(encounter.appointment_id, lock=True)
        if record.status != AppointmentStatus.IN_PROGRESS:
            raise SlotConflictError("invalid_transition", "Este atendimento já foi finalizado.")
        now = datetime.now(UTC)
        encounter.finished_at, encounter.follow_up_days = now, payload.follow_up_days
        record.status = AppointmentStatus.COMPLETED.value
        record.version += 1
        assignment = self.db.scalar(
            select(CareEpisodeAssignmentModel).where(
                CareEpisodeAssignmentModel.episode_id == f"encounter:{encounter.id}"
            )
        )
        revoked = assignment is not None and assignment.revoked_at is not None
        if assignment is not None and not revoked:
            assignment.revoked_at = now
        if payload.keep_access_days:
            if assignment is None or revoked:
                raise SlotConflictError(
                    "access_revoked", "Seu acesso a este paciente foi encerrado pela administração."
                )
            self._keep_following(encounter, now + timedelta(days=payload.keep_access_days), now)
        self._event(record, "finish_encounter", AppointmentStatus.IN_PROGRESS.value)
        self.db.flush()
        return record

    def _keep_following(
        self, encounter: ClinicEncounterModel, until: datetime, now: datetime
    ) -> None:
        """Quem atendeu continua com acesso por um prazo que escolheu e que a administração vê."""

        membership = self.db.scalar(
            select(CareTeamMembershipModel).where(
                CareTeamMembershipModel.patient_id == encounter.patient_id,
                CareTeamMembershipModel.user_id == self._actor_id(),
                CareTeamMembershipModel.team_code == FOLLOW_UP_TEAM,
            )
        )
        if membership is None:
            membership = CareTeamMembershipModel(
                patient_id=encounter.patient_id,
                user_id=self._actor_id(),
                institution_id=self.institution_id,
                team_code=FOLLOW_UP_TEAM,
                care_role=FOLLOW_UP_TEAM,
                purpose="treatment",
            )
            self.db.add(membership)
        elif membership.revoked_at is None and membership.expires_at:
            until = max(until, as_utc(membership.expires_at))
        membership.capabilities = sorted(
            ENCOUNTER_CAPABILITIES & set(self.user.capabilities or [])
        )
        membership.starts_at, membership.expires_at = now, until
        membership.revoked_at, membership.granted_by_user_id = None, self._actor_id()
        self.db.flush()
        AuditService(self.db).record_action(
            user=self.user,
            action="care_team.assign",
            resource_type="care_team_membership",
            resource_id=str(membership.id),
            details={
                "source": "encounter",
                "encounter_id": encounter.id,
                "expires_at": until.isoformat(),
                "capabilities": membership.capabilities,
            },
        )

    # Espera -------------------------------------------------------------------------------

    def waitlist(self) -> list[ClinicWaitlistModel]:
        return list(
            self.db.scalars(
                select(ClinicWaitlistModel)
                .where(
                    ClinicWaitlistModel.institution_id == self.institution_id,
                    ClinicWaitlistModel.status == "waiting",
                )
                .order_by(ClinicWaitlistModel.created_at, ClinicWaitlistModel.id)
                .limit(200)
            )
        )

    def join_waitlist(self, payload: WaitlistCreate) -> ClinicWaitlistModel:
        self._owned(PatientModel, payload.patient_id)
        self._owned(ClinicServiceModel, payload.service_id)
        self._owned(ClinicLocationModel, payload.location_id)
        if payload.practitioner_id is not None:
            self._practitioner(payload.practitioner_id)
        self._serialize(None, payload.patient_id)
        duplicate = self.db.scalar(
            select(ClinicWaitlistModel.id).where(
                ClinicWaitlistModel.institution_id == self.institution_id,
                ClinicWaitlistModel.patient_id == payload.patient_id,
                ClinicWaitlistModel.service_id == payload.service_id,
                ClinicWaitlistModel.status == "waiting",
            )
        )
        if duplicate:
            raise SlotConflictError("already_waiting", "A pessoa já espera por este serviço.")
        record = ClinicWaitlistModel(
            institution_id=self.institution_id,
            created_by_user_id=self._actor_id(),
            **payload.model_dump(),
        )
        self.db.add(record)
        self.db.flush()
        self._audit("clinic.waitlist.joined", "clinic_waitlist", record.id)
        return record

    def leave_waitlist(self, record_id: int) -> None:
        record = self._owned(ClinicWaitlistModel, record_id)
        self.db.refresh(record, with_for_update={"of": ClinicWaitlistModel})
        if record.status != "waiting":
            raise SlotConflictError("waitlist_closed", "Este pedido de espera já foi encerrado.")
        record.status, record.closed_at = "removed", datetime.now(UTC)
        self._audit("clinic.waitlist.removed", "clinic_waitlist", record_id)

    # Indicadores --------------------------------------------------------------------------

    def metrics(self, *, location_id: int, date_from: date, date_to: date) -> dict[str, Any]:
        location = self._owned(ClinicLocationModel, location_id)
        days = (date_to - date_from).days + 1
        if not 1 <= days <= MAX_RANGE_DAYS:
            raise ClinicError("invalid_range", f"Escolha um período de até {MAX_RANGE_DAYS} dias.")
        tz = zone(location.timezone)
        begin = datetime.combine(date_from, time.min, tzinfo=tz).astimezone(UTC)
        end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC)
        records = list(
            self.db.execute(
                select(
                    ClinicAppointmentModel.id,
                    ClinicAppointmentModel.status,
                    ClinicAppointmentModel.starts_at,
                    ClinicAppointmentModel.ends_at,
                ).where(
                    ClinicAppointmentModel.institution_id == self.institution_id,
                    ClinicAppointmentModel.location_id == location.id,
                    ClinicAppointmentModel.starts_at >= begin,
                    ClinicAppointmentModel.starts_at < end,
                )
            )
        )
        by_status = Counter(record.status for record in records)
        attended = sum(by_status[item] for item in ("checked_in", "in_progress", "completed"))
        missed = by_status["no_show"]
        offered = 0.0
        for practitioner in self.setup()["practitioners"]:
            windows = self._windows(practitioner.id, location.id)
            blocks = self._blocks(practitioner.id, location.id, begin, end)
            for offset in range(days):
                for window in windows_on(date_from + timedelta(days=offset), windows, tz):
                    offered += self._uncovered_minutes(window, blocks)
        booked = sum(
            (record.ends_at - record.starts_at).total_seconds() / 60
            for record in records
            if record.status not in RELEASED and record.status != AppointmentStatus.REQUESTED
        )
        waits = self._waits([record.id for record in records])
        return {
            "timezone": location.timezone,
            "date_from": date_from,
            "date_to": date_to,
            "by_status": {status.value: by_status[status.value] for status in AppointmentStatus},
            "offered_minutes": round(offered),
            "booked_minutes": round(booked),
            "occupancy_rate": round(booked / offered, 4) if offered else None,
            "attended_or_missed": attended + missed,
            "no_show_rate": round(missed / (attended + missed), 4) if attended + missed else None,
            "waited_count": len(waits),
            "median_wait_minutes": round(median(waits), 1) if waits else None,
        }

    # Solicitação pelo paciente --------------------------------------------------------------

    def invite(self, payload: InviteCreate) -> tuple[str, datetime]:
        self._owned(PatientModel, payload.patient_id)
        self._owned(ClinicServiceModel, payload.service_id)
        self._owned(ClinicLocationModel, payload.location_id)
        self._practitioner(payload.practitioner_id)
        token = secrets.token_urlsafe(32)
        expires_at = datetime.now(UTC) + timedelta(hours=payload.valid_hours)
        record = ClinicBookingInviteModel(
            institution_id=self.institution_id,
            token_sha256=_digest(token),
            expires_at=expires_at,
            created_by_user_id=self._actor_id(),
            **payload.model_dump(exclude={"valid_hours"}),
        )
        self.db.add(record)
        self.db.flush()
        self._audit("clinic.invite.created", "clinic_booking_invite", record.id)
        return token, expires_at

    @classmethod
    def from_invite(
        cls, db: Session, token: str, *, lock: bool = False
    ) -> tuple[ClinicService, ClinicBookingInviteModel]:
        declare(db, token_sha256=_digest(token))
        statement = select(ClinicBookingInviteModel).where(
            ClinicBookingInviteModel.token_sha256 == _digest(token)
        )
        invite = db.scalar(statement.with_for_update() if lock else statement)
        if (
            invite is None
            or invite.appointment_id is not None
            or as_utc(invite.expires_at) <= datetime.now(UTC)
        ):
            raise ClinicNotFoundError("Convite inválido ou expirado.")
        act_for_institution(db, invite.institution_id)
        institution = OrganizationService(db, invite.institution_id).get()
        if access_to(institution) is not Access.FULL or Module.SCHEDULING not in modules_of(
            institution
        ):
            raise ClinicNotFoundError("Convite inválido ou expirado.")
        return cls(db, None, invite.institution_id), invite

    def invite_slots(self, invite: ClinicBookingInviteModel, date_from: date) -> dict[str, Any]:
        _service, location = self._bookable(invite.service_id, invite.location_id)
        slots = self.slots(
            service_id=invite.service_id,
            location_id=invite.location_id,
            practitioner_id=invite.practitioner_id,
            date_from=date_from,
            days=7,
        )
        return {
            "timezone": location.timezone,
            "location_name": location.name,
            "slots": [slot["starts_at"] for slot in slots],
        }

    def request_from_invite(
        self, invite: ClinicBookingInviteModel, starts_at: datetime
    ) -> ClinicAppointmentModel:
        record = self.request(
            patient_id=invite.patient_id,
            service_id=invite.service_id,
            location_id=invite.location_id,
            practitioner_id=invite.practitioner_id,
            starts_at=starts_at,
            origin="patient_request",
        )
        invite.appointment_id = record.id
        self.db.flush()
        return record

    def request(
        self,
        *,
        patient_id: int,
        service_id: int,
        location_id: int,
        practitioner_id: int,
        starts_at: datetime,
        origin: str,
    ) -> ClinicAppointmentModel:
        """Pedido de quem é atendido: segura o horário até a clínica responder."""

        service, location = self._bookable(service_id, location_id)
        self._practitioner(practitioner_id)
        self._serialize(practitioner_id, patient_id)
        record = self._reserve(
            ClinicAppointmentModel(
                institution_id=self.institution_id,
                patient_id=patient_id,
                practitioner_id=practitioner_id,
                location_id=location.id,
                service_id=service.id,
                status=AppointmentStatus.REQUESTED.value,
                origin=origin,
            ),
            service,
            location,
            as_utc(starts_at),
            fit_in=False,
        )
        self._event(record, "request", None)
        self.db.flush()
        return record

    # Lembretes ----------------------------------------------------------------------------

    def dispatch_reminders(self, checkpoint: Callable[[], None]) -> dict[str, int]:
        return MessageOutbox(self.db, self.institution_id, self.user).dispatch(checkpoint)

    def _tell(self, record: ClinicAppointmentModel) -> None:
        """Avisa quem usa o portal, quando a mudança veio da clínica."""

        if self.user is not None and as_utc(record.starts_at) > datetime.now(UTC):
            self.db.flush()
            MessageOutbox(self.db, self.institution_id).notify(
                MessageKind.APPOINTMENT_CHANGED,
                record.patient_id,
                f"{record.id}:{record.version}",
                appointment=record,
            )

    # Apoio --------------------------------------------------------------------------------

    def _reserve(
        self,
        record: ClinicAppointmentModel,
        service: ClinicServiceModel,
        location: ClinicLocationModel,
        starts_at: datetime,
        *,
        fit_in: bool,
    ) -> ClinicAppointmentModel:
        ends_at, occupied_until = self._check_slot(
            record, service, location, starts_at, fit_in=fit_in
        )
        record.starts_at, record.ends_at = starts_at, ends_at
        record.occupied_until = occupied_until
        try:
            with self.db.begin_nested():
                self.db.add(record)
                self.db.flush()
        except IntegrityError as exc:
            raise SlotConflictError("slot_taken", "Este horário acabou de ser ocupado.") from exc
        return record

    def _check_slot(
        self,
        record: ClinicAppointmentModel,
        service: ClinicServiceModel,
        location: ClinicLocationModel,
        starts_at: datetime,
        *,
        fit_in: bool,
    ) -> Interval:
        """Fim do atendimento e do intervalo, se a pessoa, a sala e o profissional estão livres."""

        ends_at = starts_at + timedelta(minutes=service.duration_minutes)
        occupied_until = ends_at + timedelta(minutes=service.buffer_minutes)
        if starts_at < datetime.now(UTC):
            raise ClinicError("in_the_past", "Escolha um horário futuro.")
        if not fit_in:
            self._require_available(record.practitioner_id, location, (starts_at, ends_at))
        for other in self.db.scalars(self.occupying(starts_at, occupied_until)):
            if other.id == record.id:
                continue
            if other.practitioner_id == record.practitioner_id:
                raise SlotConflictError("practitioner_busy", "Este horário acabou de ser ocupado.")
            if other.patient_id == record.patient_id:
                raise SlotConflictError(
                    "patient_busy", "A pessoa já tem outro compromisso neste horário."
                )
            if record.resource_id is not None and other.resource_id == record.resource_id:
                raise SlotConflictError("resource_busy", "A sala já está reservada neste horário.")
        return ends_at, occupied_until

    def _room(self, resource_id: int | None, location: ClinicLocationModel) -> None:
        if resource_id is None:
            return
        resource = self._owned(ClinicResourceModel, resource_id)
        if resource.location_id != location.id or not resource.active:
            raise ClinicError("resource_mismatch", "A sala não pertence a esta unidade.")

    def _bookable(
        self, service_id: int, location_id: int
    ) -> tuple[ClinicServiceModel, ClinicLocationModel]:
        service = self._owned(ClinicServiceModel, service_id)
        location = self._owned(ClinicLocationModel, location_id)
        if not (service.active and location.active):
            raise ClinicError("inactive", "Serviço ou unidade fora de uso.")
        return service, location

    def _require_available(
        self, practitioner_id: int, location: ClinicLocationModel, interval: Interval
    ) -> None:
        tz = zone(location.timezone)
        day = interval[0].astimezone(tz).date()
        inside = any(
            start <= interval[0] and interval[1] <= end
            for start, end in windows_on(day, self._windows(practitioner_id, location.id), tz)
        )
        blocked = any(
            overlaps(interval, block)
            for block in self._blocks(practitioner_id, location.id, *interval)
        )
        if blocked:
            raise ClinicError("blocked", "Há feriado, férias ou bloqueio neste horário.")
        if not inside:
            raise ClinicError(
                "outside_availability", "O profissional não atende nesta unidade neste horário."
            )

    def _windows(self, practitioner_id: int, location_id: int) -> list[WeeklyWindow]:
        return [
            WeeklyWindow(
                item.weekday, item.start_time, item.end_time, item.valid_from, item.valid_until
            )
            for item in self.db.scalars(
                select(ClinicAvailabilityModel).where(
                    ClinicAvailabilityModel.institution_id == self.institution_id,
                    ClinicAvailabilityModel.practitioner_id == practitioner_id,
                    ClinicAvailabilityModel.location_id == location_id,
                )
            )
        ]

    def _blocks(
        self, practitioner_id: int, location_id: int, begin: datetime, end: datetime
    ) -> list[Interval]:
        return [
            (as_utc(item.starts_at), as_utc(item.ends_at))
            for item in self.db.scalars(
                select(ClinicBlockModel).where(
                    ClinicBlockModel.institution_id == self.institution_id,
                    ClinicBlockModel.starts_at < end,
                    ClinicBlockModel.ends_at > begin,
                    or_(
                        ClinicBlockModel.location_id.is_(None),
                        ClinicBlockModel.location_id == location_id,
                    ),
                    or_(
                        ClinicBlockModel.practitioner_id.is_(None),
                        ClinicBlockModel.practitioner_id == practitioner_id,
                    ),
                )
            )
        ]

    def _busy(
        self, practitioner_id: int, location_id: int, begin: datetime, end: datetime
    ) -> list[Interval]:
        booked = self.db.execute(
            select(ClinicAppointmentModel.starts_at, ClinicAppointmentModel.occupied_until).where(
                ClinicAppointmentModel.institution_id == self.institution_id,
                ClinicAppointmentModel.practitioner_id == practitioner_id,
                ClinicAppointmentModel.status.not_in(RELEASED),
                ClinicAppointmentModel.starts_at < end + timedelta(hours=10),
                ClinicAppointmentModel.occupied_until > begin,
            )
        )
        return [
            *((as_utc(start), as_utc(until)) for start, until in booked),
            *self._blocks(practitioner_id, location_id, begin, end),
        ]

    def occupying(self, begin: datetime, end: datetime):
        return select(ClinicAppointmentModel).where(
            ClinicAppointmentModel.institution_id == self.institution_id,
            ClinicAppointmentModel.status.not_in(RELEASED),
            ClinicAppointmentModel.starts_at < end,
            ClinicAppointmentModel.occupied_until > begin,
        )

    @staticmethod
    def _uncovered_minutes(window: Interval, blocks: list[Interval]) -> float:
        cursor, total = window[0], 0.0
        for start, end in sorted(blocks):
            if end <= cursor or start >= window[1]:
                continue
            total += max((start - cursor).total_seconds(), 0) / 60
            cursor = max(cursor, end)
        return total + max((window[1] - cursor).total_seconds(), 0) / 60

    def _waits(self, appointment_ids: list[int]) -> list[float]:
        arrived: dict[int, datetime] = {}
        waits: list[float] = []
        for item in self.db.scalars(
            select(ClinicAppointmentEventModel)
            .where(
                ClinicAppointmentEventModel.appointment_id.in_(appointment_ids),
                ClinicAppointmentEventModel.action.in_(["check_in", "start_encounter"]),
            )
            .order_by(ClinicAppointmentEventModel.id)
        ):
            if item.action == "check_in":
                arrived[item.appointment_id] = as_utc(item.occurred_at)
            elif item.appointment_id in arrived:
                elapsed = as_utc(item.occurred_at) - arrived[item.appointment_id]
                waits.append(elapsed.total_seconds() / 60)
        return waits

    def _current(self, appointment_id: int, expected_version: int) -> ClinicAppointmentModel:
        record = self.appointment(appointment_id, lock=True)
        if record.version != expected_version:
            raise SlotConflictError(
                "stale_version", "Alguém alterou este agendamento. Atualize e tente de novo."
            )
        return record

    def _serialize(self, practitioner_id: int | None, patient_id: int, *others: int) -> None:
        """Fila por profissional e paciente, sempre na mesma ordem para não haver deadlock."""

        practitioners = sorted({item for item in (practitioner_id, *others) if item is not None})
        for model, ids in ((UserModel, practitioners), (PatientModel, [patient_id])):
            self.db.execute(
                select(model.id)
                .where(model.id.in_(ids))
                .order_by(model.id)
                .with_for_update(key_share=True)
            )

    def _plan_reminder(self, record: ClinicAppointmentModel) -> None:
        """Fica planejado para todos; na hora, só recebe quem ligou os avisos."""

        self.db.add(
            ClinicReminderModel(
                appointment_id=record.id,
                appointment_version=record.version,
                institution_id=self.institution_id,
                due_at=as_utc(record.starts_at) - REMINDER_LEAD,
            )
        )

    def _drop_reminders(self, appointment_id: int) -> None:
        for reminder in self.db.scalars(
            select(ClinicReminderModel).where(
                ClinicReminderModel.appointment_id == appointment_id,
                ClinicReminderModel.status == "pending",
            )
        ):
            reminder.status = "cancelled"
        # O que já estava na caixa, à espera do fim do silêncio, sairia além do lembrete novo.
        MessageOutbox(self.db, self.institution_id).withdraw(
            MessageKind.APPOINTMENT_REMINDER, str(appointment_id)
        )

    def _event(
        self,
        record: ClinicAppointmentModel,
        action: str,
        from_status: str | None,
        *,
        reason: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.db.add(
            ClinicAppointmentEventModel(
                appointment_id=record.id,
                action=str(action),
                from_status=from_status,
                to_status=record.status,
                reason_code=reason,
                details=details or {},
                actor_user_id=self.user.id if self.user else None,
            )
        )
        self._audit(
            f"clinic.appointment.{action}",
            "clinic_appointment",
            record.id,
            {"from": from_status, "to": record.status, "reason_code": reason},
        )

    def _audit(
        self,
        action: str,
        resource_type: str,
        resource_id: int | None,
        details: dict[str, Any] | None = None,
    ) -> None:
        AuditService(self.db).record_action(
            user=self.user,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            status="success",
            details={"institution_id": self.institution_id, **(details or {})},
        )

    def _owned(self, model: type[Owned], record_id: int) -> Owned:
        record = self.db.get(model, record_id)
        if record is None or record.institution_id != self.institution_id:
            raise ClinicNotFoundError("Registro não encontrado.")
        return record

    def _active(self, model: type[Owned]) -> list[Owned]:
        return list(
            self.db.scalars(
                select(model)
                .where(model.institution_id == self.institution_id, model.active.is_(True))
                .order_by(model.name)
            )
        )

    def _add_named(self, record: Owned, resource_type: str) -> Owned:
        record.institution_id = self.institution_id
        try:
            with self.db.begin_nested():
                self.db.add(record)
                self.db.flush()
        except IntegrityError as exc:
            raise SlotConflictError("duplicate_name", "Já existe um item com este nome.") from exc
        self._audit("clinic.setup.created", resource_type, record.id)
        return record

    def _practitioner(self, user_id: int) -> UserModel:
        user = self.db.get(UserModel, user_id)
        if (
            user is None
            or user.institution_id != self.institution_id
            or not user.is_active
            or Capability.ENCOUNTER_CONDUCT not in (user.capabilities or [])
        ):
            raise ClinicNotFoundError("Profissional não encontrado.")
        return user

    def _can(self, capability: Capability) -> bool:
        # Sem usuário, quem chama é o fluxo do convite, já limitado ao próprio convite.
        return self.user is None or capability in (self.user.capabilities or [])

    def _actor_id(self) -> int:
        if self.user is None:
            raise ClinicNotFoundError("Registro não encontrado.")
        return self.user.id
