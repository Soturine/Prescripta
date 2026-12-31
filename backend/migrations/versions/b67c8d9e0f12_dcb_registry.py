"""Official DCB list, staged and activated by the operator.

Revision ID: b67c8d9e0f12
Revises: a56b7c8d9e01

Também conserta o catálogo de quem reiniciou uma versão anterior com os dados de demonstração: o
segundo início gravava `null` em duas listas e a consulta de medicamentos passava a falhar.

Tabelas novas e vazias. Sem lista ativa, o reconhecimento de termos funciona como antes. A volta
apaga as listas importadas, que podem ser importadas de novo do mesmo arquivo.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b67c8d9e0f12"
down_revision: str | None = "a56b7c8d9e01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "dcb_releases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("version", sa.String(120), nullable=False),
        sa.Column("reference", sa.String(500), nullable=False),
        sa.Column("artifact_name", sa.String(240), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("entry_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("staged_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("sha256"),
    )
    active = sa.text("status = 'active'")
    op.create_index(
        "uq_dcb_releases_active",
        "dcb_releases",
        ["status"],
        unique=True,
        postgresql_where=active,
        sqlite_where=active,
    )
    op.create_table(
        "dcb_entries",
        sa.Column(
            "release_id",
            sa.String(36),
            sa.ForeignKey("dcb_releases.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("number", sa.String(5), primary_key=True),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("normalized_name", sa.String(300), nullable=False),
        sa.Column("base_name", sa.String(300), nullable=False),
        sa.Column("cas", sa.String(20), nullable=True),
    )
    op.create_index("ix_dcb_entries_normalized_name", "dcb_entries", ["normalized_name"])
    op.create_index("ix_dcb_entries_base_name", "dcb_entries", ["base_name"])
    for field in ("neuropsychiatric_cautions", "reproductive_cautions", "relevant_adverse_effects"):
        medications = sa.table("medications", sa.column(field, sa.JSON()))
        column = medications.c[field]
        op.execute(
            sa.update(medications)
            .where(sa.or_(column.is_(sa.null()), sa.cast(column, sa.Text()) == "null"))
            .values({field: []})
        )


def downgrade() -> None:
    op.drop_table("dcb_entries")
    op.drop_table("dcb_releases")
