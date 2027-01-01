"""O que a pessoa faz no portal. Todo pedido parte do vínculo da conta com o paciente."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from functools import cached_property

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.database.clinic_models import (
    ClinicAppointmentModel,
    ClinicLocationModel,
    ClinicServiceModel,
)
from app.database.models import InstitutionModel
from app.database.portal_models import (
    PortalAccountModel,
    PortalSessionModel,
    PortalSettingsModel,
)
from app.domain.clinic import RESCHEDULABLE, AppointmentStatus, zone
from app.domain.instant import as_utc
from app.domain.portal import OPEN_REQUESTS, PortalError, Scope
from app.schemas.clinic_schema import AppointmentTransition
from app.schemas.portal_schema import PortalBooking
from app.services.clinic_service import MAX_SLOTS, ClinicService
from app.services.message_outbox import PasswordReset
from app.services.portal_access import active_links, audit_portal, link_to, portal_settings

HISTORY = timedelta(days=730)
SLOT_DAYS = 14


class PortalSelf:
    def __init__(self, db: Session, account: PortalAccountModel) -> None:
        self.db = db
        self.account = account
        self.institution_id = account.institution_id
        # Sem usuário profissional: a agenda age em nome da organização, e o recorte é feito aqui.
        self.clinic = ClinicService(db, None, account.institution_id)

    @cached_property
    def settings(self) -> PortalSettingsModel:
        return portal_settings(self.db, self.institution_id)

    def me(self) -> dict[str, object]:
        institution = self.db.get_one(InstitutionModel, self.institution_id)
        settings = self.settings
        return {
            "account_id": self.account.id,
            "name": self.account.name,
            "email": self.account.email,
            "locale": self.account.locale,
            "institution_id": institution.id,
            "institution_name": institution.name,
            "timezone": institution.timezone,
            "contact": settings.contact,
            "cancel_notice_hours": settings.cancel_notice_hours,
            "password_changed_at": self.account.password_changed_at,
            "password_reset_by_clinic_at": self.account.password_reset_by_clinic_at,
            "people": [
                {
                    "patient_id": link.patient_id,
                    "name": link.patient.name,
                    "relation": link.relation,
                    "scopes": link.scopes,
                    "valid_until": link.valid_until,
                }
                for link in active_links(self.db, self.account)
            ],
        }

    # Conta --------------------------------------------------------------------------------

    def sessions(self) -> list[PortalSessionModel]:
        return list(
            self.db.scalars(
                select(PortalSessionModel)
                .where(
                    PortalSessionModel.account_id == self.account.id,
                    PortalSessionModel.revoked_at.is_(None),
                    PortalSessionModel.expires_at > datetime.now(UTC),
                )
                .order_by(PortalSessionModel.id.desc())
            )
        )

    def end_session(self, session_id: int) -> None:
        for session in self.sessions():
            if session.id == session_id:
                session.revoked_at = datetime.now(UTC)
                self._audit("portal.session.ended", "portal_session", session.id)
                return
        raise PortalError("not_found", "Não encontrado.")

    def change_password(self, password: str, new_password: str, keep: PortalSessionModel) -> None:
        """Trocar a senha encerra os outros aparelhos: pode ser justamente o motivo da troca."""

        if not verify_password(password, self.account.hashed_password):
            raise PortalError("wrong_password", "Senha atual incorreta.")
        if password == new_password:
            raise PortalError("same_password", "Escolha uma senha diferente da atual.")
        self.account.hashed_password = hash_password(new_password)
        self.account.password_changed_at = datetime.now(UTC)
        PasswordReset(self.db).cancel(self.account)
        self.db.execute(
            update(PortalSessionModel)
            .where(
                PortalSessionModel.account_id == self.account.id,
                PortalSessionModel.id != keep.id,
                PortalSessionModel.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
        )
        self._audit("portal.password.changed", "portal_account", self.account.id)

    # Agenda -------------------------------------------------------------------------------

    def appointments(self, patient_id: int) -> list[dict[str, object]]:
        link_to(self.db, self.account, patient_id, Scope.APPOINTMENTS)
        return [
            self.describe(record)
            for record in self.db.scalars(
                select(ClinicAppointmentModel)
                .where(
                    ClinicAppointmentModel.institution_id == self.institution_id,
                    ClinicAppointmentModel.patient_id == patient_id,
                    ClinicAppointmentModel.starts_at >= datetime.now(UTC) - HISTORY,
                )
                .order_by(ClinicAppointmentModel.starts_at.desc())
                .limit(200)
            )
        ]

    def describe(self, record: ClinicAppointmentModel) -> dict[str, object]:
        tz = zone(record.location.timezone)
        now = datetime.now(UTC)
        days = record.encounter.follow_up_days if record.encounter else None
        future = as_utc(record.starts_at) > now
        here = record.status in {AppointmentStatus.CHECKED_IN, AppointmentStatus.IN_PROGRESS}
        return {
            "id": record.id,
            "status": record.status,
            "version": record.version,
            "starts_at": record.starts_at,
            "ends_at": record.ends_at,
            "timezone": record.location.timezone,
            "location_name": record.location.name,
            "service_name": record.service.name,
            "practitioner_name": record.practitioner.name,
            "can_confirm": future and record.status == AppointmentStatus.SCHEDULED,
            "can_cancel": record.status in RESCHEDULABLE and self._may_cancel(record, now),
            "is_over": as_utc(record.ends_at) <= now and not here,
            "return_suggested_on": (
                as_utc(record.starts_at).astimezone(tz).date() + timedelta(days=days)
                if days
                else None
            ),
        }

    def calendar(self, appointment_id: int) -> str:
        """Arquivo para a agenda do telefone. A agenda pode ser de família: o título é neutro."""

        record = self._appointment(appointment_id)
        settings = self.settings
        title = {"en-US": "Appointment", "es-ES": "Cita"}.get(self.account.locale, "Compromisso")
        cancelled = record.status == AppointmentStatus.CANCELLED
        moments = {
            "DTSTAMP": datetime.now(UTC),
            "DTSTART": as_utc(record.starts_at),
            "DTEND": as_utc(record.ends_at),
        }
        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Prescripta//Portal//PT",
            "BEGIN:VEVENT",
            f"UID:prescripta-{record.id}@portal.invalid",
            f"SEQUENCE:{record.version}",
            *(f"{name}:{value:%Y%m%dT%H%M%SZ}" for name, value in moments.items()),
            f"SUMMARY:{_ics(settings.sender_name or title)}",
            f"LOCATION:{_ics(record.location.name)}",
            f"STATUS:{'CANCELLED' if cancelled else 'CONFIRMED'}",
            "END:VEVENT",
            "END:VCALENDAR",
        ]
        return "\r\n".join([*lines, ""])

    def options(self, patient_id: int) -> dict[str, object]:
        link_to(self.db, self.account, patient_id, Scope.APPOINTMENTS)
        return {
            "services": self._offered(ClinicServiceModel, ClinicServiceModel.portal_bookable),
            "locations": self._offered(ClinicLocationModel),
        }

    def slots(
        self, patient_id: int, service_id: int, location_id: int, date_from: date
    ) -> dict[str, object]:
        link_to(self.db, self.account, patient_id, Scope.APPOINTMENTS)
        self._offered_service(service_id)
        found = self.clinic.slots(
            service_id=service_id,
            location_id=location_id,
            practitioner_id=None,
            date_from=date_from,
            days=SLOT_DAYS,
        )
        location = self.db.get_one(ClinicLocationModel, location_id)
        next_from = date_from + timedelta(days=SLOT_DAYS)
        if len(found) >= MAX_SLOTS:
            # O último dia pode ter ficado pela metade: a próxima página começa por ele.
            tz = zone(location.timezone)
            last = as_utc(found[-1]["starts_at"]).astimezone(tz).date()
            whole = [
                slot for slot in found if as_utc(slot["starts_at"]).astimezone(tz).date() < last
            ]
            found, next_from = (whole, last) if whole else (found, last + timedelta(days=1))
        service = self.db.get_one(ClinicServiceModel, service_id)
        needed = timedelta(minutes=service.duration_minutes + service.buffer_minutes)
        # Oferecer uma hora em que a própria pessoa está ocupada seria oferecer uma recusa.
        busy = [
            (as_utc(item.starts_at), as_utc(item.occupied_until))
            for item in (
                self.db.scalars(
                    self.clinic.occupying(
                        found[0]["starts_at"], found[-1]["starts_at"] + needed
                    ).where(ClinicAppointmentModel.patient_id == patient_id)
                )
                if found
                else ()
            )
        ]
        return {
            "timezone": location.timezone,
            "next_from": next_from,
            "slots": [
                {
                    "starts_at": slot["starts_at"],
                    "practitioner_id": slot["practitioner"].id,
                    "practitioner_name": slot["practitioner"].name,
                }
                for slot in found
                if not any(
                    begin < as_utc(slot["starts_at"]) + needed and as_utc(slot["starts_at"]) < end
                    for begin, end in busy
                )
            ],
        }

    def book(self, patient_id: int, payload: PortalBooking) -> dict[str, object]:
        link_to(self.db, self.account, patient_id, Scope.APPOINTMENTS)
        self._offered_service(payload.service_id)
        record = self.clinic.request(
            patient_id=patient_id, origin="portal", **payload.model_dump()
        )
        # Contado depois da trava do paciente: dois pedidos simultâneos não passam juntos.
        waiting = self.db.scalar(
            select(func.count(ClinicAppointmentModel.id)).where(
                ClinicAppointmentModel.institution_id == self.institution_id,
                ClinicAppointmentModel.patient_id == patient_id,
                ClinicAppointmentModel.status == AppointmentStatus.REQUESTED.value,
                # O que passou sem resposta não volta: contar prenderia a pessoa para sempre.
                ClinicAppointmentModel.starts_at > datetime.now(UTC),
            )
        )
        if (waiting or 0) > OPEN_REQUESTS:
            raise PortalError(
                "too_many_requests",
                "Já há pedidos esperando resposta da clínica. Aguarde ou cancele um deles.",
            )
        self._audit("portal.appointment.requested", "clinic_appointment", record.id)
        self.db.refresh(record)
        return self.describe(record)

    def change(self, appointment_id: int, action: str, expected_version: int) -> dict[str, object]:
        """Só confirma ou cancela. Remarcar é cancelar e pedir outro, ou falar com a clínica."""

        record = self._appointment(appointment_id)
        now = datetime.now(UTC)
        if action == "confirm" and as_utc(record.starts_at) <= now:
            raise PortalError("in_the_past", "Este horário já passou.")
        # Depois da chegada, quem desiste avisa na recepção: a fila já conta com a pessoa.
        arrived = record.status == AppointmentStatus.CHECKED_IN
        if action == "cancel" and (
            arrived
            or (record.status in RESCHEDULABLE and not self._may_cancel(record, now))
        ):
            raise PortalError(
                "too_late", "O prazo para cancelar por aqui já passou. Fale com a clínica."
            )
        record = self.clinic.transition(
            appointment_id,
            AppointmentTransition(
                action=action,
                expected_version=expected_version,
                reason_code="patient_request" if action == "cancel" else None,
            ),
        )
        self._audit(f"portal.appointment.{action}", "clinic_appointment", record.id)
        return self.describe(record)

    def _appointment(self, appointment_id: int) -> ClinicAppointmentModel:
        record = self.db.scalar(
            select(ClinicAppointmentModel).where(
                ClinicAppointmentModel.id == appointment_id,
                ClinicAppointmentModel.institution_id == self.institution_id,
            )
        )
        if record is None:
            raise PortalError("not_found", "Não encontrado.")
        link_to(self.db, self.account, record.patient_id, Scope.APPOINTMENTS)
        return record

    def _may_cancel(self, record: ClinicAppointmentModel, now: datetime) -> bool:
        """Pedido sem resposta sai a qualquer momento; horário marcado respeita a antecedência."""

        starts_at = as_utc(record.starts_at)
        if record.status == AppointmentStatus.REQUESTED:
            return starts_at > now
        notice = self.settings.cancel_notice_hours
        return starts_at - now >= timedelta(hours=notice) and starts_at > now

    def _offered(self, model: type, *conditions: object) -> list:
        return list(
            self.db.scalars(
                select(model)
                .where(
                    model.institution_id == self.institution_id, model.active, *conditions
                )
                .order_by(model.name)
            )
        )

    def _offered_service(self, service_id: int) -> None:
        offered = self._offered(ClinicServiceModel, ClinicServiceModel.portal_bookable)
        if service_id not in {service.id for service in offered}:
            raise PortalError("not_found", "Não encontrado.")

    def _audit(self, action: str, kind: str, resource_id: object, **details: object) -> None:
        audit_portal(self.db, action, kind, resource_id, account=self.account, **details)


def _ics(value: str) -> str:
    """O nome é digitado pela clínica: sem escapar, uma quebra de linha criaria outro campo."""

    clean = " ".join(value.split())
    return clean.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
