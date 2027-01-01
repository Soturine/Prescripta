"""Agenda clínica. Separada de `models.py` porque é um módulo opcional do produto."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

from sqlalchemy import (
    DDL,
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Time,
    UniqueConstraint,
    event,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.models import PatientModel, UserModel
from app.database.session import Base


def _now() -> datetime:
    return datetime.now(UTC)


class ClinicLocationModel(Base):
    __tablename__ = "clinic_locations"
    __table_args__ = (UniqueConstraint("institution_id", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    active: Mapped[bool] = mapped_column(default=True, nullable=False)


class ClinicResourceModel(Base):
    """Sala ou equipamento que não pode ser usado por dois atendimentos ao mesmo tempo."""

    __tablename__ = "clinic_resources"
    __table_args__ = (UniqueConstraint("location_id", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("clinic_locations.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    active: Mapped[bool] = mapped_column(default=True, nullable=False)


class ClinicServiceModel(Base):
    __tablename__ = "clinic_services"
    __table_args__ = (
        UniqueConstraint("institution_id", "name"),
        CheckConstraint("duration_minutes BETWEEN 5 AND 480", name="ck_clinic_service_duration"),
        CheckConstraint("buffer_minutes BETWEEN 0 AND 120", name="ck_clinic_service_buffer"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    buffer_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    active: Mapped[bool] = mapped_column(default=True, nullable=False)
    # A clínica escolhe o que o paciente pode pedir sozinho.
    portal_bookable: Mapped[bool] = mapped_column(
        default=False, server_default=false(), nullable=False
    )


class ClinicAvailabilityModel(Base):
    """Janela semanal em hora local da unidade."""

    __tablename__ = "clinic_availabilities"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_clinic_availability_weekday"),
        CheckConstraint("end_time > start_time", name="ck_clinic_availability_order"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    practitioner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )
    location_id: Mapped[int] = mapped_column(ForeignKey("clinic_locations.id"), nullable=False)
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)


class ClinicBlockModel(Base):
    """Feriado, férias ou bloqueio. Sem profissional vale para a unidade inteira."""

    __tablename__ = "clinic_blocks"
    __table_args__ = (CheckConstraint("ends_at > starts_at", name="ck_clinic_block_order"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("clinic_locations.id"), nullable=True
    )
    practitioner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )


class ClinicSeriesModel(Base):
    """Combinado de repetição. As datas são agendamentos comuns que apontam para cá."""

    __tablename__ = "clinic_series"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    every_weeks: Mapped[int] = mapped_column(Integer, nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False)
    first_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )


def _no_overlap(column: str) -> ExcludeConstraint:
    """Garantia do banco contra dupla reserva; a checagem do serviço só antecipa a mensagem."""

    return ExcludeConstraint(
        (text(column), "="),
        (func.tstzrange(text("starts_at"), text("occupied_until")), "&&"),
        using="gist",
        where=text("status NOT IN ('cancelled', 'no_show')"),
        name=f"ex_clinic_appointments_{column}",
    ).ddl_if(dialect="postgresql")


class ClinicAppointmentModel(Base):
    __tablename__ = "clinic_appointments"
    __table_args__ = (
        CheckConstraint(
            "ends_at > starts_at AND occupied_until >= ends_at", name="ck_clinic_appointment_order"
        ),
        Index("ix_clinic_appointments_agenda", "institution_id", "starts_at"),
        Index("uq_clinic_appointment_series", "series_id", "series_position", unique=True),
        _no_overlap("practitioner_id"),
        _no_overlap("patient_id"),
        _no_overlap("resource_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False, index=True)
    practitioner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )
    location_id: Mapped[int] = mapped_column(ForeignKey("clinic_locations.id"), nullable=False)
    service_id: Mapped[int] = mapped_column(ForeignKey("clinic_services.id"), nullable=False)
    resource_id: Mapped[int | None] = mapped_column(
        ForeignKey("clinic_resources.id"), nullable=True
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    occupied_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    origin: Mapped[str] = mapped_column(String(20), default="staff", nullable=False)
    reminder_opt_in: Mapped[bool] = mapped_column(default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    series_id: Mapped[int | None] = mapped_column(ForeignKey("clinic_series.id"), nullable=True)
    series_position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Remarcada sozinha: deixa de acompanhar as mudanças em bloco.
    series_detached: Mapped[bool] = mapped_column(
        default=False, server_default=false(), nullable=False
    )
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )

    patient: Mapped[PatientModel] = relationship(lazy="joined")
    practitioner: Mapped[UserModel] = relationship(foreign_keys=[practitioner_id], lazy="joined")
    location: Mapped[ClinicLocationModel] = relationship(lazy="joined")
    service: Mapped[ClinicServiceModel] = relationship(lazy="joined")
    resource: Mapped[ClinicResourceModel | None] = relationship(lazy="joined")
    encounter: Mapped[ClinicEncounterModel | None] = relationship(
        back_populates="appointment", lazy="selectin"
    )
    series_plan: Mapped[ClinicSeriesModel | None] = relationship(lazy="joined")

    @property
    def series(self) -> dict[str, int | bool] | None:
        if self.series_plan is None:
            return None
        return {
            "id": self.series_plan.id,
            "every_weeks": self.series_plan.every_weeks,
            "count": self.series_plan.count,
            "position": self.series_position,
            "detached": self.series_detached,
        }


# Tipos escalares em índice GiST exigem btree_gist, extensão confiável desde o PostgreSQL 13.
event.listen(
    ClinicAppointmentModel.__table__,
    "before_create",
    DDL("CREATE EXTENSION IF NOT EXISTS btree_gist").execute_if(dialect="postgresql"),
)


class ClinicAppointmentEventModel(Base):
    """Histórico somente de acréscimo: cancelar ou remarcar nunca apaga o que houve antes."""

    __tablename__ = "clinic_appointment_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    appointment_id: Mapped[int] = mapped_column(
        ForeignKey("clinic_appointments.id"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    reason_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )


class ClinicEncounterModel(Base):
    """Atendimento que de fato começou. Não gera prescrição, timeline clínica nem dado de RWE."""

    __tablename__ = "clinic_encounters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    appointment_id: Mapped[int] = mapped_column(
        ForeignKey("clinic_appointments.id"), nullable=False, unique=True
    )
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False, index=True)
    practitioner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    follow_up_days: Mapped[int | None] = mapped_column(Integer, nullable=True)

    appointment: Mapped[ClinicAppointmentModel] = relationship(back_populates="encounter")


class ClinicWaitlistModel(Base):
    __tablename__ = "clinic_waitlist"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False)
    service_id: Mapped[int] = mapped_column(ForeignKey("clinic_services.id"), nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("clinic_locations.id"), nullable=False)
    practitioner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="waiting", nullable=False)
    appointment_id: Mapped[int | None] = mapped_column(
        ForeignKey("clinic_appointments.id"), nullable=True
    )
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    patient: Mapped[PatientModel] = relationship(lazy="joined")
    service: Mapped[ClinicServiceModel] = relationship(lazy="joined")
    location: Mapped[ClinicLocationModel] = relationship(lazy="joined")
    practitioner: Mapped[UserModel | None] = relationship(
        foreign_keys=[practitioner_id], lazy="joined"
    )


class ClinicBookingInviteModel(Base):
    """Convite de uso único para o paciente solicitar horário. Guarda só o hash do token."""

    __tablename__ = "clinic_booking_invites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    token_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False)
    service_id: Mapped[int] = mapped_column(ForeignKey("clinic_services.id"), nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("clinic_locations.id"), nullable=False)
    practitioner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    appointment_id: Mapped[int | None] = mapped_column(
        ForeignKey("clinic_appointments.id"), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )


class ClinicReminderModel(Base):
    """Quando lembrar cada horário. Na hora, vira mensagem para quem ligou os avisos no portal."""

    __tablename__ = "clinic_reminders"
    __table_args__ = (UniqueConstraint("appointment_id", "appointment_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    appointment_id: Mapped[int] = mapped_column(
        ForeignKey("clinic_appointments.id"), nullable=False
    )
    appointment_version: Mapped[int] = mapped_column(Integer, nullable=False)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ClinicIdempotencyModel(Base):
    __tablename__ = "clinic_idempotency"
    __table_args__ = (UniqueConstraint("user_id", "idempotency_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    request_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    appointment_id: Mapped[int] = mapped_column(
        ForeignKey("clinic_appointments.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )


class CalendarFeedModel(Base):
    """Endereço secreto com os horários de alguém da equipe, para o calendário dela. Só leitura."""

    __tablename__ = "calendar_feeds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    # Um por vínculo: criar outro endereço troca o código e desliga o anterior.
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, unique=True)
    token_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
