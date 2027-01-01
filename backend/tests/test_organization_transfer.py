"""Mudar uma organização de instalação: chega igual, sozinha, e só onde não há nada."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from time import perf_counter

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.cli.organization import _one_moment, main
from app.core import security
from app.core.config import settings
from app.database.models import (
    AuditEventModel,
    Base,
    DcbEntryModel,
    DcbReleaseModel,
    IdentityModel,
    InstitutionModel,
    MedicationModel,
    PatientClinicalDocumentModel,
    PatientDocumentFileModel,
    PatientIdentifierModel,
    PatientModel,
    UserModel,
)
from app.database.record_models import ClinicalRecordModel
from app.database.seed import seed_demo_data
from app.database.tenant_tables import CATALOG, TABLES
from app.domain.organization import OrganizationError
from app.services.organization_archive import LEFT_BEHIND, write_export
from app.services.organization_transfer import _ordered, _typed, receive


def _leave(db: Session, institution_id: str = "demo") -> bytes:
    buffer = io.BytesIO()
    write_export(db, institution_id, buffer, transfer=True)
    return buffer.getvalue()


def _new_installation(db: Session) -> None:
    db.expunge_all()
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(delete(table))
    db.commit()


def _parts(content: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        return {name: archive.read(name) for name in archive.namelist() if name != "manifest.json"}


def _changed(content: bytes, **manifest: object) -> io.BytesIO:
    target = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(content)) as old, zipfile.ZipFile(target, "w") as new:
        for name in old.namelist():
            body = old.read(name)
            if name == "manifest.json":
                body = json.dumps(json.loads(body) | manifest).encode()
            new.writestr(name, body)
    return target


@pytest.fixture
def leaving(db_session: Session) -> bytes:
    seed_demo_data(db_session)
    # O texto que a exportação comum esconde precisa chegar inteiro na transferência.
    db_session.scalars(select(ClinicalRecordModel)).first().record_class = "restricted"
    db_session.commit()
    return _leave(db_session)


def test_everything_arrives_the_same_and_nobody_else_comes(
    db_session: Session, leaving: bytes, client: TestClient
) -> None:
    secret = db_session.scalars(
        select(ClinicalRecordModel).where(ClinicalRecordModel.record_class == "restricted")
    ).first()
    kept, written = secret.id, dict(secret.answers)
    assert written
    _new_installation(db_session)
    result = receive(db_session, io.BytesIO(leaving))
    db_session.commit()

    before, after = _parts(leaving), _parts(_leave(db_session))
    different = [name for name in before if before[name] != after.get(name)]
    # Só a conta da pessoa muda: sem senha e sem segundo fator.
    assert set(different) <= {"shared/identities.jsonl"}
    assert result["records"] > 300
    assert db_session.get(ClinicalRecordModel, kept).answers == written
    assert db_session.scalars(select(InstitutionModel.id)).all() == ["demo"]
    for name in LEFT_BEHIND:
        assert f"data/{name}.jsonl" not in before
    # Quem chega não entra com a senha antiga, e o próximo registro recebe número novo.
    login = {"email": "medico@prescripta.local", "password": "Medico@12345"}
    assert client.post("/api/auth/login", json=login).status_code == 401
    db_session.add(MedicationModel(brand_name="N", active_ingredient="n", therapeutic_class="t",
                                   max_daily_dose_mg=1))  # fmt: skip
    db_session.flush()


def test_the_person_enters_with_a_password_given_by_the_operator(
    db_session: Session, leaving: bytes, client: TestClient, capsys, monkeypatch, tmp_path
) -> None:
    _new_installation(db_session)
    file = tmp_path / "demo.zip"
    file.write_bytes(leaving)
    assert main(["import", str(file)], db_session) == 0
    assert "sem senha" in capsys.readouterr().out
    email = "medico@prescripta.local"
    password = "Provisoria-2026"
    assert main(["new-password", email, "--confirm", "outra"], db_session) == 1
    for typed, code in (("curta\n", 1), ("x" * 129, 1), (f"{password}\n", 0)):
        monkeypatch.setattr("sys.stdin", io.StringIO(typed))
        assert main(["new-password", email, "--confirm", email], db_session) == code
    shown = capsys.readouterr()
    assert password not in shown.out + shown.err
    entered = client.post("/api/auth/login", json={"email": email, "password": password})
    assert entered.status_code == 200, entered.text
    assert db_session.scalar(select(IdentityModel.password_set_by_other).filter_by(email=email))
    done = db_session.scalars(select(AuditEventModel).filter_by(action="user.password_reset")).one()
    assert password not in str(done.details)


def test_an_installation_in_use_refuses(db_session: Session, leaving: bytes) -> None:
    with pytest.raises(OrganizationError, match="já tem dados"):
        receive(db_session, io.BytesIO(leaving))


def test_a_different_catalog_is_never_overwritten(db_session: Session, leaving: bytes) -> None:
    common = select(MedicationModel).where(MedicationModel.institution_id.is_(None))
    cited = [json.loads(line) for line in _parts(leaving)["shared/medications.jsonl"].splitlines()]
    assert cited
    number = cited[0]["id"]
    _new_installation(db_session)
    db_session.add(MedicationModel(
        id=number, brand_name="Outro", active_ingredient="outro", therapeutic_class="teste",
        max_daily_dose_mg=1,
    ))  # fmt: skip
    db_session.commit()
    with pytest.raises(OrganizationError, match="difere"):
        receive(db_session, io.BytesIO(leaving))
    db_session.rollback()
    assert db_session.scalars(common).one().brand_name == "Outro"
    assert db_session.scalar(select(func.count()).select_from(UserModel)) == 0


@pytest.mark.parametrize("how", ["part", "extra", "cut", "version", "format"])
def test_a_changed_file_is_refused_before_writing(
    db_session: Session, leaving: bytes, how: str
) -> None:
    _new_installation(db_session)
    if how == "part":
        parts = json.loads(zipfile.ZipFile(io.BytesIO(leaving)).read("manifest.json"))["entries"]
        parts[0]["sha256"] = "0" * 64
        file = _changed(leaving, entries=parts)
    elif how == "extra":
        file = _changed(leaving)
        with zipfile.ZipFile(file, "a") as archive:
            archive.writestr("data/surpresa.jsonl", "{}")
    elif how == "cut":
        file = io.BytesIO(leaving[: len(leaving) // 2])
    elif how == "version":
        file = _changed(leaving, application_version="0.0.1")
    else:
        file = _changed(leaving, format="prescripta-organization-export-v1")
    with pytest.raises(OrganizationError):
        receive(db_session, file)
    assert db_session.scalar(select(func.count()).select_from(InstitutionModel)) == 0


def test_the_whole_chart_never_goes_to_an_open_file(
    db_session: Session, leaving: bytes, tmp_path, capsys
) -> None:
    target = tmp_path / "aberto.zip"
    asked = ["export", "demo", "--transfer", "--output", str(target)]
    assert main(asked, db_session) == 1
    assert "cifra" in capsys.readouterr().err
    assert not target.exists()


def test_not_even_when_the_shell_sends_the_output_to_a_file(
    db_session: Session, leaving: bytes, tmp_path, capsys, monkeypatch
) -> None:
    with (tmp_path / "aberto.zip").open("w") as target:
        monkeypatch.setattr("sys.stdout", target)
        assert main(["export", "demo", "--transfer", "--output", "-"], db_session) == 1
        assert target.buffer.tell() == 0
    assert "cifra" in capsys.readouterr().err


def _with(content: bytes, table: str, change) -> io.BytesIO:
    """O arquivo com uma tabela mudada e o resumo dela refeito."""

    parts = _parts(content)
    rows = [json.loads(line) for line in parts[table].splitlines()]
    change(rows)
    parts[table] = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(content)).read("manifest.json"))
    for entry in manifest["entries"]:
        entry["sha256"] = hashlib.sha256(parts[entry["file"]]).hexdigest()
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w") as new:
        new.writestr("manifest.json", json.dumps(manifest))
        for name, body in parts.items():
            new.writestr(name, body)
    return target


def test_a_lost_link_is_never_erased_in_silence(db_session: Session, leaving: bytes) -> None:
    """Só a autoria de alguém de fora pode sair. Paciente que falta é arquivo com defeito."""

    _new_installation(db_session)

    def lose(rows: list[dict]) -> None:
        next(row for row in rows if row["patient_id"])["patient_id"] = 999_999

    with pytest.raises(OrganizationError, match="Falta a origem"):
        receive(db_session, _with(leaving, "data/finance_charges.jsonl", lose))


def test_the_second_factor_does_not_lock_the_person_out(db_session: Session) -> None:
    """O segredo fica para trás. Ligado sem ele, ninguém entraria."""

    seed_demo_data(db_session)
    person = db_session.scalars(select(IdentityModel)).first()
    person.mfa_enabled, person.mfa_secret_encrypted = True, "cifrado"
    db_session.commit()
    content = _leave(db_session)
    assert b"cifrado" not in b"".join(_parts(content).values())
    _new_installation(db_session)
    receive(db_session, io.BytesIO(content))
    assert not db_session.scalar(select(func.count()).where(IdentityModel.mfa_enabled))


def test_the_original_document_arrives_byte_by_byte(db_session: Session) -> None:
    seed_demo_data(db_session)
    patient = db_session.scalars(select(PatientModel).filter_by(institution_id="demo")).first()
    document = PatientClinicalDocumentModel(
        patient_id=patient.id, title="Laudo fictício", raw_text="Texto fictício"
    )
    db_session.add(document)
    db_session.flush()
    body = b"%PDF-1.7 ficticio " + bytes(range(256))
    db_session.add(PatientDocumentFileModel(
        document_id=document.id, institution_id="demo", media_type="application/pdf",
        byte_size=len(body), sha256=hashlib.sha256(body).hexdigest(), pages_total=1, content=body,
    ))  # fmt: skip
    db_session.commit()
    content = _leave(db_session)
    _new_installation(db_session)
    receive(db_session, io.BytesIO(content))
    assert db_session.scalars(select(PatientDocumentFileModel)).one().content == body


def test_a_connection_put_in_the_file_does_not_open_a_door(
    db_session: Session, leaving: bytes
) -> None:
    moment = "2026-12-31T00:00:00+00:00"
    door = {"id": 1, "institution_id": "demo", "user_id": 1, "name": "x", "purpose": "x",
            "scopes": ["user/Patient.rs"], "token_sha256": "a" * 64, "created_at": moment,
            "approved_at": moment, "expires_at": "2099-01-01T00:00:00+00:00"}  # fmt: skip
    line = json.dumps(door).encode()
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(leaving)).read("manifest.json"))
    name = "data/api_connections.jsonl"
    entry = {"file": name, "sha256": hashlib.sha256(line).hexdigest(), "records": 1}
    file = _changed(leaving, entries=[*manifest["entries"], entry])
    with zipfile.ZipFile(file, "a") as archive:
        archive.writestr(name, line)
    _new_installation(db_session)
    receive(db_session, file)
    assert not db_session.scalar(select(func.count()).select_from(TABLES["api_connections"]))


def test_the_old_subscription_does_not_close_the_new_installation(db_session: Session) -> None:
    seed_demo_data(db_session)
    institution = db_session.get(InstitutionModel, "demo")
    institution.subscribed_until = datetime.now(UTC) - timedelta(days=1)
    db_session.commit()
    content = _leave(db_session)
    _new_installation(db_session)
    receive(db_session, io.BytesIO(content))
    assert db_session.get(InstitutionModel, "demo").subscribed_until is None


def test_documents_that_will_not_be_recognized_are_announced(
    db_session: Session, monkeypatch
) -> None:
    """O número não é guardado, só um resumo feito com a chave da instalação."""

    seed_demo_data(db_session)
    assert db_session.scalar(select(func.count()).select_from(PatientIdentifierModel))
    content = _leave(db_session)
    _new_installation(db_session)
    assert receive(db_session, io.BytesIO(content))["documents_to_type_again"] is False
    db_session.rollback()
    monkeypatch.setattr(security, "settings", replace(settings, secret_key="outra-chave" * 4))
    assert receive(db_session, io.BytesIO(content))["documents_to_type_again"] is True


def test_the_common_catalog_goes_whole(db_session: Session, leaving: bytes) -> None:
    def sizes() -> dict[str, int]:
        return {
            name: db_session.scalar(select(func.count()).select_from(TABLES[name]))
            for name in CATALOG
        }

    before = sizes()
    assert before["medications"] > 20 and before["clinical_vocabulary"]
    _new_installation(db_session)
    receive(db_session, io.BytesIO(leaving))
    assert sizes() == before


def test_a_time_without_zone_is_utc() -> None:
    row = {"created_at": "2026-12-31T22:32:49.825550"}
    assert _typed(TABLES["users"], row)["created_at"].tzinfo is UTC


def test_many_linked_entries_do_not_take_minutes() -> None:
    table = TABLES["finance_entries"]
    (link,) = [
        c.name for c in table.columns if any(r.column.table is table for r in c.foreign_keys)
    ]
    rows = [{"id": n, link: n - 1 if n % 2 else None} for n in range(1, 30_001)]
    start = perf_counter()
    done = [row["id"] for row in _ordered(table, rows)]
    assert perf_counter() - start < 3
    assert sorted(done) == [row["id"] for row in rows]


def test_an_export_reads_a_single_moment(db_session: Session) -> None:
    """No PostgreSQL, quem grava no meio da exportação não aparece pela metade."""

    if db_session.get_bind().dialect.name != "postgresql":
        pytest.skip("O SQLite local não tem duas pessoas gravando.")
    _one_moment(db_session)
    assert db_session.scalar(text("SHOW transaction_isolation")) == "repeatable read"


def test_the_same_dcb_list_on_both_sides_is_not_a_difference(db_session: Session) -> None:
    """Cada linha da lista tem duas chaves; comparar só a primeira acusaria diferença falsa."""

    seed_demo_data(db_session)
    db_session.add(DcbReleaseModel(id="lista", version="1", reference="teste", entry_count=2,
                                   artifact_name="lista.csv", sha256="a" * 64))  # fmt: skip
    db_session.flush()
    for number in ("00001", "00002"):
        name = f"nome {number}"
        db_session.add(DcbEntryModel(release_id="lista", number=number, name=name,
                                     normalized_name=name, base_name=name))  # fmt: skip
    db_session.commit()
    content = _leave(db_session)
    lists = {"dcb_releases", "dcb_entries"}
    db_session.expunge_all()
    for table in reversed(Base.metadata.sorted_tables):
        if table.name not in lists:
            db_session.execute(delete(table))
    db_session.commit()
    receive(db_session, io.BytesIO(content))
    assert db_session.scalar(select(func.count()).select_from(DcbEntryModel)) == 2
