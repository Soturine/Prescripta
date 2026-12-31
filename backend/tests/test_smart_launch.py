"""SMART App Launch contra um prontuário simulado, em HTTP de verdade nesta máquina."""

from __future__ import annotations

import importlib.util
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_clinic_operations import Clinic, clinic  # noqa: F401  (fixture)

from app.api.routes import integrations
from app.core.config import (
    Settings,
    UnsafeRuntimeConfiguration,
    settings,
    validate_runtime_settings,
)
from app.database.models import AuditEventModel, ClinicalImportBatchModel, UserModel
from app.integrations.services import smart_launch

SCRIPT = Path(__file__).parents[2] / "scripts" / "smart_sandbox.py"
_spec = importlib.util.spec_from_file_location("smart_sandbox", SCRIPT)
sandbox = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sandbox)


@pytest.fixture
def chart(monkeypatch: pytest.MonkeyPatch):
    state = sandbox.Sandbox()
    threading.Thread(target=state.server.serve_forever, daemon=True).start()
    changed = replace(settings, smart_issuers={state.url: sandbox.CLIENT})
    monkeypatch.setattr(smart_launch, "settings", changed)
    monkeypatch.setattr(integrations, "settings", changed)
    yield state
    state.server.shutdown()
    state.server.server_close()


@pytest.fixture
def doctor(clinic: Clinic, db_session: Session) -> Clinic:  # noqa: F811
    person = db_session.get(UserModel, clinic.ids["doctor"])
    person.capabilities = [*person.capabilities, "reconciliation.review"]
    db_session.commit()
    return clinic


def _start(doctor: Clinic, chart: Any, who: str = "doctor", **extra: Any):
    body = {"issuer": chart.url, "consent_confirmed": True, "purpose": "Teste ficticio",
            "authorized_by": "Eva Ficticia"}  # fmt: skip
    answer = doctor.client.post(
        "/api/integrations/smart/start", headers=doctor.headers[who], json=body | extra
    )
    if answer.status_code == 200:
        asked = {
            key: value[0]
            for key, value in parse_qs(urlsplit(answer.json()["authorize_url"]).query).items()
        }
        chart.authorize(asked)
        return answer, asked
    return answer, {}


def _finish(doctor: Clinic, state: str, code: str, who: str = "doctor"):
    return doctor.client.post(
        "/api/integrations/smart/finish",
        headers=doctor.headers[who],
        json={"code": code, "state": state},
    )


def test_the_whole_trip_ends_in_a_batch_waiting_for_review(doctor, chart, db_session) -> None:
    started, asked = _start(doctor, chart, launch="contexto-123")
    assert (asked["aud"], asked["launch"], asked["code_challenge_method"]) == (
        chart.url, "contexto-123", "S256",
    )  # fmt: skip
    assert "launch" in asked["scope"].split() and "openid" not in asked["scope"]
    cookie = started.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert asked["state"] not in cookie
    code = chart.code
    done = _finish(doctor, asked["state"], code)
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "pending_review"
    assert {item["record_type"] for item in done.json()["records"]} == {"patient", "allergy"}
    kept = " ".join(str(vars(item)) for model in (AuditEventModel, ClinicalImportBatchModel)
                    for item in db_session.scalars(select(model)))  # fmt: skip
    assert chart.token and chart.token not in kept and code not in kept
    assert _finish(doctor, asked["state"], code).status_code == 409


def test_only_a_known_server_is_called(doctor, chart) -> None:
    refused, _ = _start(doctor, chart, issuer="http://169.254.169.254/latest")
    assert (refused.status_code, refused.json()["detail"]["code"]) == (422, "issuer_unknown")
    listed = doctor.client.get("/api/integrations/smart/issuers", headers=doctor.headers["doctor"])
    assert listed.json() == [chart.url]


def test_consent_and_the_patient_come_first(doctor, chart) -> None:
    assert _start(doctor, chart, consent_confirmed=False)[0].status_code == 422
    assert _start(doctor, chart, patient_id=doctor.ids["foreign_patient"])[0].status_code == 404
    assert _start(doctor, chart, who="reception")[0].status_code == 403


@pytest.mark.parametrize("how", ["state", "person", "cookie"])
def test_the_return_belongs_to_who_left(doctor, chart, db_session, how) -> None:
    _, asked = _start(doctor, chart)
    state, who = asked["state"], "doctor"
    if how == "state":
        state = "outro-estado-qualquer"
    elif how == "person":
        other = db_session.get(UserModel, doctor.ids["other_doctor"])
        other.capabilities = [*other.capabilities, "reconciliation.review"]
        db_session.commit()
        who = "other_doctor"
    else:
        doctor.client.cookies.clear()
    refused = _finish(doctor, state, chart.code, who=who)
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "trip_invalid")
    assert chart.reads == []


@pytest.mark.parametrize(
    "changes",
    [
        {"token_endpoint": "http://127.0.0.1:1/token"},
        {"authorization_endpoint": "https://evil.example/authorize"},
        {"authorization_endpoint": "javascript:alert(1)"},
        {"code_challenge_methods_supported": ["plain"]},
    ],
)
def test_a_server_that_points_elsewhere_is_refused(doctor, chart, changes) -> None:
    chart.changes = changes
    refused = _start(doctor, chart)[0]
    why = "PKCE" if "code_challenge_methods_supported" in changes else "outro endereço"
    assert (refused.status_code, why in refused.text) == (502, True)


@pytest.mark.parametrize("how", ["code", "no_patient", "another_patient", "mixed", "first_page"])
def test_a_wrong_answer_imports_nothing(doctor, chart, db_session, how) -> None:
    _, asked = _start(doctor, chart)
    if how == "no_patient":
        chart.patient = "../Observation"
    elif how == "another_patient":
        chart.resources["Patient/ext-1"]["id"] = "ext-2"
    elif how == "mixed":
        entry = chart.resources["AllergyIntolerance"]["entry"][0]["resource"]
        entry["patient"] = {"reference": "Patient/ext-2"}
    elif how == "first_page":
        chart.resources["Condition"]["link"] = [{"relation": "next", "url": "x"}]
    refused = _finish(doctor, asked["state"], "errado" if how == "code" else chart.code)
    assert refused.status_code in {409, 502}
    assert not chart.token or chart.token not in refused.text
    assert db_session.scalars(select(ClinicalImportBatchModel)).all() == []


def test_what_did_not_come_is_said(doctor, chart) -> None:
    notice = {"severity": "warning", "code": "incomplete", "diagnostics": "Alergias restritas."}
    chart.resources["AllergyIntolerance"]["entry"] = [
        {"resource": {"resourceType": "OperationOutcome", "issue": [notice]}}
    ]
    _, asked = _start(doctor, chart)
    batch = _finish(doctor, asked["state"], chart.code).json()
    assert {item["record_type"] for item in batch["records"]} == {"patient"}
    said = " ".join(batch["errors"])
    assert "Alergias restritas." in said
    assert all(name in said for name in ("alergias", "condições", "medicamentos em uso"))


def test_a_refusal_with_status_200_is_not_an_empty_list(doctor, chart, db_session) -> None:
    chart.resources["AllergyIntolerance"] = {"resourceType": "OperationOutcome", "issue": []}
    _, asked = _start(doctor, chart)
    assert _finish(doctor, asked["state"], chart.code).status_code == 502
    assert db_session.scalars(select(ClinicalImportBatchModel)).all() == []


def test_the_sandbox_does_not_start_outside_a_local_environment() -> None:
    production = Settings(
        environment="production", smart_issuers={"https://x.test/fhir": "a"}, auto_seed=False
    )
    with pytest.raises(UnsafeRuntimeConfiguration, match="PRESCRIPTA_SMART_ISSUERS"):
        validate_runtime_settings(production)
