"""A base do banco sobe, desce e confere com os modelos; arquivo de outra versão é recusado."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa

from app.database import session as session_module

BACKEND = Path(__file__).parents[1]
NOW = datetime(2026, 12, 1, tzinfo=UTC)
SERVER = os.getenv("PRESCRIPTA_TEST_DATABASE_URL", "")


@pytest.fixture(params=["sqlite", "postgresql"])
def url(request, tmp_path) -> Iterator[str]:
    if request.param == "sqlite":
        yield f"sqlite:///{(tmp_path / 'migration.db').as_posix()}"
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
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=os.environ
        | {
            "PRESCRIPTA_ENV": "test",
            "PRESCRIPTA_AUTO_SEED": "false",
            "PRESCRIPTA_DATABASE_URL": url,
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr


def _insert(engine: sa.Engine, name: str, **values: object) -> None:
    metadata = sa.MetaData()
    metadata.reflect(engine, only=[name])
    table = metadata.tables[name]
    filler = {str: "x", int: 0, float: 0.0, bool: False, datetime: NOW}
    row = {
        column.name: {}
        if isinstance(column.type, sa.JSON)
        else filler[column.type.python_type]
        for column in table.columns
        if not column.nullable and column.server_default is None
    }
    with engine.begin() as connection:
        connection.execute(table.insert().values(row | values))


def test_the_schema_goes_up_down_and_matches_the_models(url: str) -> None:
    _run(url, "upgrade", "head")
    engine = sa.create_engine(url)
    assert set(session_module.Base.metadata.tables) < set(sa.inspect(engine).get_table_names())
    _run(url, "downgrade", "base")
    assert sa.inspect(engine).get_table_names() == ["alembic_version"]
    _run(url, "upgrade", "head")
    _run(url, "check")
    engine.dispose()


def test_a_database_of_another_version_is_refused_untouched(url: str) -> None:
    engine = sa.create_engine(url)
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE alembic_version (version_num VARCHAR(32))")
        connection.exec_driver_sql("INSERT INTO alembic_version VALUES ('3a4b5c6d7e8f')")
    completed = subprocess.run(
        [sys.executable, "-m", "app.cli.database"],
        cwd=BACKEND,
        env=os.environ | {"PRESCRIPTA_ENV": "test", "PRESCRIPTA_DATABASE_URL": url},
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert completed.returncode == 1
    assert "outra vers" in completed.stderr and "Traceback" not in completed.stderr
    assert sa.inspect(engine).get_table_names() == ["alembic_version"]
    engine.dispose()


def test_nobody_but_the_patient_enters_without_a_basis_and_an_end(url: str) -> None:
    """A regra também está no banco: um caminho novo não consegue abrir acesso sem prazo."""

    _run(url, "upgrade", "head")
    engine = sa.create_engine(url)
    _insert(engine, "institutions", id="demo")
    _insert(engine, "identities", id=1)
    _insert(engine, "users", id=1, institution_id="demo", identity_id=1)
    _insert(engine, "patients", id=1, institution_id="demo")
    _insert(engine, "portal_accounts", id=1, institution_id="demo", login_sha256="a" * 64)
    link = {
        "institution_id": "demo",
        "account_id": 1,
        "patient_id": 1,
        "created_by_user_id": 1,
        "relation": "legal_representative",
        "scopes": [],
    }
    for number, limits in enumerate(
        ({}, {"basis": "Documento conferido"}, {"valid_until": NOW}), start=1
    ):
        with pytest.raises(sa.exc.IntegrityError, match="ck_portal_link"):
            _insert(engine, "portal_links", id=number, **link, **limits)
    _insert(
        engine, "portal_links", id=9, **link, basis="Documento conferido", valid_until=NOW
    )
    engine.dispose()


def _open(monkeypatch, path: Path) -> sa.Engine:
    engine = session_module.build_engine(f"sqlite:///{path.as_posix()}")
    monkeypatch.setattr(session_module, "engine", engine)
    session_module.init_db()
    return engine


@pytest.mark.parametrize(
    "difference",
    [
        ("ALTER TABLE institutions DROP COLUMN country", "DROP TABLE webhook_deliveries"),
        # A v1.9.0 tinha tudo o que a v2.0.0 tem, e mais colunas obrigatórias.
        ("ALTER TABLE data_quality_runs ADD COLUMN scope_status VARCHAR(40) NOT NULL DEFAULT 'x'",),
        ("CREATE TABLE covariate_definitions (id INTEGER PRIMARY KEY)",),
    ],
    ids=["falta", "coluna-a-mais", "tabela-a-mais"],
)
def test_a_local_file_from_another_version_is_refused_and_left_as_it_was(
    tmp_path: Path, monkeypatch, difference: tuple[str, ...]
) -> None:
    path = tmp_path / "local.db"
    engine = _open(monkeypatch, path)
    with engine.begin() as connection:
        for statement in difference:
            connection.exec_driver_sql(statement)
    engine.dispose()
    before = path.read_bytes()
    with pytest.raises(RuntimeError, match="reset-demo") as refused:
        _open(monkeypatch, path)
    assert "local.db" in str(refused.value)
    assert path.read_bytes() == before


def test_a_local_file_from_this_version_opens_again(tmp_path: Path, monkeypatch) -> None:
    for _ in range(2):
        _open(monkeypatch, tmp_path / "local.db").dispose()


def test_a_local_file_from_v2_0_gains_what_is_new_and_keeps_its_data(
    tmp_path: Path, monkeypatch
) -> None:
    path = tmp_path / "local.db"
    engine = _open(monkeypatch, path)
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE calendar_feeds")
        connection.exec_driver_sql("DROP TABLE account_mails")
        connection.exec_driver_sql("DROP TABLE identity_tokens")
        connection.exec_driver_sql("DROP TABLE identity_logins")
        for table in ("identities", "portal_accounts"):
            connection.exec_driver_sql(f"ALTER TABLE {table} DROP COLUMN email_confirmed_at")
    _insert(
        engine, "identities", id=1, email="quem@ja.usava", hashed_password="x", created_at=NOW
    )
    engine.dispose()
    # Parado no meio, com uma coluna já criada: abrir de novo termina o que faltou.
    half = sa.create_engine(f"sqlite:///{path.as_posix()}")
    with half.begin() as connection:
        connection.exec_driver_sql("ALTER TABLE identities ADD COLUMN email_confirmed_at DATETIME")
    half.dispose()
    engine = _open(monkeypatch, path)
    with engine.connect() as connection:
        kept = connection.exec_driver_sql("SELECT email, email_confirmed_at FROM identities")
        assert kept.all() == [("quem@ja.usava", None)]
    found = sa.inspect(engine)
    assert found.has_table("calendar_feeds")
    assert "email_confirmed_at" in {item["name"] for item in found.get_columns("portal_accounts")}
    engine.dispose()
