"""Recurring appointments: the series and the place each appointment has in it.

Revision ID: ab2c3d4e5f60
Revises: fa1b2c3d4e56

A volta mantém cada compromisso marcado; perde só o vínculo entre as datas da série.
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ab2c3d4e5f60"
down_revision: str | None = "fa1b2c3d4e56"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RULE = (
    "institution_id = "
    "(SELECT NULLIF(current_setting('prescripta.institution_id', true), ''))"
)


def protect() -> Iterator[str]:
    yield "ALTER TABLE clinic_series ENABLE ROW LEVEL SECURITY"
    yield (
        f"CREATE POLICY institution_isolation ON clinic_series USING ({RULE}) WITH CHECK ({RULE})"
    )


def upgrade() -> None:
    op.create_table(
        "clinic_series",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("every_weeks", sa.Integer(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("first_date", sa.Date(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_clinic_series_institution_id", "clinic_series", ["institution_id"])
    with op.batch_alter_table("clinic_appointments") as batch:
        batch.add_column(
            sa.Column(
                "series_id",
                sa.Integer(),
                sa.ForeignKey("clinic_series.id", name="fk_clinic_appointments_series"),
                nullable=True,
            )
        )
        batch.add_column(sa.Column("series_position", sa.Integer(), nullable=True))
        batch.add_column(
            sa.Column(
                "series_detached", sa.Boolean(), server_default=sa.false(), nullable=False
            )
        )
        batch.create_index(
            "uq_clinic_appointment_series", ["series_id", "series_position"], unique=True
        )
    if op.get_bind().dialect.name == "postgresql":
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    with op.batch_alter_table("clinic_appointments") as batch:
        batch.drop_index("uq_clinic_appointment_series")
        batch.drop_column("series_detached")
        batch.drop_column("series_position")
        batch.drop_column("series_id")
    op.drop_table("clinic_series")
