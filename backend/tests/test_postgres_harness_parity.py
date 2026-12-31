"""NEW-05: o harness opt-in de PostgreSQL recria as views das migrações exatamente como elas são."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import sqlalchemy as sa
from conftest import MIGRATION_VIEWS, engine

MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "e8f3a921c4d0_research_copilot_comparative_v092.py"
)


def test_harness_view_ddl_matches_migration() -> None:
    source = MIGRATION.read_text(encoding="utf-8")
    # A migração concatena literais; compara o DDL normalizado sem aspas de continuação.
    flattened = "".join(
        line.split('"')[1] for line in source.splitlines() if line.strip().startswith('"')
    )
    for ddl in MIGRATION_VIEWS.values():
        assert ddl in flattened


GUARDS = {
    "travas de conflito": (
        "SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE contype = 'x' ORDER BY 1, 2"
    ),
    "políticas de linha": (
        "SELECT tablename, policyname, qual, with_check FROM pg_policies ORDER BY 1, 2"
    ),
}


@pytest.mark.skipif(
    engine.dialect.name != "postgresql",
    reason="Compara um banco PostgreSQL migrado (PRESCRIPTA_TEST_DATABASE_URL).",
)
def test_migrated_database_has_the_guards_the_other_tests_rely_on() -> None:
    """A suíte usa os modelos; `alembic check` não vê trava de exclusão nem política."""

    migrated = engine.url.set(database=f"{engine.url.database}_migrated")
    server = engine.execution_options(isolation_level="AUTOCOMMIT")

    def drop() -> None:
        with server.connect() as connection:
            connection.exec_driver_sql(f'DROP DATABASE IF EXISTS "{migrated.database}"')

    drop()
    with server.connect() as connection:
        connection.exec_driver_sql(f'CREATE DATABASE "{migrated.database}"')
    try:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=Path(__file__).parents[1],
            env=os.environ
            | {"PRESCRIPTA_DATABASE_URL": migrated.render_as_string(hide_password=False)},
            check=True,
            capture_output=True,
        )
        real = sa.create_engine(migrated, poolclass=sa.NullPool)
        for name, query in GUARDS.items():
            with real.connect() as left, engine.connect() as right:
                found = left.exec_driver_sql(query).all()
                expected = right.exec_driver_sql(query).all()
            assert expected and found == expected, name
    finally:
        drop()
