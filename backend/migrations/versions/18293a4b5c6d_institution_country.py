"""Country of each organization. What exists today is Brazilian.

Revision ID: 18293a4b5c6d
Revises: 0718293a4b5c
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "18293a4b5c6d"
down_revision: str | None = "0718293a4b5c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "institutions", sa.Column("country", sa.String(2), nullable=False, server_default="BR")
    )


def downgrade() -> None:
    op.drop_column("institutions", "country")
