"""Os dados da v1.9.0 chegam inteiros à v2, ou nada chega.

`fixtures/v1.9.0.sql.gz` é um banco fictício criado pelo código da tag v1.9.0. O cabeçalho dele diz
como.
"""

from __future__ import annotations

import gzip
import importlib.util
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import conftest
import psycopg
import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from psycopg import sql

from app.cli.database import ensure_runtime_role
from app.core import security
from app.core.config import settings
from app.main import app
from app.services.ai_settings import AISecretService
from app.services.canonical_json import canonical_sha256
from app.services.webhook_service import unseal

BACKEND = Path(__file__).parents[1]
SCRIPT = BACKEND.parent / "scripts" / "transfer_from_1_9.py"
FIXTURE = Path(__file__).parent / "fixtures" / "v1.9.0.sql.gz"
GUIDE = BACKEND.parent / "docs" / "operations" / "upgrade-from-1-9.md"
SERVER = os.getenv("PRESCRIPTA_TEST_DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not SERVER.startswith("postgresql"), reason="Precisa de PRESCRIPTA_TEST_DATABASE_URL."
)


def _guide_sql() -> list[str]:
    """O que o guia manda rodar na cópia da origem é o que os testes rodam."""

    return re.findall(r"```sql\n(.*?)```", GUIDE.read_text("utf-8"), re.S)


def _load():
    spec = importlib.util.spec_from_file_location("transfer_from_1_9", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@dataclass(frozen=True)
class Database:
    url: sa.URL

    def connect(self) -> psycopg.Connection:
        return psycopg.connect(
            host=self.url.host,
            port=self.url.port,
            user=self.url.username,
            password=self.url.password,
            dbname=self.url.database,
            autocommit=True,
        )

    def run(self, *statements: str) -> None:
        with self.connect() as connection:
            for statement in statements:
                connection.execute(statement)

    def all(self, query: str | sql.Composed) -> list[tuple]:
        with self.connect() as connection:
            return connection.execute(query).fetchall()

    def one(self, query: str) -> Any:
        return self.all(query)[0][0]

    def tables(self) -> dict[str, list[str]]:
        found: dict[str, list[str]] = {}
        for table, column in self.all(
            "SELECT table_name, column_name FROM information_schema.columns JOIN "
            "information_schema.tables USING (table_schema, table_name) "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' ORDER BY ordinal_position"
        ):
            found.setdefault(table, []).append(column)
        return found

    def digests(self, chosen: dict[str, list[str]]) -> dict[str, tuple[int, str | None]]:
        """Conta e resume no servidor, por outro caminho que não o do comando."""

        found = {}
        with self.connect() as connection:
            connection.execute("SET timezone = 'UTC'")
            for table, columns in chosen.items():
                row = sql.SQL("md5(ROW({})::text)").format(
                    sql.SQL(", ").join(map(sql.Identifier, columns))
                )
                found[table] = connection.execute(
                    sql.SQL("SELECT count(*), md5(string_agg({}, '' ORDER BY {})) FROM {}").format(
                        row, row, sql.Identifier(table)
                    )
                ).fetchone()
        return found

    def rows(self) -> dict[str, int]:
        counts = self.digests({name: cols[:1] for name, cols in self.tables().items()})
        return {name: total for name, (total, _) in counts.items() if total}


def _server() -> Database:
    return Database(sa.make_url(SERVER))


def _database(name: str) -> Database:
    return Database(_server().url.set(database=f"{_server().url.database}_{name}"))


def _create(database: Database, template: Database | None = None) -> None:
    _drop(database)
    source = f' TEMPLATE "{template.url.database}"' if template else ""
    _server().run(f'CREATE DATABASE "{database.url.database}"{source}')


def _drop(database: Database) -> None:
    _server().run(f'DROP DATABASE IF EXISTS "{database.url.database}" WITH (FORCE)')


@pytest.fixture(scope="module")
def templates() -> Iterator[tuple[Database, Database]]:
    old, new = _database("xfer_old"), _database("xfer_new")
    _create(old)
    old.run(gzip.decompress(FIXTURE.read_bytes()).decode())
    _create(new)
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env=os.environ
        | {
            "PRESCRIPTA_ENV": "test",
            "PRESCRIPTA_DATABASE_URL": new.url.render_as_string(hide_password=False),
        },
        check=True,
        capture_output=True,
    )
    owner = sa.create_engine(new.url)
    ensure_runtime_role(owner, conftest.RUNTIME_PASSWORD, conftest.RUNTIME_ROLE)
    owner.dispose()
    yield old, new
    _drop(old)
    _drop(new)


@dataclass
class Move:
    source: Database
    target: Database
    tool: Any
    report_path: Path
    capsys: Any
    output: str = ""

    def __call__(self, *options: str) -> int:
        code = self.tool.main(
            ["--report", str(self.report_path), "--runtime-role", conftest.RUNTIME_ROLE, *options]
        )
        captured = self.capsys.readouterr()
        self.output = captured.out + captured.err
        return code

    @property
    def report(self) -> dict[str, Any]:
        return json.loads(self.report_path.read_text("utf-8"))

    @property
    def target_rows(self) -> dict[str, int]:
        return {name: total for name, total in self.target.rows().items() if name != VERSION}

    def refused(self, *words: str, options: tuple[str, ...] = ()) -> None:
        """Recusa antes de gravar: diz o motivo e deixa o destino como estava."""

        before = self.target_rows
        assert self(*options) == 1, self.output
        for word in words:
            assert word in self.output
        assert self.report["status"] == "refused"
        assert self.target_rows == before


VERSION = "alembic_version"


@pytest.fixture
def move(templates, tmp_path, monkeypatch, capsys) -> Iterator[Move]:
    source, target = _database("xfer_a"), _database("xfer_b")
    _create(source, templates[0])
    _create(target, templates[1])
    # A própria demonstração da v1.9.0 grava resumos sem origem registrada. O guia resolve na cópia.
    source.run(_guide_sql()[0])
    for name, database in (("SOURCE", source), ("TARGET", target)):
        monkeypatch.setenv(
            f"PRESCRIPTA_TRANSFER_{name}_URL", database.url.render_as_string(hide_password=False)
        )
    yield Move(source, target, _load(), tmp_path / "report.json", capsys)
    _drop(source)
    _drop(target)


def _common(move: Move) -> dict[str, list[str]]:
    target = move.target.tables()
    return {
        table: [name for name in columns if name in target[table]]
        for table, columns in move.source.tables().items()
        if table in target and table != VERSION
    }


def test_everything_arrives_and_the_source_stays_as_it_was(move: Move) -> None:
    whole = move.source.tables()
    before = move.source.digests(whole)

    assert move() == 0, move.output

    assert move.source.digests(whole) == before
    common = _common(move)
    # O retrato da checagem muda de formato e tem teste próprio.
    changed = {"clinical_snapshot", "snapshot_hash"}
    common["prescription_audits"] = [
        name for name in common["prescription_audits"] if name not in changed
    ]
    sent, arrived = move.source.digests(common), move.target.digests(common)
    assert arrived == sent
    assert {
        "identities", "users", "institutions", "consent_records", "patient_document_files",
        "audit_events", "clinical_records", "clinical_record_addenda", "clinic_appointments",
        "clinic_idempotency", "cds_idempotency", "finance_entries", "stock_movements",
        "decision_overrides", "webhooks", "ai_provider_credentials",
    } <= {name for name, (total, _) in arrived.items() if total}  # fmt: skip

    report = move.report
    assert report["status"] == "transferred"
    assert (report["source_version"], report["target_version"]) == (
        "3a4b5c6d7e8f",
        move.target.one("SELECT version_num FROM alembic_version"),
    )
    assert {item["table"]: item["rows"] for item in report["tables"]} == {
        name: total for name, (total, _) in arrived.items()
    }
    assert all(len(item["sha256"]) == 64 for item in report["tables"])


def test_new_rows_continue_from_the_old_numbers(move: Move) -> None:
    """O número de um registro apagado continua na auditoria e não pode ir para outro."""

    move.source.run("SELECT setval('patients_id_seq', 900)", "SELECT setval('users_id_seq', 1)")
    assert move() == 0, move.output
    assert move.target.one("SELECT nextval('patients_id_seq')") == 901
    highest = move.target.one("SELECT max(id) FROM users")
    assert move.target.one("SELECT nextval('users_id_seq')") == highest + 1


def test_check_does_everything_and_keeps_nothing(move: Move) -> None:
    assert move("--check") == 0, move.output
    assert move.report["status"] == "checked"
    assert sum(item["rows"] for item in move.report["tables"]) > 500
    assert move.target_rows == {}
    assert move.target.one("SELECT nextval('patients_id_seq')") == 1


def test_an_interruption_leaves_nothing_and_the_next_try_works(move: Move, monkeypatch) -> None:
    copy, done = move.tool.copy_table, []

    def cut(source, target, *rest):
        if len(done) == 60:
            move.target.run(f"SELECT pg_terminate_backend({target.info.backend_pid})")
        done.append(1)
        return copy(source, target, *rest)

    monkeypatch.setattr(move.tool, "copy_table", cut)
    assert move() == 1
    assert len(done) == 61 and move.report["status"] == "failed"
    assert move.target_rows == {}

    monkeypatch.setattr(move.tool, "copy_table", copy)
    assert move() == 0, move.output


def test_a_connection_lost_at_the_last_step_does_not_claim_either_result(
    move: Move, monkeypatch
) -> None:
    work = move.tool.Transfer.run

    def cut(self) -> None:
        work(self)
        move.target.run(f"SELECT pg_terminate_backend({self.target.info.backend_pid})")

    monkeypatch.setattr(move.tool.Transfer, "run", cut)
    assert move() == 1
    assert "Rode de novo" in move.output and "Nada foi gravado" not in move.output
    assert move.target_rows == {}


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE alembic_version SET version_num = 'f0a1b2c3d4e5'",
        "UPDATE alembic_version SET version_num = 'a20000000000'",
        "DELETE FROM alembic_version",
        "INSERT INTO alembic_version VALUES ('f0a1b2c3d4e5')",
        "DROP TABLE alembic_version",
    ],
    ids=["outra", "já é v2", "vazia", "duas", "sem tabela"],
)
def test_only_the_last_1_x_version_is_accepted(move: Move, change: str) -> None:
    move.source.run(change)
    move.refused("v1.9.0")


@pytest.mark.parametrize(
    "change",
    ["UPDATE alembic_version SET version_num = '3a4b5c6d7e8f'", "DROP TABLE alembic_version"],
)
def test_the_target_must_be_at_the_head_of_this_code(move: Move, change: str) -> None:
    move.target.run(change)
    move.refused("app.cli.database")


@pytest.mark.parametrize(
    "row",
    [
        "INSERT INTO billing_events (provider, event_id, kind, attempts, repeats, received_at) "
        "VALUES ('x', 'x', 'x', 0, 0, now())",
        "INSERT INTO login_throttles VALUES ('x', 1, now(), null)",
    ],
)
def test_a_target_with_any_data_is_refused(move: Move, row: str) -> None:
    move.target.run(row)
    move.refused(row.split()[2], "vazio")


def test_source_and_target_must_differ(move: Move, monkeypatch) -> None:
    monkeypatch.setenv(
        "PRESCRIPTA_TRANSFER_TARGET_URL", os.environ["PRESCRIPTA_TRANSFER_SOURCE_URL"]
    )
    move.refused("mesmo banco")


UNSCOPED = """
INSERT INTO data_quality_runs
  (id, institution_id, ruleset_version, scope_status, status, summary, content_hash,
   executed_by_user_id, executed_at)
VALUES ('sem-estudo', 'demo', 'antiga', 'legacy_unscoped', 'completed', '{}', 'x', 1, now())
"""


def test_an_empty_value_where_v2_requires_one_is_counted_before_copying(move: Move) -> None:
    move.source.run(
        UNSCOPED,
        "UPDATE medication_counseling_summaries "
        "SET source_hash = NULL WHERE source_hash = 'sem registro'",
    )
    move.refused(
        "data_quality_runs.study_id: 1",
        "data_quality_runs.cohort_run_id: 1",
        "medication_counseling_summaries.source_hash: 3",
    )
    assert {
        "table": "data_quality_runs",
        "column": "study_id",
        "nulls": 1,
    } in move.report["empty_required"]
    # Nem com a aceitação de valores perdidos: aqui faltaria inventar um.
    move.refused("data_quality_runs.study_id", options=("--accept-dropped",))

    move.source.run(*_guide_sql())
    assert move() == 0, move.output
    kept = "SELECT count(*) FROM data_quality_runs"
    assert move.target.one(kept) == move.source.one(kept) == 2


def test_a_name_that_v2_can_still_show_does_not_stop_the_transfer(move: Move) -> None:
    assert move.source.one("SELECT count(user_email) FROM audit_events") == 1
    assert move() == 0, move.output
    dropped = {(item["table"], item["column"]): item for item in move.report["dropped"]}
    assert dropped["audit_events", "user_email"] == {
        "table": "audit_events", "column": "user_email", "rows": 1, "lost": 0,
    }  # fmt: skip
    assert dropped["prescription_audits", "dose_mg"]["rows"] == 3
    assert dropped["prescription_audits", "dose_mg"]["lost"] == 0


@pytest.mark.parametrize(
    ("change", "what"),
    [
        (
            "UPDATE audit_events SET user_name = 'Nome antigo' WHERE user_name IS NOT NULL",
            "audit_events.user_name: 1",
        ),
        (
            "UPDATE prescription_audits SET dose_input = '{}' WHERE id = 1",
            "prescription_audits.dose_mg: 1",
        ),
        (
            "INSERT INTO covariate_definitions SELECT 'c', id, institution_id, 'Idade', '{}', "
            "'x', 'draft', 1 FROM research_studies LIMIT 1",
            "covariate_definitions: 1",
        ),
        (
            "ALTER TABLE patients ADD COLUMN apelido text DEFAULT 'nenhum'; "
            "UPDATE patients SET apelido = 'Bentinho' WHERE id = 3",
            "patients.apelido: 1",
        ),
    ],
    ids=["nome que mudou", "dose só no campo antigo", "tabela que acabou", "coluna desconhecida"],
)
def test_what_v2_cannot_hold_needs_an_explicit_acceptance(
    move: Move, change: str, what: str
) -> None:
    move.source.run(change)
    move.refused(what, "--accept-dropped")
    assert move("--accept-dropped") == 0, move.output
    assert what in move.output


def test_columns_that_only_v2_has_take_a_default_or_stop(move: Move) -> None:
    move.target.run(
        "ALTER TABLE patients ADD COLUMN note text",
        "ALTER TABLE patients ADD COLUMN origin text NOT NULL DEFAULT 'transferido'",
    )
    # Obrigatória, sem padrão no banco e com padrão no modelo.
    move.source.run("ALTER TABLE medications DROP COLUMN override_allowed")
    assert move() == 0, move.output
    assert move.target.all("SELECT DISTINCT note, origin FROM patients") == [(None, "transferido")]
    assert move.target.all("SELECT DISTINCT override_allowed FROM medications") == [(False,)]
    assert {"table": "patients", "column": "origin", "filled_by": "database"} in move.report["new"]


def test_a_required_column_without_a_default_stops_before_copying(move: Move) -> None:
    move.target.run(
        "ALTER TABLE patients ADD COLUMN must text NOT NULL",
        # Sem linhas para copiar, não falta nada.
        "ALTER TABLE revoked_access_tokens ADD COLUMN must text NOT NULL",
    )
    # Horário é padrão do modelo, mas inventar um para dado antigo seria falso.
    move.source.run("ALTER TABLE audit_events DROP COLUMN created_at")
    move.refused("patients.must", "audit_events.created_at")
    assert "revoked_access_tokens" not in move.output


def test_a_rule_that_old_data_breaks_cancels_without_showing_the_row(move: Move) -> None:
    move.target.run("ALTER TABLE patients ADD CONSTRAINT ck_short CHECK (length(name) < 12)")
    assert move() == 1
    assert "ck_short" in move.output
    assert "Demonstração" not in move.output + json.dumps(move.report, ensure_ascii=False)
    assert move.target_rows == {}


def test_rows_that_point_to_each_other_arrive(move: Move) -> None:
    for database in (move.source, move.target):
        database.run(
            "CREATE TABLE loop_a (id int PRIMARY KEY, b int NOT NULL, up int REFERENCES loop_a)",
            "CREATE TABLE loop_b (id int PRIMARY KEY, a int NOT NULL REFERENCES loop_a)",
            "ALTER TABLE loop_a ADD CONSTRAINT back FOREIGN KEY (b) REFERENCES loop_b "
            "DEFERRABLE INITIALLY DEFERRED",
            f'GRANT SELECT ON loop_a, loop_b TO "{conftest.RUNTIME_ROLE}"',
        )
    move.source.run(
        "INSERT INTO loop_a VALUES (1, 1, 2), (2, 1, NULL); INSERT INTO loop_b VALUES (1, 2)"
    )
    move.target.run("ALTER TABLE loop_a ALTER CONSTRAINT back NOT DEFERRABLE")
    rules = "SELECT conname, condeferrable, convalidated FROM pg_constraint ORDER BY oid"
    before = move.target.all(rules)
    assert move() == 0, move.output
    assert move.target.all("SELECT * FROM loop_a ORDER BY id") == [(1, 1, 2), (2, 1, None)]
    assert move.target.all(rules) == before


def test_a_row_changed_on_the_way_cancels_everything(move: Move) -> None:
    move.target.run(
        "CREATE FUNCTION meddle() RETURNS trigger LANGUAGE plpgsql AS "
        "$$ BEGIN NEW.name := upper(NEW.name); RETURN NEW; END $$",
        "CREATE TRIGGER meddle BEFORE INSERT ON patients FOR EACH ROW EXECUTE FUNCTION meddle()",
    )
    assert move() == 1
    assert "patients" in move.output
    assert move.target_rows == {}


@pytest.mark.parametrize(
    "change",
    [
        "ALTER TABLE patients DISABLE ROW LEVEL SECURITY",
        "ALTER POLICY institution_isolation ON patients USING (true)",
    ],
)
def test_the_separation_between_clinics_must_be_working_at_the_end(move: Move, change: str) -> None:
    move.target.run(change)
    assert move() == 1
    assert "entre clínicas" in move.output or "política de linha" in move.output
    assert move.target_rows == {}


def test_without_the_common_user_nothing_starts(move: Move) -> None:
    move.refused(
        "PRESCRIPTA_RUNTIME_DATABASE_PASSWORD", options=("--runtime-role", "xfer_no_such_role")
    )


def test_a_common_user_known_only_from_another_database_is_not_enough(move: Move) -> None:
    # No mesmo servidor, o usuário da 1.x já existe antes de o banco da v2 ser preparado.
    move.target.run(
        f'REVOKE ALL ON ALL TABLES IN SCHEMA public FROM "{conftest.RUNTIME_ROLE}"',
    )
    move.refused("PRESCRIPTA_RUNTIME_DATABASE_PASSWORD")


def test_nothing_personal_or_secret_is_shown(move: Move, monkeypatch) -> None:
    assert move() == 0
    shown = move.output + json.dumps(move.report, ensure_ascii=False)
    for text in ("prescripta.local", "Ana Exemplo", "Bento", "argon2", _server().url.password):
        assert text not in shown
    wrong = move.source.url.set(password="senha-errada-123", username="xfer_ninguem")
    monkeypatch.setenv("PRESCRIPTA_TRANSFER_SOURCE_URL", wrong.render_as_string(False))
    assert move() == 1
    assert "senha-errada-123" not in move.output and "Traceback" not in move.output


@pytest.fixture
def v2(move: Move, monkeypatch) -> Iterator[Callable[..., Any]]:
    """A API de verdade sobre o banco transferido, com o usuário comum e as políticas de linha."""

    assert move() == 0, move.output
    engine = sa.create_engine(
        move.target.url.set(username=conftest.RUNTIME_ROLE, password=conftest.RUNTIME_PASSWORD)
    )
    monkeypatch.setattr(conftest, "runtime_engine", engine)
    client = TestClient(app)

    def call(who: str, method: str, path: str, *, code: str | None = None, **extra: Any):
        login = {"email": f"{who}@prescripta.local", "password": f"{who.capitalize()}@12345"}
        answer = client.post("/api/auth/login", json=login | ({"mfa_code": code} if code else {}))
        assert answer.status_code == 200, answer.text
        extra.setdefault("headers", {})["Authorization"] = f"Bearer {answer.json()['access_token']}"
        return client.request(method, f"/api{path}", **extra)

    yield call
    engine.dispose()


def test_v2_opens_what_was_transferred(move: Move, v2) -> None:
    found = {item["name"]: item["id"] for item in v2("medico", "GET", "/patients").json()}
    assert set(found) == {"Ana Exemplo", "Carlos Demonstração", "Bento Fictício"}
    patient = v2("medico", "GET", f"/patients/{found['Bento Fictício']}").json()
    assert (patient["birth_date"], patient["allergies"]) == ("1958-03-02", ["dipirona"])
    timeline = v2("medico", "GET", f"/patients/{found['Ana Exemplo']}/care-timeline")
    assert timeline.status_code == 200 and timeline.json()
    record = v2("fisioterapia", "GET", "/records/1").json()
    assert record["status"] == "signed"
    events = v2("admin", "GET", "/audit?page_size=100").json()["items"]
    assert "Admin Prescripta" in {item["user_name"] for item in events}


def test_v2_reads_a_check_made_in_1_9(move: Move, v2) -> None:
    """A v1.9.0 gravava o resultado com outro nome; a v2 falharia ao abrir qualquer checagem."""

    for number in (1, 2, 3):
        report = v2("medico", "POST", f"/reports/prescriptions/{number}/pdf")
        assert report.status_code == 200 and report.content.startswith(b"%PDF")
    said = v2("medico", "POST", "/prescriptions/explain", json={"audit_id": 2}).json()
    assert (said["prescription_status"], said["risk_level"]) == ("bloqueado", "critico")

    query = "SELECT id, clinical_snapshot, snapshot_hash FROM prescription_audits ORDER BY id"
    for (_, old, old_hash), (_, new, new_hash) in zip(
        move.source.all(query), move.target.all(query), strict=True
    ):
        assert new.pop("converted_from") == {"version": "1.9.0", "snapshot_hash": old_hash}
        assert new.pop("result") == old.pop("legacy_result")
        assert new == old
        assert new_hash != old_hash
    assert move.report["decisions"] == {"converted": 3, "left_as_they_were": 0}


def test_a_check_altered_in_the_source_stays_altered(move: Move) -> None:
    """Calcular outro resumo esconderia a alteração."""

    move.source.run(
        "UPDATE prescription_audits SET clinical_snapshot = "
        "replace(clinical_snapshot::text, 'bloqueado', 'aprovado')::json WHERE id = 2"
    )
    assert move() == 0, move.output
    query = "SELECT clinical_snapshot::text, snapshot_hash FROM prescription_audits WHERE id = 2"
    assert move.target.all(query) == move.source.all(query)
    assert move.report["decisions"] == {"converted": 2, "left_as_they_were": 1}
    assert "integridade" in move.output


def test_a_check_older_than_1_3_keeps_no_as_unknown(move: Move) -> None:
    """Antes da 1.3.0, `false` em hipertensão não distinguia "não tem" de "não informado"."""

    snapshot = move.source.one("SELECT clinical_snapshot FROM prescription_audits WHERE id = 1")
    del snapshot["patient"]["clinical_states"]
    snapshot["patient"] |= {"hypertension": False, "diabetes": True}
    with move.source.connect() as connection:
        connection.execute(
            "UPDATE prescription_audits SET clinical_snapshot = %s, snapshot_hash = %s WHERE id = "
            "1",
            (json.dumps(snapshot), canonical_sha256(snapshot)),
        )
    assert move() == 0, move.output
    states = move.target.one(
        "SELECT clinical_snapshot->'patient'->'clinical_states' "
        "FROM prescription_audits WHERE id = 1"
    )
    assert (states["hypertension"], states["diabetes"]) == ("unknown", "present")


def test_passwords_second_factor_and_sealed_keys_still_work(move: Move, v2) -> None:
    sealed = move.target.one(
        "SELECT mfa_secret_encrypted FROM identities WHERE email = 'anestesia@prescripta.local'"
    )
    secret = security._sensitive_fernet().decrypt(sealed.encode()).decode()
    code = _totp(secret)
    assert v2("anestesia", "GET", "/patients", code=code).status_code == 200
    assert unseal(move.target.one("SELECT secret_encrypted FROM webhooks"), None)
    key = replace(settings, config_encryption_key="chave-ficticia-de-configuracao-v19")
    stored = move.target.one("SELECT encrypted_api_key FROM ai_provider_credentials")
    assert AISecretService(key).decrypt(stored) == "chave-ficticia-sem-valor"


def _totp(secret: str) -> str:
    import base64
    import hashlib
    import hmac
    import struct
    import time

    digest = hmac.new(
        base64.b32decode(secret), struct.pack(">Q", int(time.time() // 30)), hashlib.sha1
    ).digest()
    at = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[at : at + 4])[0] & 0x7FFFFFFF) % 10**6:06d}"


def test_an_outside_request_repeated_after_the_transfer_is_not_answered_twice(
    move: Move, v2
) -> None:
    """O pedido de CDS mudou de formato: a chave antiga recusa, não devolve resposta velha."""

    request = {
        "patient": {"age": 50, "weight_kg": 70},
        "medication_request": {
            "medication_id": 4,
            "dose": {
                "amount": 500, "amount_unit": "mg", "frequency_per_day": 3, "duration_value": 5,
                "duration_unit": "day", "route": "oral",
            },
        },
        "allergies": [], "conditions": [], "current_medications": [], "persist": False,
    }  # fmt: skip
    answer = v2(
        "medico",
        "POST",
        "/cds/prescription-check",
        json=request,
        headers={"Idempotency-Key": "v19-cds-chave-0001"},
    )
    assert answer.status_code == 409


def test_formats_that_v2_keeps_but_no_longer_runs_are_counted(move: Move) -> None:
    move.source.run(
        'UPDATE cohort_definition_versions SET definition = \'{"all": [], "exclude": []}\' '
        "WHERE id = (SELECT min(id) FROM cohort_definition_versions)"
    )
    assert move() == 0, move.output
    assert move.report["old_formats"] == {"cohort_definitions": 1, "research_packages": 1}


def test_the_command_line_runs_on_its_own(move: Move) -> None:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--check", "--runtime-role", conftest.RUNTIME_ROLE],
        capture_output=True,
        encoding="utf-8",
        env=os.environ | {"PYTHONUTF8": "1"},
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert "Nada foi gravado" in done.stdout
