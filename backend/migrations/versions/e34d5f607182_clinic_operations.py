"""Clinic operations: schedule, encounters, waitlist, invites and reminder outbox.

Revision ID: e34d5f607182
Revises: d23c4e5f6071

No PostgreSQL a dupla reserva é impedida por exclusion constraints, que exigem `btree_gist`
(extensão confiável: o dono do banco pode criá-la). O downgrade remove as tabelas e mantém a
extensão, que pode estar em uso por outro objeto. Contas existentes não recebem capacidades novas:
quem administra concede a agenda a quem precisa.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e34d5f607182"
down_revision: str | None = "d23c4e5f6071"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "clinic_locations",
    "clinic_services",
    "clinic_availabilities",
    "clinic_blocks",
    "clinic_resources",
    "clinic_appointments",
    "clinic_appointment_events",
    "clinic_booking_invites",
    "clinic_encounters",
    "clinic_idempotency",
    "clinic_reminders",
    "clinic_waitlist",
)


def upgrade() -> None:
    op.create_table(
        "clinic_locations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "name"),
    )
    op.create_index(
        op.f("ix_clinic_locations_institution_id"),
        "clinic_locations",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "clinic_services",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("buffer_minutes", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.CheckConstraint("buffer_minutes BETWEEN 0 AND 120", name="ck_clinic_service_buffer"),
        sa.CheckConstraint("duration_minutes BETWEEN 5 AND 480", name="ck_clinic_service_duration"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "name"),
    )
    op.create_index(
        op.f("ix_clinic_services_institution_id"),
        "clinic_services",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "clinic_availabilities",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.CheckConstraint("end_time > start_time", name="ck_clinic_availability_order"),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_clinic_availability_weekday"),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["clinic_locations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinic_availabilities_institution_id"),
        "clinic_availabilities",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinic_availabilities_practitioner_id"),
        "clinic_availabilities",
        ["practitioner_id"],
        unique=False,
    )
    op.create_table(
        "clinic_blocks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=True),
        sa.Column("practitioner_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ends_at > starts_at", name="ck_clinic_block_order"),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["clinic_locations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinic_blocks_institution_id"), "clinic_blocks", ["institution_id"], unique=False
    )
    op.create_table(
        "clinic_resources",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["clinic_locations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("location_id", "name"),
    )
    op.create_index(
        op.f("ix_clinic_resources_institution_id"),
        "clinic_resources",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "clinic_appointments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("resource_id", sa.Integer(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("occupied_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.Column("reminder_opt_in", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "ends_at > starts_at AND occupied_until >= ends_at", name="ck_clinic_appointment_order"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["clinic_locations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["resource_id"],
            ["clinic_resources.id"],
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["clinic_services.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_clinic_appointments_agenda",
        "clinic_appointments",
        ["institution_id", "starts_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinic_appointments_patient_id"),
        "clinic_appointments",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinic_appointments_practitioner_id"),
        "clinic_appointments",
        ["practitioner_id"],
        unique=False,
    )
    op.create_table(
        "clinic_appointment_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=30), nullable=False),
        sa.Column("from_status", sa.String(length=20), nullable=True),
        sa.Column("to_status", sa.String(length=20), nullable=False),
        sa.Column("reason_code", sa.String(length=40), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinic_appointment_events_appointment_id"),
        "clinic_appointment_events",
        ["appointment_id"],
        unique=False,
    )
    op.create_table(
        "clinic_booking_invites",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["clinic_locations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["clinic_services.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_sha256"),
    )
    op.create_index(
        op.f("ix_clinic_booking_invites_institution_id"),
        "clinic_booking_invites",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "clinic_encounters",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("follow_up_days", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("appointment_id"),
    )
    op.create_index(
        op.f("ix_clinic_encounters_institution_id"),
        "clinic_encounters",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinic_encounters_patient_id"), "clinic_encounters", ["patient_id"], unique=False
    )
    op.create_table(
        "clinic_idempotency",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("request_sha256", sa.String(length=64), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "idempotency_key"),
    )
    op.create_table(
        "clinic_reminders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("appointment_version", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("body", sa.String(length=300), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("appointment_id", "appointment_version"),
    )
    op.create_index(
        op.f("ix_clinic_reminders_institution_id"),
        "clinic_reminders",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "clinic_waitlist",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["clinic_locations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["clinic_services.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinic_waitlist_institution_id"),
        "clinic_waitlist",
        ["institution_id"],
        unique=False,
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
        for column in ("practitioner_id", "patient_id", "resource_id"):
            op.execute(
                f"ALTER TABLE clinic_appointments ADD CONSTRAINT ex_clinic_appointments_{column} "
                f"EXCLUDE USING gist ({column} WITH =, "
                "tstzrange(starts_at, occupied_until) WITH &&) "
                "WHERE (status NOT IN ('cancelled', 'no_show'))"
            )


def downgrade() -> None:
    # Acessos abertos por atendimentos perdem o sentido sem as tabelas da agenda; deixados, colidem
    # com os números de atendimento de um novo upgrade.
    op.execute("DELETE FROM care_episode_assignments WHERE episode_id LIKE 'encounter:%'")
    for table in reversed(TABLES):
        op.drop_table(table)
