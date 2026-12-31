import json
import os
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import JSON, MetaData, create_engine, inspect


def _alembic(backend: Path, env: dict[str, str], *args: str) -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=backend,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr


def test_alembic_upgrade_downgrade_and_schema_check(tmp_path: Path):
    backend = Path(__file__).parents[1]
    database = tmp_path / "migration.db"
    url = f"sqlite:///{database.as_posix()}"
    env = os.environ | {
        "PRESCRIPTA_ENV": "test",
        "PRESCRIPTA_AUTO_SEED": "false",
        "PRESCRIPTA_DATABASE_URL": url,
    }
    _alembic(backend, env, "upgrade", "head")
    inspector = inspect(create_engine(url))
    tables = set(inspector.get_table_names())
    assert {"patients", "prescription_audits", "alembic_version"} <= tables
    assert "reviewed_at" in {
        column["name"] for column in inspector.get_columns("outcome_definitions")
    }
    assert "terminology_sources" in tables
    _alembic(backend, env, "downgrade", "base")
    _alembic(backend, env, "upgrade", "head")
    _alembic(backend, env, "check")


def test_document_review_backfill_uses_only_recorded_evidence(tmp_path: Path):
    """RE-A02: aceite antigo só é reconstruído do evento gravado; sem evento, fica NULL."""

    backend = Path(__file__).parents[1]
    url = f"sqlite:///{(tmp_path / 'backfill.db').as_posix()}"
    env = os.environ | {
        "PRESCRIPTA_ENV": "test",
        "PRESCRIPTA_AUTO_SEED": "false",
        "PRESCRIPTA_DATABASE_URL": url,
    }
    _alembic(backend, env, "upgrade", "c12b3d4e5f60")
    engine = create_engine(url)
    metadata = MetaData()
    metadata.reflect(engine)
    now = datetime(2026, 11, 1, tzinfo=UTC)

    def insert(connection, table_name: str, /, **values) -> int:
        table = metadata.tables[table_name]
        filler = {
            column.name: _filler(column, now)
            for column in table.columns
            if not column.nullable and not column.primary_key and column.name not in values
        }
        return connection.execute(table.insert().values(**filler, **values)).inserted_primary_key[0]

    with engine.begin() as connection:
        patient = insert(connection, "patients", name="Ficticio")
        ids = {}
        for label in ("com_evento", "sem_evento"):
            document = insert(connection, "patient_clinical_documents", patient_id=patient)
            ids[label] = insert(
                connection,
                "patient_document_extractions",
                patient_id=patient,
                document_id=document,
                extracted_entities={"medications": ["a", "b"]},
                review_status="accepted",
            )
            if label == "com_evento":
                insert(
                    connection,
                    "patient_clinical_timeline_events",
                    patient_id=patient,
                    event_type="document_entities_reviewed",
                    payload={"document_id": document, "entities": {"medications": ["a"]}},
                )
    _alembic(backend, env, "upgrade", "head")
    with engine.connect() as connection:
        rows = dict(
            connection.exec_driver_sql(
                "SELECT id, accepted_entities FROM patient_document_extractions"
            ).all()
        )
    engine.dispose()
    assert json.loads(rows[ids["com_evento"]]) == {"medications": ["a"]}
    assert rows[ids["sem_evento"]] is None


def _filler(column, now: datetime):
    if isinstance(column.type, JSON):
        return {}
    kind = column.type.python_type
    values = {str: "x", int: 0, float: 0.0, bool: False, datetime: now, date: now.date()}
    return values[kind]
