"""Identify a counselling summary by its source text and model.

Revision ID: d89e0f1a2b34
Revises: c78d9e0f1a23

Colunas opcionais: resumos antigos ficam sem elas e continuam legíveis. A volta perde só essa
identificação.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d89e0f1a2b34"
down_revision: str | None = "c78d9e0f1a23"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "medication_counseling_summaries"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("source_hash", sa.String(64), nullable=True))
    op.add_column(TABLE, sa.Column("model_name", sa.String(160), nullable=True))


def downgrade() -> None:
    op.drop_column(TABLE, "model_name")
    op.drop_column(TABLE, "source_hash")
