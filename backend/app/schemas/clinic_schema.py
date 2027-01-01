from __future__ import annotations

from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.domain.instant import as_utc
from app.schemas.patient_schema import age_on_date

# Resposta sempre com fuso explícito: sem ele o navegador leria UTC como hora local.
UtcDatetime = Annotated[datetime, AfterValidator(as_utc)]


def _in_range(value: date) -> date:
    """Datas perto do limite do calendário estouram ao somar dias ou converter o fuso."""

    if not 2000 <= value.year <= 2100:
        raise ValueError("Informe uma data entre 2000 e 2100.")
    return value


ScheduleDate = Annotated[date, AfterValidator(_in_range)]
ScheduleInstant = Annotated[AwareDatetime, AfterValidator(_in_range)]
ReasonCode = Literal[
    "patient_request",
    "practitioner_unavailable",
    "clinic_unavailable",
    "duplicate",
    "fit_in",
    "other",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LocationCreate(StrictModel):
    name: str = Field(min_length=2, max_length=120)
    # Sem valor, a unidade fica no fuso da organização.
    timezone: str | None = Field(default=None, max_length=64)


class ServiceCreate(StrictModel):
    name: str = Field(min_length=2, max_length=120)
    duration_minutes: int = Field(ge=5, le=480)
    buffer_minutes: int = Field(default=0, ge=0, le=120)
    portal_bookable: bool = False


class ServicePortal(StrictModel):
    portal_bookable: bool


class ResourceCreate(StrictModel):
    location_id: int
    name: str = Field(min_length=2, max_length=120)


class AvailabilityCreate(StrictModel):
    practitioner_id: int
    location_id: int
    weekday: int = Field(ge=0, le=6, description="0 = segunda-feira.")
    start_time: time
    end_time: time = Field(description="Janela que cruza a meia-noite deve ser dividida em duas.")
    valid_from: ScheduleDate
    valid_until: ScheduleDate | None = None

    @model_validator(mode="after")
    def ordered(self) -> AvailabilityCreate:
        if self.start_time.tzinfo or self.end_time.tzinfo:
            raise ValueError("Informe hora local, sem deslocamento de fuso.")
        if self.end_time <= self.start_time:
            raise ValueError("O fim precisa ser depois do início, no mesmo dia.")
        if self.valid_until and self.valid_until < self.valid_from:
            raise ValueError("A vigência termina antes de começar.")
        return self


class BlockCreate(StrictModel):
    location_id: int | None = None
    practitioner_id: int | None = None
    kind: Literal["holiday", "vacation", "block"] = "block"
    starts_at: ScheduleInstant
    ends_at: ScheduleInstant

    @model_validator(mode="after")
    def ordered(self) -> BlockCreate:
        if self.ends_at <= self.starts_at:
            raise ValueError("O fim precisa ser depois do início.")
        if self.location_id is None and self.practitioner_id is None:
            raise ValueError("Informe unidade, profissional ou ambos.")
        return self


class NamedRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class LocationRead(NamedRead):
    timezone: str


class ServiceRead(NamedRead):
    duration_minutes: int
    buffer_minutes: int
    portal_bookable: bool


class ResourceRead(NamedRead):
    location_id: int


class AvailabilityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    practitioner_id: int
    location_id: int
    weekday: int
    start_time: time
    end_time: time
    valid_from: ScheduleDate
    valid_until: ScheduleDate | None


class BlockRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    location_id: int | None
    practitioner_id: int | None
    kind: str
    starts_at: UtcDatetime
    ends_at: UtcDatetime


class ClinicSetupRead(BaseModel):
    locations: list[LocationRead]
    services: list[ServiceRead]
    resources: list[ResourceRead]
    practitioners: list[NamedRead]
    availabilities: list[AvailabilityRead]
    blocks: list[BlockRead]
    public_booking_enabled: bool


class PatientRegistration(BaseModel):
    """O que a recepção precisa para marcar. Dado de saúde não entra por aqui."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=160)
    birth_date: date
    phone: str | None = Field(default=None, max_length=80)
    email: str | None = Field(default=None, max_length=220)
    mother_name: str | None = Field(default=None, max_length=160)

    @field_validator("birth_date")
    @classmethod
    def plausible(cls, value: date) -> date:
        if not 0 <= age_on_date(value) <= 130:
            raise ValueError("Confira a data de nascimento.")
        return value


class DirectoryPatientRead(BaseModel):
    """Identificação administrativa mínima. Nenhum campo clínico entra aqui."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    birth_date: date | None


class SlotRead(BaseModel):
    starts_at: UtcDatetime
    ends_at: UtcDatetime
    practitioner: NamedRead


class AppointmentCreate(StrictModel):
    patient_id: int
    practitioner_id: int
    location_id: int
    service_id: int
    resource_id: int | None = None
    starts_at: ScheduleInstant
    reminder_opt_in: bool = False
    fit_in: bool = Field(
        default=False,
        description="Encaixe fora da disponibilidade. Nunca autoriza sobreposição.",
    )
    waitlist_id: int | None = None


MAX_SERIES_WEEKS = 104


class SeriesPlan(StrictModel):
    """Repetição semanal. Encaixe fica de fora: uma série precisa caber na disponibilidade."""

    patient_id: int
    practitioner_id: int
    location_id: int
    service_id: int
    resource_id: int | None = None
    starts_at: ScheduleInstant
    reminder_opt_in: bool = False
    every_weeks: int = Field(ge=1, le=12)
    count: int = Field(ge=2, le=60, description="Datas previstas, contando as puladas.")
    skip_dates: list[ScheduleDate] = Field(
        default_factory=list,
        max_length=60,
        description="Datas que quem marca decidiu pular. O servidor nunca pula sozinho.",
    )

    @model_validator(mode="after")
    def bounded(self) -> SeriesPlan:
        if self.every_weeks * (self.count - 1) > MAX_SERIES_WEEKS:
            raise ValueError("A série não pode passar de dois anos.")
        return self


class SeriesDateRead(BaseModel):
    date: ScheduleDate
    starts_at: UtcDatetime | None = Field(description="Nulo quando a hora não existe nesse dia.")
    problem: str | None


class SeriesMove(StrictModel):
    starts_at: ScheduleInstant = Field(description="Novo horário desta data.")
    practitioner_id: int | None = None
    expected_version: int = Field(ge=1)
    reason_code: ReasonCode


class SeriesCancel(StrictModel):
    expected_version: int = Field(ge=1)
    reason_code: ReasonCode


class SeriesChange(BaseModel):
    changed: int
    kept: list[int] = Field(
        description="Compromissos da série que ficaram como estavam: já começaram, já passaram ou "
        "foram remarcados um a um."
    )


class SeriesPlace(BaseModel):
    id: int
    every_weeks: int
    count: int
    position: int
    detached: bool


class AppointmentTransition(StrictModel):
    action: Literal["approve", "confirm", "check_in", "cancel", "no_show"]
    expected_version: int = Field(ge=1)
    reason_code: ReasonCode | None = None


class AppointmentReschedule(StrictModel):
    starts_at: ScheduleInstant
    practitioner_id: int | None = None
    expected_version: int = Field(ge=1)
    reason_code: ReasonCode
    fit_in: bool = False


class EncounterRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    started_at: UtcDatetime
    finished_at: UtcDatetime | None
    follow_up_days: int | None


class AppointmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    origin: str
    version: int
    starts_at: UtcDatetime
    ends_at: UtcDatetime
    reminder_opt_in: bool
    patient: NamedRead
    practitioner: NamedRead
    location: LocationRead
    service: ServiceRead
    resource: ResourceRead | None
    encounter: EncounterRead | None
    series: SeriesPlace | None


class SeriesRead(BaseModel):
    appointments: list[AppointmentRead]


class AppointmentEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action: str
    from_status: str | None
    to_status: str
    reason_code: str | None
    details: dict
    actor_user_id: int | None
    occurred_at: UtcDatetime


class EncounterFinish(StrictModel):
    follow_up_days: int | None = Field(default=None, ge=1, le=730)
    # Sem este prazo, o acesso ao prontuário acaba junto com o atendimento.
    keep_access_days: int | None = Field(default=None, ge=1, le=180)


class WaitlistCreate(StrictModel):
    patient_id: int
    service_id: int
    location_id: int
    practitioner_id: int | None = None


class WaitlistRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    created_at: UtcDatetime
    patient: NamedRead
    service: ServiceRead
    location: LocationRead
    practitioner: NamedRead | None


class ClinicMetricsRead(BaseModel):
    """Contagens com os denominadores usados; taxa sem denominador é nula, nunca zero."""

    timezone: str
    date_from: ScheduleDate
    date_to: ScheduleDate
    by_status: dict[str, int]
    offered_minutes: int
    booked_minutes: int
    occupancy_rate: float | None
    attended_or_missed: int
    no_show_rate: float | None
    waited_count: int
    median_wait_minutes: float | None


class InviteCreate(StrictModel):
    patient_id: int
    service_id: int
    location_id: int
    practitioner_id: int
    valid_hours: int = Field(default=48, ge=1, le=168)


class InviteRead(BaseModel):
    token: str = Field(description="Mostrado uma única vez; o servidor guarda apenas o hash.")
    expires_at: UtcDatetime


class PublicSlotsRequest(StrictModel):
    token: str = Field(min_length=20, max_length=200)
    date_from: ScheduleDate


class PublicBookingRequest(StrictModel):
    token: str = Field(min_length=20, max_length=200)
    starts_at: ScheduleInstant


class PublicSlotsRead(BaseModel):
    timezone: str
    location_name: str
    slots: list[UtcDatetime]


class PublicBookingRead(BaseModel):
    status: Literal["requested"] = "requested"
    starts_at: UtcDatetime


class CalendarFeedRead(BaseModel):
    active: bool
    created_at: UtcDatetime | None = None
    last_read_at: UtcDatetime | None = None


class CalendarFeedIssued(BaseModel):
    token: str = Field(description="Aparece só nesta resposta.")


class ReminderDispatchRead(BaseModel):
    sent: int
    cancelled: int
    # Fora de hora ou canal ocupado: sai na próxima vez.
    postponed: int
    failed: int
    # Lembrete combinado com alguém que não recebe mensagens: a clínica precisa ligar.
    without_contact: int
