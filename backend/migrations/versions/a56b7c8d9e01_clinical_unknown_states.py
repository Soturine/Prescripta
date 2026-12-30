"""Distinguish unknown from confirmed absent in the patient record.

Revision ID: a56b7c8d9e01
Revises: f45e60718293

Até aqui `hypertension` e `diabetes` nasciam `false` e o formulário sempre os enviava, então
`false` não prova que alguém respondeu "não". Todo `false` legado vira `NULL` (desconhecido);
`true` é mantido. A completude do perfil deixa de contar esses campos. Decisões já gravadas não
mudam: elas vivem no snapshot da auditoria.

A volta (`downgrade`) grava `false` onde houver `NULL`, porque o esquema antigo não tem outro
valor; quem precisar do estado exato deve restaurar o backup feito antes da migração.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a56b7c8d9e01"
down_revision: str | None = "f45e60718293"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FLAGS = ("hypertension", "diabetes")
# Onze itens compõem a completude (`REQUIRED_PROFILE_ITEMS`).
ITEM_WEIGHT = 100 / 11


def upgrade() -> None:
    with op.batch_alter_table("patients") as batch:
        batch.add_column(
            sa.Column("confirmed_absent", sa.JSON(), server_default="[]", nullable=False)
        )
        for flag in FLAGS:
            batch.alter_column(flag, existing_type=sa.Boolean(), nullable=True)
    patients = sa.table(
        "patients",
        *(sa.column(flag, sa.Boolean()) for flag in FLAGS),
        sa.column("clinical_profile_completeness_score", sa.Float()),
    )
    score = patients.c.clinical_profile_completeness_score
    for flag in FLAGS:
        column = patients.c[flag]
        op.execute(
            sa.update(patients)
            .where(column.is_(sa.false()))
            .values(
                {
                    flag: None,
                    score.name: sa.case(
                        (score > ITEM_WEIGHT, score - ITEM_WEIGHT), else_=sa.literal(0.0)
                    ),
                }
            )
        )


def downgrade() -> None:
    patients = sa.table("patients", *(sa.column(flag, sa.Boolean()) for flag in FLAGS))
    for flag in FLAGS:
        op.execute(
            sa.update(patients).where(patients.c[flag].is_(None)).values({flag: sa.false()})
        )
    with op.batch_alter_table("patients") as batch:
        for flag in FLAGS:
            batch.alter_column(flag, existing_type=sa.Boolean(), nullable=False)
        batch.drop_column("confirmed_absent")
