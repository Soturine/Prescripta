"""Varre toda operação declarada no OpenAPI: quem não tem sessão não entra e nenhuma leitura quebra.

Nasceu do dogfood 2026-12: 97 das 248 operações nunca eram chamadas por HTTP na suíte. Não substitui
teste de comportamento; garante autorização e ausência de erro interno em cada operação, inclusive
nas que forem criadas depois.
"""

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database.models import UserModel
from app.database.seed import DEMO_USERS, seed_demo_data
from app.main import app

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
    ("POST", "/api/public/booking/slots"),
    ("POST", "/api/public/booking/request"),
}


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
        if method == "GET" or (method, path) in PUBLIC or path.startswith("/api/auth/"):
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
        email="fora@example.test", password="Senha@12345", role=doctor[3]
    )
    outsider.institution_id = "outra-instituicao"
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
        for answer in [browser.get(_filled(path), params=_required_query(operation))]
        if answer.status_code not in {403, 404}
    ]
    assert leaked == []
