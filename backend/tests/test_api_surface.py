"""Varre toda operação declarada no OpenAPI: quem não tem sessão não entra e nenhuma leitura quebra.

Nasceu do dogfood 2026-12: 97 das 248 operações nunca eram chamadas por HTTP na suíte. Não substitui
teste de comportamento; garante autorização e ausência de erro interno em cada operação, inclusive
nas que forem criadas depois.
"""

import re
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import event, func, select

from app.database.models import (
    AuditEventModel,
    ClinicalImportBatchModel,
    EmergencyProtocolRunModel,
    GeneratedReportModel,
    PatientModel,
    PrescriptionAuditModel,
    UserModel,
)
from app.database.seed import DEMO_USERS, seed_demo_data
from app.domain.user import UserRole
from app.main import app
from app.reports.service import ReportService

SPEC = app.openapi()
OPERATIONS = [
    (method.upper(), path, operation)
    for path, item in SPEC["paths"].items()
    for method, operation in item.items()
]
# Sem sessão por definição; cada uma tem teste próprio do que devolve.
PUBLIC = {
    ("GET", "/health"),
    ("GET", "/api/health"),
    ("GET", "/ready"),
    ("GET", "/api/ready"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("GET", "/api/auth/demo-accounts"),
    ("POST", "/api/auth/invitations/preview"),
    ("POST", "/api/auth/invitations/accept"),
    # O que a tela de entrada oferece, sem nada de conta nenhuma.
    ("GET", "/api/auth/options"),
    # Não dizem se a conta existe, e pedem o código que foi por e-mail.
    ("POST", "/api/auth/password/forgotten"),
    ("POST", "/api/auth/password/reset"),
    ("POST", "/api/auth/email/confirm"),
    # Conta externa: só valem com o cookie cifrado de quem começou; `test_identity_provider`.
    ("POST", "/api/auth/provider/start"),
    ("POST", "/api/auth/provider/finish"),
    ("POST", "/api/auth/provider/mfa"),
    # Pede o código do próprio endereço; `test_calendar_feed`.
    ("GET", "/api/calendar/{token}.ics"),
    ("POST", "/api/public/booking/slots"),
    ("POST", "/api/public/booking/request"),
    ("POST", "/api/portal/invitations/preview"),
    ("POST", "/api/portal/invitations/accept"),
    ("GET", "/api/portal/demo-accounts"),
    ("POST", "/api/portal/login"),
    ("POST", "/api/portal/password/forgotten"),
    ("POST", "/api/portal/password/reset"),
    # Descrevem o serviço, sem dado nenhum.
    ("GET", "/api/fhir/r4/metadata"),
    ("GET", "/api/cds-services"),
}
# Pedem a assinatura do fornecedor; `test_messages` e `test_subscriptions` cobrem quem é ouvido.
SIGNED = {("POST", "/api/messages/receipts"), ("POST", "/api/billing/webhooks/{provider}")}
# Pedem a sessão do paciente, que é outra: nenhuma conta da clínica entra.
PATIENT_ONLY = "/api/portal/"
# Pedem o código de uma conexão; `test_connections` cobre o que cada uma alcança.
MACHINE_ONLY = ("/api/fhir/r4/", "/api/cds-services/")


def _filled(path: str, value: str = "1") -> str:
    return re.sub(r"\{[^}]+\}", value, path)


def _required_query(operation: dict) -> dict[str, str]:
    values = {}
    for parameter in operation.get("parameters", []):
        if parameter["in"] == "query" and parameter.get("required"):
            kind = parameter["schema"].get("format") or parameter["schema"].get("type")
            values[parameter["name"]] = {
                "integer": "1",
                "date": "2027-01-04",
                "date-time": "2027-01-04T12:00:00Z",
            }.get(kind, "dipirona")
    return values


def test_public_operations_are_exactly_the_declared_ones(client: TestClient) -> None:
    open_operations = set()
    for method, path, _operation in OPERATIONS:
        answer = client.request(method, _filled(path), json={} if method != "GET" else None)
        if answer.status_code != 401:
            open_operations.add((method, path))
    assert open_operations == PUBLIC


@pytest.fixture
def seeded(db_session):
    seed_demo_data(db_session)
    db_session.commit()


@pytest.mark.parametrize("email", ["admin@prescripta.local", "medico@prescripta.local"])
def test_every_read_answers_without_internal_error(seeded, email: str) -> None:
    password = next(item[2] for item in DEMO_USERS if item[1] == email)
    browser = TestClient(app, raise_server_exceptions=False)
    signed_in = browser.post("/api/auth/login", json={"email": email, "password": password})
    assert signed_in.status_code == 200
    broken, answered = [], 0
    for method, path, operation in OPERATIONS:
        if method != "GET" or path.endswith("/ready") or path == "/ready":
            continue
        query = _required_query(operation)
        # Identificador existente, inexistente e malformado.
        for value in ("1", "999999", "x") if "{" in path else ("1",):
            answer = browser.get(_filled(path, value), params=query)
            answered += answer.status_code == 200
            if answer.status_code >= 500:
                broken.append((path, value, answer.status_code))
    assert broken == []
    assert answered > 25


def test_empty_body_is_refused_not_crashed(seeded) -> None:
    browser = TestClient(app, raise_server_exceptions=False)
    _name, email, password, *_rest = DEMO_USERS[0]
    broken = []
    for method, path, _operation in OPERATIONS:
        outside = path.startswith(("/api/auth/", PATIENT_ONLY))
        if method == "GET" or (method, path) in PUBLIC or outside:
            continue
        # Uma sessão por operação seria lenta; só refaz o login se a anterior a encerrou.
        if browser.get("/api/auth/me").status_code == 401:
            browser.post("/api/auth/login", json={"email": email, "password": password})
        answer = browser.request(method, _filled(path, "999999"), json={})
        if answer.status_code >= 500:
            broken.append((method, path, answer.status_code))
    assert broken == []


def test_another_institution_reads_nothing_about_a_patient(
    seeded, db_session, create_test_user
) -> None:
    doctor = next(item for item in DEMO_USERS if item[1] == "medico@prescripta.local")
    outsider = create_test_user(
        email="fora@example.test",
        password="Senha@12345",
        role=doctor[3],
        institution_id="outra-instituicao",
    )
    outsider.capabilities = sorted(
        db_session.scalar(select(UserModel).where(UserModel.email == doctor[1])).capabilities
    )
    db_session.commit()
    browser = TestClient(app)
    browser.post("/api/auth/login", json={"email": outsider.email, "password": "Senha@12345"})

    assert browser.get("/api/patients").json() == []
    leaked = [
        (path, answer.status_code)
        for method, path, operation in OPERATIONS
        if method == "GET" and "{patient_id}" in path
        and not path.startswith((PATIENT_ONLY, *MACHINE_ONLY))
        for answer in [browser.get(_filled(path), params=_required_query(operation))]
        if answer.status_code not in {403, 404}
    ]
    assert leaked == []


def _text(answer) -> str:
    if answer.headers.get("content-type", "").startswith("application/pdf"):
        return " ".join(page.extract_text() for page in PdfReader(BytesIO(answer.content)).pages)
    return answer.text


@pytest.fixture
def busy_institution(seeded, db_session) -> str:
    """Uma checagem, uma execução de protocolo, uma importação e relatórios de um paciente."""

    browser = TestClient(app)
    for email in ("admin@prescripta.local", "medico@prescripta.local"):
        password = next(item[2] for item in DEMO_USERS if item[1] == email)
        browser.post("/api/auth/login", json={"email": email, "password": password})
        if email.startswith("medico"):
            break
    patient = browser.get("/api/patients").json()[0]
    marker = "Marcador Zyx"
    db_session.get(PatientModel, patient["id"]).name = marker
    db_session.commit()
    ran = browser.post(
        "/api/protocols/hipoglicemia/run",
        json={
            "patient_id": patient["id"],
            "context": {"glucose_mg_dl": 52, "conscious": True, "can_swallow": True},
            "selected_step_orders": [1],
        },
    )
    assert ran.status_code == 200, ran.text
    owner = db_session.scalar(
        select(UserModel).where(UserModel.email == "medico@prescripta.local")
    )
    db_session.add(
        ClinicalImportBatchModel(
            institution_id=owner.institution_id,
            source_system="ficticio",
            source_type="json",
            imported_by=owner.id,
            patient_id=patient["id"],
        )
    )
    db_session.commit()
    browser.post("/api/reports/protocol-runs/1/pdf")
    return marker


@pytest.mark.parametrize("role_email", ["medico", "admin", "auditor"])
def test_no_read_of_another_institution_reveals_a_person(
    busy_institution: str, db_session, create_test_user, role_email: str
) -> None:
    template = db_session.scalar(
        select(UserModel).where(UserModel.email == f"{role_email}@prescripta.local")
    )
    outsider = create_test_user(
        email="fora@example.test",
        password="Senha@12345",
        role=UserRole(template.role),
        institution_id="outra-instituicao",
    )
    # Capacidade não falta: a única barreira que resta é a instituição.
    outsider.capabilities = sorted({*template.capabilities, "report.read", "patient.read"})
    outsider.role = template.role
    db_session.commit()
    ids = {
        str(value)
        for model in (EmergencyProtocolRunModel, ClinicalImportBatchModel, PrescriptionAuditModel)
        for value in db_session.scalars(select(model.id))
    } | {"1"}
    events = {str(value) for value in db_session.scalars(select(AuditEventModel.id))}
    protocol_ids = {
        str(value) for value in db_session.scalars(select(EmergencyProtocolRunModel.protocol_id))
    }
    browser = TestClient(app)
    browser.post("/api/auth/login", json={"email": outsider.email, "password": "Senha@12345"})
    leaked = []
    for method, path, operation in OPERATIONS:
        if method != "GET" or path.endswith("/ready"):
            continue
        candidates = [path]
        for name, values in (
            ("protocol_id", protocol_ids),
            ("event_id", events),
        ):
            token = "{" + name + "}"
            candidates = [
                item.replace(token, value)
                for item in candidates
                for value in (sorted(values) if token in item else [""])
            ]
        targets = {_filled(item, value) for item in candidates for value in sorted(ids)}
        for target in targets:
            answer = browser.get(target, params=_required_query(operation))
            if answer.status_code == 200 and busy_institution in _text(answer):
                leaked.append(target)
    assert leaked == []
    seen = browser.get("/api/audit", params={"page_size": 100})
    if seen.status_code == 200:
        authors = {item["user_id"] for item in seen.json()["items"]} - {None}
        assert authors <= {outsider.id}


def test_protocol_run_refuses_a_patient_outside_the_relationship(
    busy_institution: str, db_session, create_test_user
) -> None:
    outsider = create_test_user(
        email="fora@example.test",
        password="Senha@12345",
        role=UserRole.MEDICO,
        institution_id="outra-instituicao",
    )
    before = db_session.scalar(select(func.count(EmergencyProtocolRunModel.id)))
    run = db_session.scalar(select(EmergencyProtocolRunModel))
    browser = TestClient(app)
    browser.post("/api/auth/login", json={"email": outsider.email, "password": "Senha@12345"})
    answer = browser.post(
        f"/api/protocols/{run.protocol_id}/run",
        json={"patient_id": run.patient_id, "context": run.context, "selected_step_orders": [1]},
    )
    assert answer.status_code == 422
    assert busy_institution not in answer.text
    db_session.expire_all()
    assert db_session.scalar(select(func.count(EmergencyProtocolRunModel.id))) == before


@pytest.mark.parametrize("email", [item[1] for item in DEMO_USERS])
def test_report_list_applies_the_same_rule_as_each_report(
    busy_institution: str, db_session, email: str
) -> None:
    for index, target in enumerate(("prescription_audit", "protocol_run", "prescription_audit")):
        db_session.add(
            GeneratedReportModel(
                report_type="amostra",
                target_type=target,
                target_id=str(index + 1),
                generated_by_user_id=index + 1,
                template_version="1",
                prescripta_version="1",
                evidence_bundle_hash="0",
            )
        )
    db_session.commit()
    user = db_session.scalar(select(UserModel).where(UserModel.email == email))
    db_session.info["current_user"] = user
    service = ReportService(db_session)
    every = db_session.scalars(select(GeneratedReportModel)).all()
    allowed = {item.id for item in every if service._can_access_generated_report(item, user)}
    statements: list[str] = []
    bind = db_session.get_bind()
    event.listen(bind, "before_cursor_execute", lambda *call: statements.append(call[2]))
    listed = {item.id for item in db_session.scalars(service.reports_query())}
    assert listed == allowed
    assert len(statements) <= 1
