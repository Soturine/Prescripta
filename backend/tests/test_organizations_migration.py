"""Dados da v1.3.1 chegam à v1.4.0 e voltam, nos dois bancos, sem perder conta nem auditoria."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from test_migrations_v086 import _alembic, _filler

from app.database import session as session_module

BEFORE = "d89e0f1a2b34"
BACKEND = Path(__file__).parents[1]
NOW = datetime(2026, 12, 1, tzinfo=UTC)
SERVER = os.getenv("PRESCRIPTA_TEST_DATABASE_URL", "")


@pytest.fixture(params=["sqlite", "postgresql"])
def url(request, tmp_path) -> Iterator[str]:
    if request.param == "sqlite":
        yield f"sqlite:///{(tmp_path / 'v131.db').as_posix()}"
        return
    if not SERVER.startswith("postgresql"):
        pytest.skip("Precisa de PRESCRIPTA_TEST_DATABASE_URL.")
    origin = sa.make_url(SERVER)
    name = f"{origin.database}_migration"
    admin = sa.create_engine(origin, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.exec_driver_sql(f'DROP DATABASE IF EXISTS "{name}"')
        connection.exec_driver_sql(f'CREATE DATABASE "{name}"')
    yield origin.set(database=name).render_as_string(hide_password=False)
    with admin.connect() as connection:
        connection.exec_driver_sql(f'DROP DATABASE "{name}" WITH (FORCE)')
    admin.dispose()


def _run(url: str, *args: str) -> None:
    _alembic(
        BACKEND,
        os.environ
        | {
            "PRESCRIPTA_ENV": "test",
            "PRESCRIPTA_AUTO_SEED": "false",
            "PRESCRIPTA_DATABASE_URL": url,
        },
        *args,
    )


def _fill(engine: sa.Engine) -> None:
    metadata = sa.MetaData()
    metadata.reflect(engine)
    with engine.begin() as connection:

        def insert(name: str, /, **values) -> None:
            table = metadata.tables[name]
            filler = {
                column.name: _filler(column, NOW)
                for column in table.columns
                if not column.nullable and not column.primary_key and column.name not in values
            }
            connection.execute(table.insert().values(**filler, **values))

        for number, institution in ((4, "clinica-a"), (9, "clinica-b")):
            insert(
                "users",
                id=number,
                email=f"pessoa{number}@test.local",
                hashed_password=f"hash-{number}",
                mfa_enabled=number == 9,
                mfa_secret_encrypted="cifrado" if number == 9 else None,
                institution_id=institution,
            )
            insert("audit_events", id=number, user_id=number, action="patient.create", details={})
        insert("mfa_recovery_codes", user_id=9, code_hash="a" * 64)
        insert("consent_records", id=3)
        insert("clinical_import_batches", id=1, consent_id=3, institution_id="clinica-b")
        insert("patients", id=1, name="Pessoa Fictícia", institution_id="sem-usuarios")
        insert(
            "audit_events", id=20, action="auth.failed", details={"institution_id": "clinica-b"}
        )
        insert("audit_events", id=21, action="auth.failed", details={})


def _check_new(engine: sa.Engine) -> None:
    with engine.connect() as connection:

        def rows(statement: str) -> list[tuple]:
            return [tuple(row) for row in connection.exec_driver_sql(statement).all()]

        assert rows("SELECT id FROM institutions ORDER BY id") == [
            ("clinica-a",), ("clinica-b",), ("sem-usuarios",)
        ]  # fmt: skip
        assert rows("SELECT DISTINCT plan, status FROM institutions") == [("complete", "active")]
        assert rows(
            "SELECT u.id, i.id, i.email, i.hashed_password, i.mfa_secret_encrypted FROM users u "
            "JOIN identities i ON i.id = u.identity_id ORDER BY u.id"
        ) == [
            (4, 4, "pessoa4@test.local", "hash-4", None),
            (9, 9, "pessoa9@test.local", "hash-9", "cifrado"),
        ]
        # A versão anterior não tinha troca: a senha foi escolhida por quem administrava.
        assert rows("SELECT COUNT(*) FROM identities WHERE NOT password_set_by_other") == [(0,)]
        assert rows("SELECT identity_id, code_hash FROM mfa_recovery_codes") == [(9, "a" * 64)]
        assert rows("SELECT id, institution_id FROM consent_records") == [(3, "clinica-b")]
        assert rows("SELECT id, institution_id FROM audit_events ORDER BY id") == [
            (4, "clinica-a"), (9, "clinica-b"), (20, "clinica-b"), (21, None)
        ]  # fmt: skip


def test_upgrade_keeps_accounts_and_audit_and_downgrade_restores_them(url: str) -> None:
    _run(url, "upgrade", BEFORE)
    engine = sa.create_engine(url)
    _fill(engine)
    _run(url, "upgrade", "head")
    _check_new(engine)
    with engine.begin() as connection:
        # A sequência continua depois das contas copiadas.
        created = connection.exec_driver_sql(
            "INSERT INTO identities (email, hashed_password, mfa_enabled, created_at) "
            "VALUES ('nova@test.local', 'x', false, CURRENT_TIMESTAMP) RETURNING id"
        ).scalar_one()
        assert created > 9
        connection.exec_driver_sql(
            "INSERT INTO audit_events (id, action, resource_type, institution_id, details, "
            "created_at) VALUES (30, 'organization.status_changed', 'organization', 'clinica-a', "
            "'{\"to\": \"suspended\"}', CURRENT_TIMESTAMP)"
        )
    _run(url, "downgrade", BEFORE)
    with engine.connect() as connection:
        # A versão anterior mostra a todas as instituições o evento sem autoria e sem dona.
        details = connection.exec_driver_sql(
            "SELECT CAST(details AS TEXT) FROM audit_events WHERE id = 30"
        ).scalar_one()
        assert json.loads(details) == {"to": "suspended", "institution_id": "clinica-a"}
        users = connection.exec_driver_sql(
            "SELECT id, email, hashed_password, mfa_secret_encrypted FROM users ORDER BY id"
        ).all()
        codes = connection.exec_driver_sql("SELECT user_id, code_hash FROM mfa_recovery_codes")
        assert [tuple(row) for row in users] == [
            (4, "pessoa4@test.local", "hash-4", None),
            (9, "pessoa9@test.local", "hash-9", "cifrado"),
        ]
        assert [tuple(row) for row in codes] == [(9, "a" * 64)]
    _run(url, "upgrade", "head")
    engine.dispose()


def test_downgrade_refuses_to_lose_a_second_membership(url: str) -> None:
    _run(url, "upgrade", BEFORE)
    engine = sa.create_engine(url)
    _fill(engine)
    _run(url, "upgrade", "head")
    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE users SET identity_id = 4 WHERE id = 9")
    with pytest.raises(AssertionError, match="mais de uma organiza"):
        _run(url, "downgrade", BEFORE)
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT COUNT(*) FROM users").scalar_one() == 2
    engine.dispose()


def test_an_old_local_file_opens_in_the_new_version(tmp_path, monkeypatch) -> None:
    """O arquivo local do modo demonstração não passa pelo Alembic."""

    url = f"sqlite:///{(tmp_path / 'local.db').as_posix()}"
    _run(url, "upgrade", BEFORE)
    engine = sa.create_engine(url)
    _fill(engine)
    monkeypatch.setattr(session_module, "engine", engine)
    monkeypatch.setattr(
        session_module, "settings", replace(session_module.settings, database_url=url)
    )
    for _ in range(2):  # Abrir de novo não repete nada.
        session_module.init_db()
        _check_new(engine)
    columns = {column["name"] for column in sa.inspect(engine).get_columns("users")}
    assert not columns & {"hashed_password", "mfa_enabled", "mfa_secret_encrypted"}
    engine.dispose()
