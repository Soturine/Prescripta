"""Mudar uma organização de instalação: chega igual, sozinha, e só onde não há nada."""

from __future__ import annotations

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.cli.organization import main
from app.database.models import (
    AuditEventModel,
    Base,
    IdentityModel,
    InstitutionModel,
    MedicationModel,
    UserModel,
)
from app.database.record_models import ClinicalRecordModel
from app.database.seed import seed_demo_data
from app.domain.organization import OrganizationError
from app.services.organization_archive import LEFT_BEHIND, write_export
from app.services.organization_transfer import receive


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


def test_the_person_enters_with_a_password_given_by_the_server(
    db_session: Session, leaving: bytes, client: TestClient, capsys, monkeypatch, tmp_path
) -> None:
    _new_installation(db_session)
    file = tmp_path / "demo.zip"
    file.write_bytes(leaving)
    assert main(["import", str(file)], db_session) == 0
    assert "sem senha" in capsys.readouterr().out
    email = "medico@prescripta.local"
    assert main(["new-password", email, "--confirm", "outra"], db_session) == 1
    assert main(["new-password", email, "--confirm", email], db_session) == 0
    password = capsys.readouterr().out.split("provisória: ")[1].split()[0]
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
