"""Agenda clínica. As regras ficam em `ClinicService`; aqui só autorização e contrato HTTP."""

from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.auth import require_any_capability, require_capabilities
from app.core.config import settings
from app.database.clinic_models import (
    ClinicLocationModel,
    ClinicResourceModel,
    ClinicServiceModel,
)
from app.database.models import PatientModel, UserModel
from app.database.session import DbSession
from app.domain.clinic import (
    AppointmentStatus,
    ClinicError,
    SeriesConflictError,
    SlotConflictError,
)
from app.domain.user import Capability
from app.schemas.clinic_schema import (
    AppointmentCreate,
    AppointmentEventRead,
    AppointmentRead,
    AppointmentReschedule,
    AppointmentTransition,
    AvailabilityCreate,
    AvailabilityRead,
    BlockCreate,
    BlockRead,
    CalendarFeedIssued,
    CalendarFeedRead,
    ClinicMetricsRead,
    ClinicSetupRead,
    DirectoryPatientRead,
    EncounterFinish,
    InviteCreate,
    InviteRead,
    LocationCreate,
    LocationRead,
    PatientRegistration,
    PublicBookingRead,
    PublicBookingRequest,
    PublicSlotsRead,
    PublicSlotsRequest,
    ReminderDispatchRead,
    ResourceCreate,
    ResourceRead,
    ScheduleDate,
    ScheduleInstant,
    SeriesCancel,
    SeriesChange,
    SeriesDateRead,
    SeriesMove,
    SeriesPlan,
    SeriesRead,
    ServiceCreate,
    ServicePortal,
    ServiceRead,
    SlotRead,
    WaitlistCreate,
    WaitlistRead,
)
from app.services.auth_throttle import LoginThrottle
from app.services.calendar_feed import CalendarFeed
from app.services.clinic_series import ClinicSeries
from app.services.clinic_service import SCHEDULE_CAPABILITIES, ClinicNotFoundError, ClinicService

router = APIRouter(prefix="/clinic", tags=["clinic-operations"])
public_router = APIRouter(prefix="/public/booking", tags=["clinic-operations"])


def _service(dependency: Callable[..., UserModel]) -> Callable[..., ClinicService]:
    def build(db: DbSession, user: Annotated[UserModel, Depends(dependency)]) -> ClinicService:
        return ClinicService(db, user, user.institution_id)

    return build


Reader = Annotated[
    ClinicService,
    Depends(
        _service(
            require_any_capability(Capability.SCHEDULE_READ_OWN, Capability.SCHEDULE_READ_UNIT)
        )
    ),
]
AnyScheduler = Annotated[
    ClinicService, Depends(_service(require_any_capability(*SCHEDULE_CAPABILITIES)))
]
Manager = Annotated[
    ClinicService, Depends(_service(require_capabilities(Capability.SCHEDULE_MANAGE)))
]
Configurator = Annotated[
    ClinicService, Depends(_service(require_capabilities(Capability.SCHEDULE_CONFIGURE)))
]
Practitioner = Annotated[
    ClinicService, Depends(_service(require_capabilities(Capability.ENCOUNTER_CONDUCT)))
]


@contextmanager
def clinic_errors() -> Generator[None, None, None]:
    try:
        yield
    except ClinicNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SeriesConflictError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": exc.code, "message": str(exc), "dates": exc.dates},
        ) from exc
    except SlotConflictError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail={"code": exc.code, "message": str(exc)}
        ) from exc
    except ClinicError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"code": exc.code, "message": str(exc)}
        ) from exc


@router.get("/setup", response_model=ClinicSetupRead)
def read_setup(service: AnyScheduler) -> dict[str, Any]:
    return {**service.setup(), "public_booking_enabled": settings.public_booking_enabled}


@router.post("/locations", response_model=LocationRead, status_code=status.HTTP_201_CREATED)
def create_location(payload: LocationCreate, service: Configurator) -> ClinicLocationModel:
    with clinic_errors():
        return service.create_location(payload)


@router.post("/services", response_model=ServiceRead, status_code=status.HTTP_201_CREATED)
def create_service(payload: ServiceCreate, service: Configurator) -> ClinicServiceModel:
    with clinic_errors():
        return service.create_service(payload)


@router.patch("/services/{service_id}", response_model=ServiceRead)
def offer_service_in_portal(
    service_id: int, payload: ServicePortal, service: Configurator
) -> ClinicServiceModel:
    with clinic_errors():
        return service.offer_in_portal(service_id, payload.portal_bookable)


@router.post("/resources", response_model=ResourceRead, status_code=status.HTTP_201_CREATED)
def create_resource(payload: ResourceCreate, service: Configurator) -> ClinicResourceModel:
    with clinic_errors():
        return service.create_resource(payload)


@router.delete("/locations/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_location(record_id: int, service: Configurator) -> None:
    with clinic_errors():
        service.deactivate(ClinicLocationModel, record_id)


@router.delete("/services/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_service(record_id: int, service: Configurator) -> None:
    with clinic_errors():
        service.deactivate(ClinicServiceModel, record_id)


@router.delete("/resources/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_resource(record_id: int, service: Configurator) -> None:
    with clinic_errors():
        service.deactivate(ClinicResourceModel, record_id)


@router.post(
    "/availabilities", response_model=AvailabilityRead, status_code=status.HTTP_201_CREATED
)
def create_availability(payload: AvailabilityCreate, service: Configurator) -> Any:
    with clinic_errors():
        return service.create_availability(payload)


@router.delete("/availabilities/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_availability(record_id: int, service: Configurator) -> None:
    with clinic_errors():
        service.remove_availability(record_id)


class BlockCreated(BlockRead):
    affected_appointments: int


@router.post("/blocks", response_model=BlockCreated, status_code=status.HTTP_201_CREATED)
def create_block(payload: BlockCreate, service: Configurator) -> dict[str, Any]:
    with clinic_errors():
        record, affected = service.create_block(payload)
    return {
        **BlockRead.model_validate(record).model_dump(),
        "affected_appointments": affected,
    }


@router.delete("/blocks/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_block(record_id: int, service: Configurator) -> None:
    with clinic_errors():
        service.remove_block(record_id)


@router.get("/patients", response_model=list[DirectoryPatientRead])
def search_directory(
    service: Manager, q: Annotated[str, Query(min_length=2, max_length=80)]
) -> Any:
    return service.directory(q)


@router.post(
    "/patients", response_model=DirectoryPatientRead, status_code=status.HTTP_201_CREATED
)
def register_patient(payload: PatientRegistration, service: Manager) -> PatientModel:
    with clinic_errors():
        return service.register_patient(payload)


@router.get("/slots", response_model=list[SlotRead])
def list_slots(
    service: Manager,
    service_id: int,
    location_id: int,
    date_from: ScheduleDate,
    practitioner_id: int | None = None,
    days: Annotated[int, Query(ge=1, le=31)] = 7,
) -> Any:
    with clinic_errors():
        return service.slots(
            service_id=service_id,
            location_id=location_id,
            practitioner_id=practitioner_id,
            date_from=date_from,
            days=days,
        )


@router.get("/appointments", response_model=list[AppointmentRead])
def list_appointments(
    service: Reader,
    starts_from: ScheduleInstant,
    starts_until: ScheduleInstant,
    practitioner_id: int | None = None,
    location_id: int | None = None,
    service_id: int | None = None,
    status: AppointmentStatus | None = None,
) -> Any:
    with clinic_errors():
        return service.appointments(
            starts_from=starts_from,
            starts_until=starts_until,
            practitioner_id=practitioner_id,
            location_id=location_id,
            service_id=service_id,
            status=status,
        )


@router.get("/appointments/requested", response_model=list[AppointmentRead])
def list_requested_appointments(service: Manager) -> Any:
    return service.requested()


@router.post(
    "/appointments", response_model=AppointmentRead, status_code=status.HTTP_201_CREATED
)
def book_appointment(
    payload: AppointmentCreate,
    service: Manager,
    idempotency_key: Annotated[
        str | None, Header(alias="Idempotency-Key", min_length=8, max_length=160)
    ] = None,
) -> Any:
    with clinic_errors():
        return service.book(payload, idempotency_key)


@router.post("/series/preview", response_model=list[SeriesDateRead])
def preview_series(payload: SeriesPlan, service: Manager) -> Any:
    """Diz data por data o que impede a série. Não grava nada."""

    with clinic_errors():
        return ClinicSeries(service).preview(payload)


@router.post("/series", response_model=SeriesRead, status_code=status.HTTP_201_CREATED)
def book_series(
    payload: SeriesPlan,
    service: Manager,
    idempotency_key: Annotated[
        str | None, Header(alias="Idempotency-Key", min_length=8, max_length=160)
    ] = None,
) -> Any:
    with clinic_errors():
        return {"appointments": ClinicSeries(service).create(payload, idempotency_key)}


@router.post("/appointments/{appointment_id}/series/move", response_model=SeriesChange)
def move_series(appointment_id: int, payload: SeriesMove, service: Manager) -> Any:
    with clinic_errors():
        return ClinicSeries(service).move(appointment_id, payload)


@router.post("/appointments/{appointment_id}/series/cancel", response_model=SeriesChange)
def cancel_series(appointment_id: int, payload: SeriesCancel, service: Manager) -> Any:
    with clinic_errors():
        return ClinicSeries(service).cancel(appointment_id, payload)


@router.post("/appointments/{appointment_id}/transition", response_model=AppointmentRead)
def transition_appointment(
    appointment_id: int, payload: AppointmentTransition, service: Manager
) -> Any:
    with clinic_errors():
        return service.transition(appointment_id, payload)


@router.post("/appointments/{appointment_id}/reschedule", response_model=AppointmentRead)
def reschedule_appointment(
    appointment_id: int, payload: AppointmentReschedule, service: Manager
) -> Any:
    with clinic_errors():
        return service.reschedule(appointment_id, payload)


@router.get("/appointments/{appointment_id}/events", response_model=list[AppointmentEventRead])
def appointment_history(appointment_id: int, service: Reader) -> Any:
    with clinic_errors():
        return service.events(appointment_id)


@router.post("/appointments/{appointment_id}/encounter", response_model=AppointmentRead)
def start_encounter(
    appointment_id: int, service: Practitioner, expected_version: Annotated[int, Query(ge=1)]
) -> Any:
    with clinic_errors():
        return service.start_encounter(appointment_id, expected_version)


@router.post("/encounters/{encounter_id}/finish", response_model=AppointmentRead)
def finish_encounter(
    encounter_id: int, payload: EncounterFinish, service: Practitioner
) -> Any:
    with clinic_errors():
        return service.finish_encounter(encounter_id, payload)


@router.get("/waitlist", response_model=list[WaitlistRead])
def list_waitlist(service: Manager) -> Any:
    return service.waitlist()


@router.post("/waitlist", response_model=WaitlistRead, status_code=status.HTTP_201_CREATED)
def join_waitlist(payload: WaitlistCreate, service: Manager) -> Any:
    with clinic_errors():
        return service.join_waitlist(payload)


@router.delete("/waitlist/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def leave_waitlist(record_id: int, service: Manager) -> None:
    with clinic_errors():
        service.leave_waitlist(record_id)


@router.get("/metrics", response_model=ClinicMetricsRead)
def read_metrics(
    location_id: int,
    date_from: ScheduleDate,
    date_to: ScheduleDate,
    db: DbSession,
    user: Annotated[
        UserModel,
        Depends(
            require_any_capability(Capability.SCHEDULE_READ_UNIT, Capability.SCHEDULE_CONFIGURE)
        ),
    ],
) -> Any:
    with clinic_errors():
        return ClinicService(db, user, user.institution_id).metrics(
            location_id=location_id, date_from=date_from, date_to=date_to
        )


@router.get("/calendar-feed", response_model=CalendarFeedRead)
def read_calendar_feed(service: AnyScheduler) -> CalendarFeedRead:
    feed = CalendarFeed(service.db).current(service.user)
    if feed is None:
        return CalendarFeedRead(active=False)
    return CalendarFeedRead(
        active=True, created_at=feed.created_at, last_read_at=feed.last_read_at
    )


@router.post(
    "/calendar-feed", response_model=CalendarFeedIssued, status_code=status.HTTP_201_CREATED
)
def create_calendar_feed(service: AnyScheduler, response: Response) -> CalendarFeedIssued:
    response.headers["Cache-Control"] = "no-store"
    return CalendarFeedIssued(token=CalendarFeed(service.db).create(service.user))


@router.delete("/calendar-feed", status_code=status.HTTP_204_NO_CONTENT)
def remove_calendar_feed(service: AnyScheduler) -> None:
    CalendarFeed(service.db).remove(service.user)


@router.post("/reminders/dispatch", response_model=ReminderDispatchRead)
def dispatch_reminders(service: Configurator) -> dict[str, int]:
    # Cada mensagem é confirmada sozinha: uma falha no meio não repete as que já saíram.
    return service.dispatch_reminders(service.db.commit)


def _require_public_booking() -> None:
    if not settings.public_booking_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Recurso não encontrado.")


@router.post(
    "/invites",
    response_model=InviteRead,
    status_code=status.HTTP_201_CREATED,
)
def create_invite(payload: InviteCreate, service: Manager) -> dict[str, Any]:
    # Dentro da rota: só quem pode administrar a agenda descobre que o recurso está desligado.
    _require_public_booking()
    with clinic_errors():
        token, expires_at = service.invite(payload)
    return {"token": token, "expires_at": expires_at}


@contextmanager
def _guarded(db: Session, request: Request) -> Generator[None, None, None]:
    """Convite errado conta para o bloqueio da origem e responde sempre igual."""

    throttle = LoginThrottle(db)
    origin = f"public-booking:{request.client.host if request.client else 'unknown'}"
    if throttle.locked(origin):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas. Aguarde antes de tentar novamente.",
            headers={"Retry-After": "900"},
        )
    with clinic_errors():
        try:
            yield
        except ClinicNotFoundError:
            throttle.failure(origin, reason="invalid_invite", action="clinic.invite.rejected")
            db.commit()
            raise


@public_router.post(
    "/slots", response_model=PublicSlotsRead, dependencies=[Depends(_require_public_booking)]
)
def public_slots(payload: PublicSlotsRequest, db: DbSession, request: Request) -> dict[str, Any]:
    with _guarded(db, request):
        service, invite = ClinicService.from_invite(db, payload.token)
        return service.invite_slots(invite, payload.date_from)


@public_router.post(
    "/request",
    response_model=PublicBookingRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_require_public_booking)],
)
def public_request(
    payload: PublicBookingRequest, db: DbSession, request: Request
) -> dict[str, Any]:
    with _guarded(db, request):
        service, invite = ClinicService.from_invite(db, payload.token, lock=True)
        record = service.request_from_invite(invite, payload.starts_at)
        return {"starts_at": record.starts_at}
