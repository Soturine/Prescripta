"""Persist the human selection of each document review (RE-A02).

Revision ID: d23c4e5f6071
Revises: c12b3d4e5f60

Revisões anteriores não gravavam o que foi aceito na própria extração, mas o evento de timeline
`document_entities_reviewed` guarda as entidades efetivamente aplicadas. O backfill usa somente essa
evidência; sem ela, `accepted_entities` fica NULL e o documento sai do contexto consultável até nova
revisão, em vez de presumir aceite total.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d23c4e5f6071"
down_revision: str | None = "c12b3d4e5f60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXTRACTIONS = sa.table(
    "patient_document_extractions",
    sa.column("id", sa.Integer),
    sa.column("patient_id", sa.Integer),
    sa.column("document_id", sa.Integer),
    sa.column("review_status", sa.String),
    sa.column("accepted_entities", sa.JSON(none_as_null=True)),
)
EVENTS = sa.table(
    "patient_clinical_timeline_events",
    sa.column("id", sa.Integer),
    sa.column("patient_id", sa.Integer),
    sa.column("event_type", sa.String),
    sa.column("payload", sa.JSON),
)


def upgrade() -> None:
    with op.batch_alter_table("patient_document_extractions") as batch:
        batch.add_column(sa.Column("accepted_entities", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("review_justification", sa.Text(), nullable=True))
    connection = op.get_bind()
    applied: dict[tuple[int, int], dict] = {}
    for patient_id, payload in connection.execute(
        sa.select(EVENTS.c.patient_id, EVENTS.c.payload)
        .where(EVENTS.c.event_type == "document_entities_reviewed")
        .order_by(EVENTS.c.id)
    ):
        payload = payload or {}
        if payload.get("document_id") and isinstance(payload.get("entities"), dict):
            applied[(patient_id, payload["document_id"])] = payload["entities"]
    # Só a extração aceita mais recente de cada documento corresponde ao último evento.
    latest: dict[tuple[int, int], int] = {}
    for row in connection.execute(
        sa.select(EXTRACTIONS.c.id, EXTRACTIONS.c.patient_id, EXTRACTIONS.c.document_id)
        .where(EXTRACTIONS.c.review_status == "accepted")
        .order_by(EXTRACTIONS.c.id)
    ):
        latest[(row.patient_id, row.document_id)] = row.id
    for key, extraction_id in latest.items():
        if key in applied:
            connection.execute(
                EXTRACTIONS.update()
                .where(EXTRACTIONS.c.id == extraction_id)
                .values(accepted_entities=applied[key])
            )


def downgrade() -> None:
    with op.batch_alter_table("patient_document_extractions") as batch:
        batch.drop_column("review_justification")
        batch.drop_column("accepted_entities")
