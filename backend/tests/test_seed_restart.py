"""Reiniciar o servidor semeia de novo: nada pode mudar nem quebrar."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import Base
from app.database.seed import seed_demo_data

BACKEND = Path(__file__).resolve().parents[1]
CLOCKS = {"created_at", "updated_at"}


def _content(db: Session) -> dict[str, list]:
    db.expire_all()
    return {
        table.name: sorted(
            
                repr([(key, value) for key, value in row.items() if key not in CLOCKS])
                for row in db.execute(sa.select(table)).mappings()
            
        )
        for table in Base.metadata.sorted_tables
    }


def test_a_second_start_keeps_the_demo_data_identical(
    client: TestClient, db_session: Session, auth_headers
) -> None:
    seed_demo_data(db_session)
    before = _content(db_session)
    seed_demo_data(db_session)
    after = _content(db_session)
    assert {name for name in before if before[name] != after[name]} == set()
    listed = client.get(
        "/api/medications", headers=auth_headers("medico@prescripta.local", "Medico@12345")
    )
    assert listed.status_code == 200


def test_the_migration_repairs_a_catalog_already_damaged(tmp_path: Path) -> None:
    url = f"sqlite:///{(tmp_path / 'antigo.db').as_posix()}"
    env = {**os.environ, "PRESCRIPTA_DATABASE_URL": url, "PRESCRIPTA_AUTO_SEED": "false"}

    def alembic(target: str) -> None:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", target],
            cwd=BACKEND,
            env=env,
            check=True,
            capture_output=True,
        )

    alembic("a56b7c8d9e01")
    engine = sa.create_engine(url)
    with Session(engine) as db:
        medications = sa.Table("medications", sa.MetaData(), autoload_with=engine)
        required = {
            column.name: {"TEXT": "x", "VARCHAR": "x"}.get(type(column.type).__name__.upper(), 0)
            for column in medications.columns
            if not column.nullable and column.name != "id"
        }
        clock = sa.func.current_timestamp()
        values = required | {name: clock for name in CLOCKS if name in required}
        values |= {name: "[]" for name in required if required[name] == 0 and "JSON" in str(
            medications.c[name].type
        )}
        db.execute(
            sa.insert(sa.table("medications", *(sa.column(name) for name in values))).values(
                values
                | {"reproductive_cautions": "null", "neuropsychiatric_cautions": '["tremor"]'}
            )
        )
        db.commit()
    alembic("head")
    with engine.connect() as connection:
        row = connection.exec_driver_sql(
            "SELECT reproductive_cautions, neuropsychiatric_cautions FROM medications"
        ).one()
    engine.dispose()
    assert tuple(row) == ("[]", '["tremor"]')
