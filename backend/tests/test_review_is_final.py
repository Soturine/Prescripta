"""Decisão tomada não se desfaz por engano, e dado malformado vira recusa explicada."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_clinic_operations import Clinic, clinic  # noqa: F401  (fixture)
from test_organizations import (  # noqa: F401  (fixtures)
    _accept,
    _code,
    _invite,
    _meanwhile,
    clinic_admin,
    operator,
)
from test_risk_is_never_lost import MEDICATION, PATIENT, codes, evaluate

from app.database.clinic_models import ClinicWaitlistModel
from app.database.models import (
    ActiveIngredientModel,
    IdentityModel,
    InstitutionalClinicalProtocolModel,
    InstitutionalClinicalProtocolVersionModel,
)
from app.domain.alert import Alert, RiskLevel
from app.domain.user import UserRole
from app.services.clinic_service import ClinicService
from app.services.emergency_protocol_service import EmergencyProtocolService

pytestmark = pytest.mark.usefixtures("concurrent_database")

IMPORT = {
    "consent_confirmed": True,
    "purpose": "teste",
    "authorized_by": "Pessoa de teste",
    "source_system": "sistema",
}


@pytest.fixture
def admin(client, create_test_user, auth_headers):
    create_test_user(email="a@test.local", password="Admin@12345", role=UserRole.ADMIN)
    headers = auth_headers("a@test.local", "Admin@12345")
    return lambda method, path, **body: client.request(
        method, f"/api{path}", headers=headers, json=body or None
    )


# --- Curadoria de conhecimento ------------------------------------------------------------------


def queued(admin, **item) -> int:
    answer = admin(
        "POST", "/medications/knowledge/bulk-import", source_name="Bula conferida", items=[item]
    )
    assert answer.status_code == 200, answer.text
    return answer.json()[0]["id"]


def decide(admin, item: int, decision: str = "approve"):
    return admin(
        "POST", f"/medications/knowledge/curation-queue/{item}/review",
        decision=decision, justification="Conferido na fonte",
    )  # fmt: skip


def test_approving_new_knowledge_keeps_what_the_ingredient_already_had(
    admin, db_session: Session
) -> None:
    db_session.add(
        ActiveIngredientModel(
            dcb_name="dipirona", normalized_name="dipirona", synonyms=["metamizol"],
            therapeutic_classes=["analgesico"], common_brands=["Novalgina"],
            source="DCB", validation_status="curated",
        )
    )  # fmt: skip
    db_session.commit()

    # Só um sinônimo novo: nem marca nem classe vieram, e isso não quer dizer que não existam.
    item = queued(admin, active_ingredient="dipirona", synonyms=["dipirona monoidratada"])
    assert decide(admin, item).status_code == 200

    db_session.expire_all()
    saved = db_session.scalar(select(ActiveIngredientModel))
    assert saved.synonyms == ["metamizol", "dipirona monoidratada"]
    assert saved.common_brands == ["Novalgina"]
    assert saved.therapeutic_classes == ["analgesico"]


def test_a_pending_class_never_becomes_a_curated_class(admin, db_session: Session) -> None:
    found = admin(
        "POST", "/medications/knowledge/lookup", query="ondansetrona", source_name="Bula"
    ).json()
    assert decide(admin, found["id"]).status_code == 200
    assert db_session.scalar(select(ActiveIngredientModel)).therapeutic_classes == []


@pytest.mark.parametrize(("first", "second"), [("reject", "approve"), ("approve", "reject")])
def test_a_reviewed_item_is_not_reviewed_again(
    admin, db_session: Session, first: str, second: str
) -> None:
    item = queued(admin, active_ingredient="omeprazol", therapeutic_class="gastroprotetor")
    assert decide(admin, item, first).status_code == 200
    assert decide(admin, item, second).status_code == 409
    expected = 1 if first == "approve" else 0
    assert len(db_session.scalars(select(ActiveIngredientModel)).all()) == expected


# --- Versão de protocolo ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("history", "last", "answer"),
    [
        ([], "reviewed_demo", 200),
        ([], "rejected", 200),
        (["reviewed_demo"], "revoked", 200),
        (["reviewed_demo", "revoked"], "reviewed_demo", 409),
        (["rejected"], "reviewed_demo", 409),
        (["reviewed_demo"], "rejected", 409),
        ([], "revoked", 409),
    ],
)
def test_a_closed_protocol_version_stays_closed(
    client, create_test_user, auth_headers, db_session: Session, history, last, answer
) -> None:
    author = create_test_user(email="a@test.local", password="Admin@12345", role=UserRole.ADMIN)
    create_test_user(email="r@test.local", password="Admin@12345", role=UserRole.ADMIN)
    headers = auth_headers("r@test.local", "Admin@12345")
    protocol = InstitutionalClinicalProtocolModel(
        institution_id=author.institution_id, code="p", name="P", program="demo",
        created_by_user_id=author.id,
    )  # fmt: skip
    db_session.add(protocol)
    db_session.flush()
    version = InstitutionalClinicalProtocolVersionModel(
        protocol_id=protocol.id, institution_id=author.institution_id, version="1",
        effective_from=datetime.now(UTC) - timedelta(days=1), definition_hash="0" * 64,
        source_refs=["fonte"], required_capability="prescription.check",
        created_by_user_id=author.id,
    )  # fmt: skip
    db_session.add(version)
    db_session.commit()
    path = f"/api/clinical-protocols/versions/{version.id}/review"

    for decision in history:
        body = {"decision": decision, "note": "Revisão independente"}
        assert client.post(path, headers=headers, json=body).status_code == 200
    body = {"decision": last, "note": "Revisão independente"}
    assert client.post(path, headers=headers, json=body).status_code == answer


# --- Importação malformada ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "body"),
    [
        ("json", {"payload": {"allergies": 7}}),
        ("json", {"payload": {"allergies": "dipirona"}}),
        ("json", {"payload": {"allergies": [7]}}),
        ("json", {"payload": {"conditions": {"name": "asma"}}}),
        ("json", {"payload": {"patient": {"name": "P", "identifiers": ["123"]}}}),
        ("json", {"payload": {"medication_request": {"name": {"texto": "x"}}}}),
        ("json", {"payload": {"allergies": ["a"] * 5001}}),
        ("json", {"payload": {"allergies": ["a" * 1_100_000]}}),
        ("csv", {"csv_text": "record_type,value\nallergy,dipirona,sobra\n"}),
        ("csv", {"csv_text": "nome;valor\nalergia;dipirona\n"}),
        ("csv", {"csv_text": "record_type,value\n" + "allergy,x\n" * 5001}),
        ("csv", {"csv_text": "record_type,value\nallergy," + "x" * 1_100_000}),
    ],
)
def test_a_malformed_import_is_refused_with_a_reason(admin, kind: str, body: dict) -> None:
    answer = admin("POST", f"/integrations/{kind}/import", **IMPORT, **body)
    assert answer.status_code == 422, answer.text[:300]
    assert answer.json()["detail"]


def test_a_well_formed_import_still_enters(admin) -> None:
    payload = {
        "allergies": ["dipirona", {"name": "latex"}],
        "conditions": [],
        "observations": [{"codigo": "x"}, "texto"],
    }
    answer = admin("POST", "/integrations/json/import", **IMPORT, payload=payload)
    assert answer.status_code == 200, answer.text
    assert len(answer.json()["records"]) == 4
    text = "type,name\nalergia,dipirona\n\nmedicamento,losartana\n"
    answer = admin("POST", "/integrations/csv/import", **IMPORT, csv_text=text)
    assert [item["record_type"] for item in answer.json()["records"]] == [
        "allergy", "current_medication",
    ]  # fmt: skip


# --- Achados e lacunas --------------------------------------------------------------------------


def test_two_findings_of_the_same_kind_are_both_shown(monkeypatch) -> None:
    from app.services.risk_engine import RiskEngine

    def twice(_self, *_args):
        return [
            Alert(
                code="DRUG_INTERACTION", title="Interação", description=f"Com {name}.",
                severity=RiskLevel.HIGH, recommendation="Revisar.",
            )
            for name in ("varfarina", "losartana", "losartana")
        ]  # fmt: skip

    monkeypatch.setattr(RiskEngine, "_check_contraindications", twice)
    found = [
        finding.description
        for finding in evaluate().envelope.findings
        if finding.code == "DRUG_INTERACTION"
    ]
    assert found == ["Com varfarina.", "Com losartana."]


@pytest.mark.parametrize(
    "reaction", ["Distonia com Plasil em 2019", "metoclopramida", "reação a Plasil"]
)
def test_a_past_reaction_is_found_inside_the_sentence(db_session: Session, reaction: str) -> None:
    from app.database.models import MedicationModel

    db_session.add(
        MedicationModel(
            brand_name="Plasil", active_ingredient="metoclopramida",
            therapeutic_class="antiemetico", max_daily_dose_mg=30, allowed_routes=["oral"],
            contraindications=[],
        )
    )  # fmt: skip
    db_session.flush()
    result = evaluate(
        replace(PATIENT, adverse_reactions=[reaction]),
        replace(MEDICATION, brand_name="Genérico", active_ingredient="metoclopramida"),
        db_session,
    )
    assert "ADVERSE_REACTION_HISTORY" in codes(result)


def test_a_past_reaction_nobody_understands_is_a_declared_gap() -> None:
    def gaps(*reactions: str) -> str:
        result = evaluate(replace(PATIENT, adverse_reactions=list(reactions)))
        return " ".join(result.envelope.coverage.reasons)

    assert "reação adversa “passou mal com Xyzol”" in gaps("passou mal com Xyzol")
    # Efeito conhecido, sem remédio citado: foi comparado com os efeitos do medicamento.
    assert "reação adversa" not in gaps("tontura")
    assert "reação adversa" not in gaps()


@pytest.mark.parametrize(
    ("context", "shown"),
    [
        ({"weight_kg": 70, "age_years": 35}, ["0,50 mg"]),
        ({"weight_kg": 40, "age_years": 11}, ["0,30 mg"]),
        ({"weight_kg": 20}, ["0,20 mg"]),
        ({"weight_kg": 45}, ["0,30 mg", "0,45 mg", "Idade não informada"]),
    ],
)
def test_the_adrenaline_limit_never_assumes_an_adult(db_session, context, shown) -> None:
    service = EmergencyProtocolService(db_session)
    protocol = next(item for item in service.list_protocols() if item.id == "anafilaxia")
    (value,) = service._calculations(protocol, context)
    text = f"{value.value} {value.warning}"
    assert all(part in text for part in shown), text


# --- Duas pessoas ao mesmo tempo ----------------------------------------------------------------


def test_leaving_the_waitlist_does_not_undo_a_booking(
    clinic: Clinic, db_session: Session, monkeypatch  # noqa: F811
) -> None:
    headers = clinic.headers["reception"]
    body = {
        "patient_id": clinic.ids["patient"],
        "service_id": clinic.ids["service"],
        "location_id": clinic.ids["location"],
    }
    waiting = clinic.client.post("/api/clinic/waitlist", headers=headers, json=body).json()["id"]
    real = ClinicService._owned

    def slow(self, model, record_id):
        record = real(self, model, record_id)
        if model is ClinicWaitlistModel:
            _meanwhile(self.db, "UPDATE clinic_waitlist SET status = 'booked'")
        return record

    monkeypatch.setattr(ClinicService, "_owned", slow)
    left = clinic.client.delete(f"/api/clinic/waitlist/{waiting}", headers=headers)
    assert left.status_code == 409
    db_session.expire_all()
    assert db_session.get(ClinicWaitlistModel, waiting).status != "removed"


def test_an_account_created_meanwhile_is_not_a_server_error(
    clinic_admin, monkeypatch  # noqa: F811
) -> None:
    import app.services.organization_service as service

    token, real = _invite(clinic_admin, "novo@test.local"), service.hash_password
    databases = []
    opened = service.InvitationAcceptance.open

    def remember(self, *args, **kwargs):
        databases.append(self.db)
        return opened(self, *args, **kwargs)

    def slow(password: str) -> str:
        databases[-1].add(IdentityModel(email="novo@test.local", hashed_password=real("Outra@1")))
        databases[-1].flush()
        return real(password)

    monkeypatch.setattr(service.InvitationAcceptance, "open", remember)
    monkeypatch.setattr(service, "hash_password", slow)
    answer = _accept(token)[1]
    assert answer.status_code < 500
    assert _code(answer) == "account_just_created"


# --- Listas que crescem -------------------------------------------------------------------------


def test_growing_lists_come_in_pages(admin, client, create_test_user, auth_headers) -> None:
    for number in range(3):
        queued(admin, active_ingredient=f"substancia {number}")
    answer = admin("GET", "/medications/knowledge/curation-queue?limit=2&offset=1")
    assert [item["query"] for item in answer.json()] == ["substancia 1", "substancia 0"]
    assert answer.headers["x-total-count"] == "3"
    role = UserRole.CLINICAL_SAFETY_OFFICER
    create_test_user(email="s@test.local", password="Safety@1234", role=role)
    headers = auth_headers("s@test.local", "Safety@1234")
    answer = client.get("/api/access/break-glass?limit=2", headers=headers)
    assert (answer.json(), answer.headers["x-total-count"]) == ([], "0")
