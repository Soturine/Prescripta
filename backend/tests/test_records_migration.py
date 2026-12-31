"""A v1.4.0 recebe o prontuário nos dois bancos, e a volta não apaga registro escrito."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
import sqlalchemy as sa
from test_organizations_migration import NOW, _run, url  # noqa: F401  (fixture dos dois bancos)

from app.database import session as session_module
from app.database.models import Base

BEFORE = "e90f1a2b3c45"
HELD = {
    1: ("medicine", ["patient.read", "encounter.conduct"]),
    2: ("psychology", ["patient.read", "psychology.context.write"]),
    3: ("administration", ["organization.manage"]),
    4: ("reception", ["schedule.manage"]),
    # Quem perdeu a leitura de pacientes por decisão da clínica não a ganha de volta por aqui.
    5: ("nursing", ["encounter.conduct"]),
}
EXPECTED = {
    1: {"record.read", "record.write"},
    2: {"record.read", "record.write", "record.restricted"},
    3: {"record_template.manage"},
    4: set(),
    5: set(),
}


def _fill(engine: sa.Engine) -> None:
    from test_migrations_v086 import _filler

    metadata = sa.MetaData()
    metadata.reflect(engine, only=["institutions", "identities", "users", "patients"])
    with engine.begin() as connection:

        def insert(name: str, /, **values: object) -> None:
            table = metadata.tables[name]
            row = {
                column.name: _filler(column, NOW)
                for column in table.columns
                if not column.nullable and column.server_default is None
            }
            connection.execute(table.insert().values(row | values))

        insert("institutions", id="demo", name="Demo")
        for user_id, (profession, capabilities) in HELD.items():
            insert("identities", id=user_id, email=f"p{user_id}@test.local")
            insert(
                "users",
                id=user_id,
                identity_id=user_id,
                email=f"p{user_id}@test.local",
                institution_id="demo",
                profession=profession,
                capabilities=capabilities,
            )
        insert("patients", id=1, name="Pessoa Fictícia", institution_id="demo", weight_kg=71.5)


def _capabilities(engine: sa.Engine) -> dict[int, list[str]]:
    with engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT id, capabilities FROM users").all()
    return {
        key: json.loads(value) if isinstance(value, str) else value for key, value in rows
    }


# O que as versões seguintes acrescentam ao que cada conta já faz.
LATER = {
    1: {"portal.share"},
    2: {"portal.share"},
    3: {"portal.manage", "finance.receive", "finance.manage", "subscription.manage",
        "stock.manage"},
    4: {"portal.manage", "finance.receive"},
}


def _check_new(engine: sa.Engine, *, latest: bool = False) -> None:
    held = _capabilities(engine)
    expected = {
        key: names | (LATER.get(key, set()) if latest else set())
        for key, names in EXPECTED.items()
    }
    assert {key: set(value) - set(HELD[key][1]) for key, value in held.items()} == expected
    with engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT name, weight_kg FROM patients").all()
    assert [tuple(row) for row in rows] == [("Pessoa Fictícia", 71.5)]
    weight = {c["name"]: c for c in sa.inspect(engine).get_columns("patients")}["weight_kg"]
    assert weight["nullable"]


def test_records_arrive_and_leave_without_losing_accounts(url: str) -> None:  # noqa: F811
    _run(url, "upgrade", BEFORE)
    engine = sa.create_engine(url)
    _fill(engine)
    _run(url, "upgrade", "ab2c3d4e5f60")
    _check_new(engine)
    _run(url, "downgrade", BEFORE)
    assert _capabilities(engine) == {key: value for key, (_, value) in HELD.items()}
    assert not sa.inspect(engine).has_table("clinical_records")
    _run(url, "upgrade", "head")
    _check_new(engine, latest=True)

    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE patients SET weight_kg = NULL")
    with pytest.raises(AssertionError, match="Restaure o backup"):
        _run(url, "downgrade", BEFORE)
    assert sa.inspect(engine).has_table("clinical_records")
    engine.dispose()


def test_the_local_file_receives_the_same_change_once(tmp_path, monkeypatch) -> None:
    address = f"sqlite:///{(tmp_path / 'local.db').as_posix()}"
    _run(address, "upgrade", BEFORE)
    engine = sa.create_engine(address)
    _fill(engine)
    monkeypatch.setattr(session_module, "engine", engine)
    monkeypatch.setattr(
        session_module, "settings", replace(session_module.settings, database_url=address)
    )
    session_module.init_db()
    _check_new(engine, latest=True)
    inspector = sa.inspect(engine)
    columns = {column["name"] for column in inspector.get_columns("clinic_appointments")}
    assert {"series_id", "series_position", "series_detached"} <= columns
    assert "uq_clinic_appointment_series" in {
        index["name"] for index in inspector.get_indexes("clinic_appointments")
    }
    reminder = {column["name"] for column in inspector.get_columns("clinic_reminders")}
    assert "released_at" in reminder and {"body", "channel", "sent_at"}.isdisjoint(reminder)
    # O que a administração tirar depois continua fora ao abrir de novo.
    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE users SET capabilities = '[]' WHERE id = 1")
    session_module.init_db()
    assert _capabilities(engine)[1] == []
    assert {"clinical_records", "record_templates"} <= set(Base.metadata.tables)
    engine.dispose()
