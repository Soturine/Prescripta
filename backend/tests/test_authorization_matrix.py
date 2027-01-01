"""Matriz de autorização: perfil, instituição, vínculo de atendimento e objeto.

`python -m tests.test_authorization_matrix` reescreve `docs/security/authorization-matrix.csv`; a
diferença no Git mostra quem ganhou ou perdeu acesso a cada operação.
"""

from __future__ import annotations

import csv
import io
import re
from base64 import b64encode
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token
from app.database.clinic_models import ClinicLocationModel, ClinicServiceModel
from app.database.models import (
    Base,
    CareTeamMembershipModel,
    ClinicalImportBatchModel,
    MedicationModel,
    PatientClinicalDocumentModel,
    PatientDocumentExtractionModel,
    PatientModel,
    UserModel,
)
from app.database.record_models import RecordTemplateModel
from app.database.seed import seed_demo_data
from app.domain.user import ROLE_PROFESSION, Capability, UserRole, capability_values
from app.main import app
from tests.doses import mg
from tests.test_api_surface import (
    MACHINE_ONLY,
    OPERATIONS,
    PATIENT_ONLY,
    PUBLIC,
    SIGNED,
    _filled,
    _required_query,
)
from tests.test_clinical_document_ingestion import make_pdf

MATRIX = Path(__file__).parents[2] / "docs/security/authorization-matrix.csv"
# Encerram a sessão ou trocam credenciais; têm testes próprios e valem para qualquer pessoa.
OWN_ACCOUNT = "/api/auth/"
REFUSED = {403, 404}


def _person(db: Session, name: str, institution: str = "demo", **values: Any) -> dict[str, str]:
    from conftest import new_member

    user = new_member(
        db,
        f"{name}@example.test",
        institution,
        name=name,
        is_active=True,
        capability_policy_version="explicit-v1",
        **values,
    )
    db.commit()
    token = create_access_token(str(user.id), session_version=user.session_version)
    return {"Authorization": f"Bearer {token}", "X-Test-User": str(user.id)}


def _matrix(client: TestClient, db: Session) -> str:
    people = {
        role.value: _person(
            db,
            f"perfil-{role.value}",
            role=role.value,
            profession=ROLE_PROFESSION[role].value,
            capabilities=capability_values(ROLE_PROFESSION[role]),
        )
        for role in UserRole
    }
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["metodo", "operacao", *people])
    for method, path, _operation in sorted(OPERATIONS, key=lambda item: (item[1], item[0])):
        if (method, path) in PUBLIC:
            writer.writerow([method, path, *("publica" for _ in people)])
            continue
        if path.startswith(OWN_ACCOUNT):
            writer.writerow([method, path, *("propria conta" for _ in people)])
            continue
        machine = path.startswith(MACHINE_ONLY)
        if machine or path.startswith(PATIENT_ONLY) or (method, path) in SIGNED:
            for headers in people.values():
                answer = client.request(method, _filled(path), headers=headers)
                assert answer.status_code == 401, (method, path)
            who = "so o fornecedor" if (method, path) in SIGNED else "so paciente"
            who = "so conexao" if machine else who
            writer.writerow([method, path, *(who for _ in people)])
            continue
        # Identificador malformado e corpo vazio: a capacidade é conferida antes dos dois, e a
        # operação não chega a executar quando tem algum deles.
        row = []
        for headers in people.values():
            body = None if method == "GET" else {}
            answer = client.request(method, _filled(path, "x"), headers=headers, json=body)
            assert answer.status_code != 401, (method, path)
            row.append("nao" if answer.status_code == 403 else "sim")
        writer.writerow([method, path, *row])
    return out.getvalue()


def test_each_role_reaches_exactly_the_operations_in_the_published_matrix(
    client: TestClient, db_session: Session
) -> None:
    current = _matrix(client, db_session).splitlines()
    published = MATRIX.read_text(encoding="utf-8").splitlines()
    assert sorted(set(current) ^ set(published)) == [], (
        "Rode `python -m tests.test_authorization_matrix` e revise a diferença."
    )


@pytest.fixture
def scene(db_session: Session) -> dict[str, Any]:
    """Todos têm todas as capacidades: só o vínculo e a instituição podem barrar."""

    db = db_session
    seed_demo_data(db)
    patient = db.scalar(sa.select(PatientModel).where(PatientModel.institution_id == "demo"))
    patient.name = "Marcador Zyx"
    everything = sorted(item.value for item in Capability)
    now = datetime.now(UTC)
    values = {
        "role": UserRole.MEDICO.value,
        "profession": ROLE_PROFESSION[UserRole.MEDICO].value,
        "capabilities": everything,
        "sensitive_data_segments": ["psychological"],
        "specialty_code": "general_practice",
        "specialty_codes": ["general_practice"],
    }
    people = {"ligado": _person(db, "ligado", **values)}
    people["sem_vinculo"] = _person(db, "sem-vinculo", **values)
    for name, times in (
        ("revogado", {"revoked_at": now - timedelta(minutes=1)}),
        ("vencido", {"expires_at": now - timedelta(minutes=1)}),
        ("futuro", {"starts_at": now + timedelta(hours=1)}),
        ("ligado", {}),
        # Vínculo escrito na instituição errada não abre o paciente de outra.
        ("outra_instituicao", {}),
    ):
        if name not in people:
            other = "outra" if name == "outra_instituicao" else "demo"
            people[name] = _person(db, name.replace("_", "-"), other, **values)
        for purpose in ("treatment", "care_coordination"):
            db.add(
                CareTeamMembershipModel(
                    patient_id=patient.id,
                    user_id=int(people[name]["X-Test-User"]),
                    institution_id="outra" if name == "outra_instituicao" else "demo",
                    team_code=f"equipe-{purpose}",
                    care_role="medico",
                    capabilities=everything,
                    purpose=purpose,
                    granted_by_user_id=1,
                    **{"starts_at": now - timedelta(days=1)} | times,
                )
            )
    document = PatientClinicalDocumentModel(
        patient_id=patient.id, title="Relato", raw_text="Paciente alérgico a dipirona."
    )
    db.add(document)
    batch = ClinicalImportBatchModel(
        institution_id="demo",
        source_system="ficticio",
        source_type="json",
        imported_by=int(people["ligado"]["X-Test-User"]),
        patient_id=patient.id,
    )
    db.add(batch)
    db.commit()
    first = lambda model, *where: db.scalar(sa.select(model.id).where(*where))  # noqa: E731
    return {
        "people": people,
        "patient": patient.id,
        "doctor": first(UserModel, UserModel.email == "medico@prescripta.local"),
        "document": document.id,
        "batch": batch.id,
        "medication": first(MedicationModel),
        "service": first(ClinicServiceModel),
        "location": first(ClinicLocationModel),
        "protocol": "hipoglicemia",
        "template": first(
            RecordTemplateModel,
            RecordTemplateModel.institution_id == "demo",
            RecordTemplateModel.profession.is_(None),
        ),
    }


IMPORT = {
    "consent_confirmed": True,
    "purpose": "teste",
    "authorized_by": "pessoa ficticia",
    "source_system": "ficticio",
}
# Quem atende precisa de vínculo vigente.
BY_LINK: dict[tuple[str, str], Callable[[dict], dict | None]] = {
    ("PUT", "/api/patients/{patient_id}"): lambda s: {"weight_kg": 71},
    ("POST", "/api/patients/{patient_id}/records"): lambda s: {"template_id": s["template"]},
    ("PATCH", "/api/patients/{patient_id}/quick-triage"): lambda s: {"allergies": ["latex"]},
    ("POST", "/api/patients/{patient_id}/documents"): lambda s: {"title": "Outro relato"},
    ("POST", "/api/patients/{patient_id}/documents/upload"): lambda s: {
        "title": "Texto",
        "content_base64": b64encode(
            make_pdf([{"text": [(50, 700, "Usa losartana.")]}])
        ).decode(),
    },
    ("POST", "/api/patients/{patient_id}/document-extractions/{extraction_id}/review"): (
        lambda s: {"decision": "reject", "justification": "teste de acesso"}
    ),
    # Depois da revisão: uma extração nova substitui a anterior.
    ("POST", "/api/patients/{patient_id}/documents/{document_id}/extract"): lambda s: None,
    ("POST", "/api/patients/{patient_id}/documents/{document_id}/read-scans"): lambda s: None,
    ("POST", "/api/access/patients/{patient_id}/follow-up/end"): lambda s: None,
    ("PUT", "/api/patients/{patient_id}/functional-profile"): lambda s: {"night_shift": True},
    ("POST", "/api/patients/{patient_id}/identifiers"): lambda s: {
        "identifier_type": "internal_record_number",
        "identifier_value": "ficticio-1",
    },
    ("PUT", "/api/patients/{patient_id}/psychological-context"): lambda s: {
        "purpose": "treatment",
        "consent_status": "recorded",
    },
    ("POST", "/api/pharmacy/interventions"): lambda s: {
        "patient_id": s["patient"],
        "intervention_type": "dose",
        "severity": "low",
        "priority": "routine",
        "problem": "Problema ficticio",
        "recommendation": "Rever com a equipe",
        "source_refs": ["teste"],
        "idempotency_key": "matriz-intervencao",
    },
    ("POST", "/api/pharmacy/reconciliations"): lambda s: {
        "patient_id": s["patient"],
        "source_refs": ["teste"],
        "idempotency_key": "matriz-conciliacao",
        "items": [{"medication_name": "losartana", "source_ref": "teste"}],
    },
    ("POST", "/api/prescriptions/check"): lambda s: {
        "patient_id": s["patient"],
        "medication_id": s["medication"],
        "dose": mg(100, 2, days=5),
    },
    ("POST", "/api/protocols/{protocol_id}/run"): lambda s: {
        "patient_id": s["patient"],
        "context": {"glucose_mg_dl": 52, "conscious": True, "can_swallow": True},
        "selected_step_orders": [1],
    },
    ("POST", "/api/integrations/json/import"): lambda s: IMPORT
    | {"patient_id": s["patient"], "payload": {"patient": {"name": "Pessoa Ficticia"}}},
    ("POST", "/api/integrations/csv/import"): lambda s: IMPORT
    | {"patient_id": s["patient"], "csv_text": "record_type,value\nallergy,dipirona"},
    ("POST", "/api/integrations/fhir/import-bundle"): lambda s: IMPORT
    | {
        "patient_id": s["patient"],
        "idempotency_key": "matriz-fhir",
        "bundle": {
            "resourceType": "Bundle",
            "type": "collection",
            "entry": [
                {
                    "resource": {
                        "resourceType": "Patient",
                        "id": "ficticio",
                        "name": [{"given": ["Pessoa"], "family": "Ficticia"}],
                    }
                }
            ],
        },
    },
    ("POST", "/api/portal-admin/shares"): lambda s: {
        "patient_id": s["patient"],
        "title": "Orientacao ficticia",
        "text": "Marcador",
    },
    ("POST", "/api/ai/tasks"): lambda s: {
        "patient_id": s["patient"],
        "task_type": "clinical_decision_explanation",
        "data_classification": "restricted",
        "purpose": "treatment",
        "input": {"texto": "ficticio"},
        "local_only": True,
    },
}
# Agenda e gestão de acesso valem para a instituição toda: recepção e administração não atendem.
BY_INSTITUTION: dict[tuple[str, str], Callable[[dict], dict | None]] = {
    ("POST", "/api/access/patients/{patient_id}/grants"): lambda s: {
        "user_id": int(s["people"]["sem_vinculo"]["X-Test-User"]),
        "capability": "patient.read",
        "reason": "teste de acesso",
    },
    ("POST", "/api/access/patients/{patient_id}/care-team"): lambda s: {
        "user_id": s["doctor"],
        "team_code": "matriz",
        "care_role": "medico",
        "capabilities": ["patient.read"],
    },
    ("POST", "/api/access/patients/{patient_id}/care-episodes"): lambda s: {
        "user_id": s["doctor"],
        "episode_id": "matriz",
        "capabilities": ["patient.read"],
    },
    ("POST", "/api/access/patients/{patient_id}/break-glass"): lambda s: {
        "reason": "Emergência fictícia para o teste",
        "idempotency_key": "matriz-emergencia",
    },
    ("POST", "/api/clinic/waitlist"): lambda s: {
        "patient_id": s["patient"],
        "service_id": s["service"],
        "location_id": s["location"],
    },
    ("POST", "/api/portal-admin/invitations"): lambda s: {
        "patient_id": s["patient"],
        "name": "Pessoa Ficticia",
        "email": "pessoa@portal.test",
        "relation": "authorized",
        "basis": "Autorização fictícia",
        "valid_until": (datetime.now(UTC) + timedelta(days=30)).date().isoformat(),
    },
    ("POST", "/api/clinic/invites"): lambda s: {
        "patient_id": s["patient"],
        "service_id": s["service"],
        "location_id": s["location"],
        "practitioner_id": s["doctor"],
    },
    ("POST", "/api/finance/patients/{patient_id}/credit"): lambda s: {
        "amount": 1,
        "method": "pix",
    },
    ("POST", "/api/finance/charges"): lambda s: {
        "patient_id": s["patient"],
        "due_on": "2099-01-01",
        "lines": [{"description": "Item ficticio", "unit_amount": 1}],
    },
    ("POST", "/api/finance/packages"): lambda s: {
        "patient_id": s["patient"],
        "service_id": s["service"],
        "sessions": 2,
        "unit_amount": 1,
        "due_on": "2099-01-01",
    },
}
# Exige horário livre, crédito ou outro prontuário; os testes de cada parte cobrem com isso montado.
ELSEWHERE = {
    ("POST", "/api/finance/patients/{patient_id}/credit/returns"),
    ("POST", "/api/clinic/appointments"),
    ("POST", "/api/clinic/series"),
    ("POST", "/api/clinic/series/preview"),
    ("POST", "/api/integrations/smart/start"),
    ("POST", "/api/integrations/imports/{batch_id}/patient"),
}


def _touches_a_patient(path: str, operation: dict) -> bool:
    if "{patient_id}" in path:
        return True
    body = operation.get("requestBody", {}).get("content", {}).get("application/json", {})
    name = body.get("schema", {}).get("$ref", "").rsplit("/", 1)[-1]
    schema = app.openapi()["components"]["schemas"].get(name, {})
    return "patient_id" in schema.get("properties", {})


def test_every_write_about_a_patient_has_a_declared_rule() -> None:
    writes = {
        (method, path)
        for method, path, operation in OPERATIONS
        if method != "GET"
        and _touches_a_patient(path, operation)
        # A conta do paciente segue o próprio vínculo; `test_portal` cobre.
        and not path.startswith((PATIENT_ONLY, *MACHINE_ONLY))
    }
    assert writes == {*BY_LINK, *BY_INSTITUTION, *ELSEWHERE}


def _ids(db: Session, scene: dict, path: str) -> str:
    values = {name: str(scene[name.removesuffix("_id")]) for name in (
        "patient_id", "document_id", "protocol_id"
    )}
    if "{extraction_id}" in path:
        extraction = PatientDocumentExtractionModel(
            patient_id=scene["patient"],
            document_id=scene["document"],
        )
        db.add(extraction)
        db.commit()
        values["extraction_id"] = str(extraction.id)
    return re.sub(r"\{([^}]+)\}", lambda match: values[match[1]], path)


def _clinical_rows(db: Session) -> dict[str, Any]:
    """Tudo menos a trilha, que registra a recusa, e a linha vazia que serve de trava do livro."""

    db.expire_all()
    ignored = {"audit_events", "login_throttles", "finance_settings"}
    return {
        table.name: sorted(map(repr, db.execute(sa.select(table)).all()))
        for table in Base.metadata.sorted_tables
        if table.name not in ignored
    }


def test_only_the_right_relationship_writes_about_a_patient(
    client: TestClient, db_session: Session, scene, monkeypatch
) -> None:
    monkeypatch.setattr(
        "app.api.routes.clinic.settings", replace(settings, public_booking_enabled=True)
    )
    writes = [
        (method, _ids(db_session, scene, path), build(scene), names)
        for rules, names in (
            (BY_LINK, [name for name in scene["people"] if name != "ligado"]),
            (BY_INSTITUTION, ["outra_instituicao"]),
        )
        for (method, path), build in rules.items()
    ]
    before = _clinical_rows(db_session)
    opened = []
    for method, target, body, names in writes:
        for name in names:
            answer = client.request(method, target, headers=scene["people"][name], json=body)
            if answer.status_code not in REFUSED | {422} or "Marcador Zyx" in answer.text:
                opened.append((method, target, name, answer.status_code))
    assert opened == []
    after = _clinical_rows(db_session)
    assert {name for name, rows in after.items() if rows != before[name]} == set()
    # Controle positivo: sem ele, um corpo inválido passaria por recusa de acesso.
    refused = []
    for method, target, body, _names in writes:
        answer = client.request(method, target, headers=scene["people"]["ligado"], json=body)
        if answer.status_code not in {200, 201, 204}:
            refused.append((method, target, answer.status_code, answer.text[:300]))
    assert refused == [], "\n".join(map(str, refused))


# Cadastro, acesso e dinheiro são da instituição e não mostram nada clínico.
ADMINISTRATIVE = ("/api/access/", "/api/portal-admin/", "/api/finance/")


def test_only_a_current_relationship_reads_a_patient(client: TestClient, scene) -> None:
    # Só existem depois de um envio, ou pedem um estudo; a recusa a quem é de fora vale mesmo assim.
    without_content = {"/file", "/extraction", "/psychological-context", "/patient-journey/"}
    reads = [
        (path, _required_query(operation))
        for method, path, operation in OPERATIONS
        if method == "GET" and "{patient_id}" in path
        and not path.startswith((PATIENT_ONLY, *MACHINE_ONLY))
    ]
    assert len(reads) > 5
    opened, refused = [], []
    for path, query in reads:
        target = _filled(path, str(scene["patient"]))
        managed_by_institution = path.startswith(ADMINISTRATIVE)
        for name, headers in scene["people"].items():
            status = client.get(target, headers=headers, params=query).status_code
            if name == "ligado":
                missing = status == 404 and any(part in path for part in without_content)
                refused += [(path, status)] if status != 200 and not missing else []
            elif status not in REFUSED | {422} and (
                name == "outra_instituicao" or not managed_by_institution
            ):
                opened.append((path, name, status))
    assert (opened, refused) == ([], [])
    for name in ("sem_vinculo", "revogado", "vencido", "futuro", "outra_instituicao"):
        listed = client.get("/api/patients", headers=scene["people"][name])
        assert listed.json() == [], name


def test_an_import_batch_does_not_open_the_patient_it_points_to(
    client: TestClient, db_session: Session, scene
) -> None:
    """Até a 1.2.1 bastava importar um lote apontado para o paciente de outra instituição."""

    planted = ClinicalImportBatchModel(
        institution_id="outra",
        source_system="ficticio",
        source_type="json",
        imported_by=int(scene["people"]["outra_instituicao"]["X-Test-User"]),
        patient_id=scene["patient"],
    )
    db_session.add(planted)
    db_session.commit()
    before = _clinical_rows(db_session)
    outside = [("outra_instituicao", planted.id)] + [
        (name, scene["batch"]) for name in scene["people"] if name != "ligado"
    ]
    opened = []
    for capability in ("audit.read", "patient.read"):
        # A auditoria dispensa o vínculo dentro da própria instituição, nunca fora dela.
        for name, batch in outside:
            if capability == "patient.read":
                user = db_session.get(UserModel, int(scene["people"][name]["X-Test-User"]))
                user.capabilities = [item for item in user.capabilities if item != "audit.read"]
                db_session.commit()
            elif name != "outra_instituicao":
                continue
            base = f"/api/integrations/imports/{batch}"
            for method, path, body in (
                ("GET", base, None),
                ("GET", f"{base}/reconciliation", None),
                ("POST", f"{base}/patient", {"patient_id": scene["patient"]}),
                ("POST", f"{base}/accept", None),
                ("POST", f"{base}/reject", {"reason": "teste de acesso"}),
                ("POST", f"{base}/reconciliation/accept-safe", None),
                ("POST", f"{base}/reconciliation/items/1/accept", {}),
                ("POST", f"{base}/reconciliation/items/1/reject", {}),
                ("GET", f"/api/reports/imports/{batch}/reconciliation", None),
                ("POST", f"/api/reports/imports/{batch}/reconciliation.pdf", None),
            ):
                answer = client.request(method, path, headers=scene["people"][name], json=body)
                if answer.status_code not in REFUSED:
                    opened.append((name, method, path, answer.status_code))
            listed = client.get("/api/integrations/imports", headers=scene["people"][name])
            opened += [(name, "lista", item["id"], 200) for item in listed.json()]
    assert opened == []
    after = _clinical_rows(db_session)
    changed = {name for name, rows in after.items() if rows != before[name]}
    assert changed <= {"users"}
    base = f"/api/integrations/imports/{scene['batch']}"
    linked = scene["people"]["ligado"]
    assert client.get(f"{base}/reconciliation", headers=linked).status_code == 200
    assert client.post(f"{base}/accept", headers=linked).status_code == 200


def test_revoking_the_link_takes_effect_on_the_next_request(
    client: TestClient, db_session: Session, scene
) -> None:
    headers = scene["people"]["ligado"]
    target = f"/api/patients/{scene['patient']}"
    assert client.get(target, headers=headers).status_code == 200
    db_session.execute(
        sa.update(CareTeamMembershipModel)
        .where(CareTeamMembershipModel.user_id == int(headers["X-Test-User"]))
        .values(revoked_at=datetime.now(UTC))
    )
    db_session.commit()
    assert client.get(target, headers=headers).status_code == 404


def test_extra_fields_cannot_move_a_patient_or_promote_a_person(
    client: TestClient, db_session: Session, scene
) -> None:
    headers = scene["people"]["ligado"]
    client.put(
        f"/api/patients/{scene['patient']}",
        headers=headers,
        json={"weight_kg": 70, "institution_id": "outra", "id": 999, "created_by_user_id": 1},
    )
    db_session.expire_all()
    patient = db_session.get(PatientModel, scene["patient"])
    assert patient is not None and patient.institution_id == "demo"


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).parent))
    from conftest import TestingSessionLocal, engine

    Base.metadata.create_all(engine)
    with TestingSessionLocal() as session, MATRIX.open("w", encoding="utf-8", newline="\n") as file:
        file.write(_matrix(TestClient(app), session))
    print(MATRIX)
