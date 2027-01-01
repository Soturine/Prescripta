"""Os horários de uma pessoa da equipe, no calendário que ela já usa.

O endereço é secreto e o serviço de calendário é de terceiro. Por isso o arquivo diz quando e onde,
e nunca quem nem para quê.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import digest
from app.database.clinic_models import CalendarFeedModel, ClinicAppointmentModel
from app.database.models import UserModel
from app.database.tenancy import act_for_institution, acting_for, declare
from app.domain.clinic import AppointmentStatus
from app.domain.ical import Event, calendar
from app.domain.instant import as_utc
from app.domain.organization import Access, Module
from app.services.audit_service import AuditService
from app.services.clinic_service import SCHEDULE_CAPABILITIES
from app.services.organization_service import access_to, modules_of

PAST, AHEAD = timedelta(days=30), timedelta(days=180)
# Calendários releem de hora em hora ou menos: gravar cada leitura não diria nada a mais.
NOTE_EVERY = timedelta(hours=1)
_TITLES = {"en-US": "Appointment", "es-ES": "Cita"}


class CalendarFeed:
    def __init__(self, db: Session) -> None:
        self.db = db

    def current(self, user: UserModel) -> CalendarFeedModel | None:
        return self.db.scalar(select(CalendarFeedModel).where(CalendarFeedModel.user_id == user.id))

    def create(self, user: UserModel) -> str:
        """Endereço novo desliga o anterior: é assim que se troca um que vazou."""

        self._remove(user)
        token = secrets.token_urlsafe(32)
        self.db.add(
            CalendarFeedModel(
                institution_id=user.institution_id, user_id=user.id, token_sha256=digest(token)
            )
        )
        self._audit(user, "calendar_feed.created")
        return token

    def remove(self, user: UserModel) -> None:
        if self._remove(user):
            self._audit(user, "calendar_feed.removed")

    def remove_everywhere(self, identity_id: int) -> None:
        """A pessoa pode ter um endereço em cada organização onde trabalha."""

        for user in self.db.scalars(select(UserModel).where(UserModel.identity_id == identity_id)):
            with acting_for(self.db, user.institution_id):
                self.remove(user)

    def _remove(self, user: UserModel) -> bool:
        found = self.db.execute(
            delete(CalendarFeedModel).where(CalendarFeedModel.user_id == user.id)
        )
        return bool(found.rowcount)

    def read(self, token: str) -> str | None:
        """`None` para qualquer recusa: quem testa códigos não descobre por que não deu."""

        hashed, now = digest(token), datetime.now(UTC)
        declare(self.db, token_sha256=hashed)
        feed = self.db.scalar(
            select(CalendarFeedModel).where(CalendarFeedModel.token_sha256 == hashed)
        )
        if feed is None:
            return None
        act_for_institution(self.db, feed.institution_id)
        declare(self.db, token_sha256=None)
        user = self.db.get(UserModel, feed.user_id)
        if (
            user is None
            or not user.is_active
            or set(SCHEDULE_CAPABILITIES).isdisjoint(user.capabilities or [])
            or access_to(user.institution) is Access.CLOSED
            or Module.SCHEDULING not in modules_of(user.institution)
        ):
            return None
        if feed.last_read_at is None or as_utc(feed.last_read_at) < now - NOTE_EVERY:
            feed.last_read_at = now
        records = self.db.scalars(
            select(ClinicAppointmentModel)
            .where(
                ClinicAppointmentModel.institution_id == user.institution_id,
                ClinicAppointmentModel.practitioner_id == user.id,
                ClinicAppointmentModel.starts_at >= now - PAST,
                ClinicAppointmentModel.starts_at <= now + AHEAD,
            )
            .order_by(ClinicAppointmentModel.starts_at)
        )
        title = _TITLES.get(user.institution.locale, "Atendimento")
        return calendar(
            (
                Event(
                    uid=f"prescripta-{item.id}@agenda.invalid",
                    version=item.version,
                    starts_at=as_utc(item.starts_at),
                    ends_at=as_utc(item.ends_at),
                    title=title,
                    place=item.location.name,
                    cancelled=item.status
                    in {AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW},
                )
                for item in records
            ),
            now=now,
            name=f"Prescripta: {user.institution.name}",
            refresh=NOTE_EVERY,
        )

    def _audit(self, user: UserModel, action: str) -> None:
        AuditService(self.db).record_action(
            user=user, action=action, resource_type="user", resource_id=str(user.id), details={}
        )
