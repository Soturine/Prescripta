"""Supplies: items, lots and append-only movements, apart from the medication catalogue.

Revision ID: 0718293a4b5c
Revises: f0718293a4b5

A volta recusa enquanto houver movimento, porque a versão anterior não tem onde guardá-lo.
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0718293a4b5c"
down_revision: str | None = "f0718293a4b5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = "institution_isolation"
CURRENT = "institution_id = (SELECT NULLIF(current_setting('prescripta.institution_id', true), ''))"
RULES = {
    "stock_items": CURRENT,
    "stock_movements": CURRENT,
    "stock_lots": "EXISTS (SELECT 1 FROM stock_items o WHERE o.id = stock_lots.item_id)",
}
BY_PARENT = {"stock_lots": ("item_id", "stock_items")}
# Capacidade, profissão que a recebe (vazio: qualquer uma) e o que a conta já precisa ter.
GRANTS = (
    ("stock.manage", None, "organization.manage"),
    ("stock.manage", "pharmacy", "patient.read"),
    ("stock.use", "nursing", "patient.read"),
)
NEW = {name for name, _, _ in GRANTS}


def protect() -> Iterator[str]:
    for table, rule in RULES.items():
        yield f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"
        yield f"CREATE POLICY {POLICY} ON {table} USING ({rule}) WITH CHECK ({rule})"


def _rewrite_capabilities(change) -> None:
    users = sa.table(
        "users",
        sa.column("id", sa.Integer),
        sa.column("profession", sa.String),
        sa.column("capabilities", sa.JSON),
    )
    connection = op.get_bind()
    for row in connection.execute(sa.select(users)).all():
        before = list(row.capabilities or [])
        after = change(row.profession, before)
        if after != before:
            connection.execute(
                users.update().where(users.c.id == row.id).values(capabilities=after)
            )


def _grant(profession: str | None, held: list[str]) -> list[str]:
    new = [
        name
        for name, wanted, needed in GRANTS
        if wanted in (None, profession) and needed in held and name not in held
    ]
    return [*held, *dict.fromkeys(new)]


def upgrade() -> None:
    op.create_table('stock_items',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('institution_id', sa.String(100), nullable=False),
    sa.Column('sku', sa.String(40), nullable=False),
    sa.Column('name', sa.String(160), nullable=False),
    sa.Column('unit', sa.String(20), nullable=False),
    sa.Column('minimum', sa.Integer(), nullable=False),
    sa.Column('archived', sa.Boolean(), nullable=False),
    sa.CheckConstraint('minimum >= 0', name='ck_stock_item_minimum'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('institution_id', 'sku')
    )
    op.create_table('stock_lots',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('item_id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(60), nullable=False),
    sa.Column('expires_on', sa.Date(), nullable=True),
    sa.Column('quantity', sa.Integer(), nullable=False),
    sa.CheckConstraint('quantity >= 0', name='ck_stock_lot_quantity'),
    sa.ForeignKeyConstraint(['item_id'], ['stock_items.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('item_id', 'code')
    )
    op.create_table('stock_movements',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('institution_id', sa.String(100), nullable=False),
    sa.Column('item_id', sa.Integer(), nullable=False),
    sa.Column('lot_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(20), nullable=False),
    sa.Column('quantity', sa.Integer(), nullable=False),
    sa.Column('reason', sa.String(200), nullable=True),
    sa.Column('reverses_id', sa.Integer(), nullable=True),
    sa.Column('idempotency_key', sa.String(160), nullable=True),
    sa.Column('request_sha256', sa.String(64), nullable=True),
    sa.Column('created_by_user_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('quantity <> 0', name='ck_stock_movement_quantity'),
    sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id']),
    sa.ForeignKeyConstraint(['item_id'], ['stock_items.id']),
    sa.ForeignKeyConstraint(['lot_id'], ['stock_lots.id']),
    sa.ForeignKeyConstraint(['reverses_id'], ['stock_movements.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('institution_id', 'idempotency_key', 'lot_id'),
    sa.UniqueConstraint('reverses_id')
    )
    op.create_index('ix_stock_movements_institution_id', 'stock_movements', ['institution_id'])
    op.create_index('ix_stock_movements_item', 'stock_movements', ['item_id', 'id'])
    op.create_index('ix_stock_movements_lot_id', 'stock_movements', ['lot_id'])

    _rewrite_capabilities(_grant)
    if op.get_bind().dialect.name == "postgresql":
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    moves = op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM stock_movements"))
    if moves:
        raise RuntimeError(
            f"Há {moves} movimentos de estoque, que a versão anterior não tem onde guardar. "
            "Restaure o backup feito antes de atualizar."
        )
    _rewrite_capabilities(lambda _, held: [item for item in held if item not in NEW])
    for table in ("stock_movements", "stock_lots", "stock_items"):
        op.drop_table(table)
