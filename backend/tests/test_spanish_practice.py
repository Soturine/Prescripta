"""Uma consulta de psicologia na Espanha, do convite ao arquivo da contabilidade. Tudo fictício."""

from __future__ import annotations

import csv
import io
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from test_organizations import Person, operator  # noqa: F401  (fixture)

from app.domain.country import is_well_formed

MADRID = ZoneInfo("Europe/Madrid")
PASSWORD = "Ficticia@12345"


def _ok(answer: Any) -> Any:
    assert answer.status_code < 300, answer.text
    return answer.json()


def _join(code: str, email: str) -> Person:
    _ok(Person().post("/api/auth/invitations/accept", json={"token": code, "password": PASSWORD}))
    return Person(email, PASSWORD)


def _before_the_clock_changes(today: date) -> date:
    """A última quarta-feira antes da próxima mudança de hora em Madri."""

    day = today + timedelta(days=1)
    while True:
        week = day + timedelta(days=7)
        summer, winter = (
            datetime(d.year, d.month, d.day, 10, tzinfo=MADRID).utcoffset() for d in (day, week)
        )
        if day.weekday() == 2 and summer != winter:
            return day
        day += timedelta(days=1)


@pytest.fixture
def practice(operator) -> tuple[Person, Person]:  # noqa: F811
    created = _ok(operator.post("/api/platform/organizations", json={
        "id": "gabinete-ficticio", "name": "Gabinete Ficticio", "kind": "psychology",
        "plan": "practice", "country": "ES",
        "admin_name": "Lucia Ficticia", "admin_email": "lucia@test.local",
    }))  # fmt: skip
    admin = _join(created["admin_invitation"]["token"], "lucia@test.local")
    invited = _ok(admin.post("/api/organization/invitations", json={
        "name": "Marta Ficticia", "email": "marta@test.local", "role": "psicologo",
    }))  # fmt: skip
    return admin, _join(invited["token"], "marta@test.local")


def test_a_practice_in_spain_works_from_invitation_to_accounting(practice) -> None:
    admin, marta = practice
    me = _ok(marta.get("/api/auth/me"))
    organization = me["organization"]
    assert (organization["country"], organization["locale"], organization["timezone"]) == (
        "ES", "es-ES", "Europe/Madrid",
    )  # fmt: skip

    # O paciente não precisa de documento, e o de lá é conferido pela regra de lá.
    patient = _ok(marta.post("/api/patients", json={"name": "Pablo Ficticio", "age": 34}))["id"]
    add = f"/api/patients/{patient}/identifiers"
    assert is_well_formed("NIE", "X1234567L")
    assert marta.post(
        add, json={"identifier_type": "NIE", "identifier_value": "X1234567A"}
    ).status_code == 400  # fmt: skip
    _ok(marta.post(add, json={"identifier_type": "NIE", "identifier_value": "X1234567L"}))

    # Sem recepção, quem atende marca as próprias sessões, se a administração deixar.
    wanted = [*me["capabilities"], "schedule.manage", "schedule.read_unit"]
    profile = f"/api/users/{me['id']}/clinical-profile"
    assert "schedule.manage" not in me["capabilities"]
    assert admin.patch(profile, json={"capabilities": [*wanted, "user.manage"]}).status_code == 422
    _ok(admin.patch(profile, json={"capabilities": wanted}))

    # A agenda guarda a hora de Madri: 10h continua 10h quando o relógio muda.
    first = _before_the_clock_changes(datetime.now(MADRID).date())
    place = _ok(admin.post("/api/clinic/locations", json={"name": "Consulta 1"}))
    assert place["timezone"] == "Europe/Madrid"
    session = _ok(admin.post(
        "/api/clinic/services", json={"name": "Sesion individual", "duration_minutes": 50}
    ))  # fmt: skip
    _ok(admin.post("/api/clinic/availabilities", json={
        "practitioner_id": me["id"], "location_id": place["id"], "weekday": 2,
        "start_time": "09:00", "end_time": "14:00", "valid_from": first.isoformat(),
    }))  # fmt: skip
    starts = datetime(first.year, first.month, first.day, 10, tzinfo=MADRID)
    series = _ok(marta.post(
        "/api/clinic/series",
        headers={"Idempotency-Key": "serie-ficticia-1"},
        json={"patient_id": patient, "practitioner_id": me["id"], "location_id": place["id"],
              "service_id": session["id"], "starts_at": starts.isoformat(),
              "every_weeks": 1, "count": 3},
    ))["appointments"]  # fmt: skip
    booked = [datetime.fromisoformat(item["starts_at"]) for item in series]
    assert [item.astimezone(MADRID).hour for item in booked] == [10, 10, 10]
    assert len({item.astimezone(UTC).hour for item in booked}) == 2

    # O registro nasce em espanhol, e nenhum medicamento entra nele.
    template = _ok(admin.post(
        "/api/record-templates/from-starter", json={"starter": "evolucao_psicologia"}
    ))  # fmt: skip
    assert template["title"] == "Historia clínica de psicología"
    assert marta.get("/api/medications").status_code == 403
    draft = _ok(marta.post(
        f"/api/patients/{patient}/records", json={"template_id": template["id"]}
    ))  # fmt: skip
    answers, absences = {}, {}
    for field in (f for section in draft["form"]["sections"] for f in section["fields"]):
        if field["type"] == "text":
            answers[field["key"]] = "Relato ficticio de la sesión."
        elif field["required"]:
            absences[field["key"]] = "not_asked"
    filled = _ok(marta.put(f"/api/records/{draft['id']}", json={
        "answers": answers, "absences": absences, "expected_version": draft["version"],
    }))  # fmt: skip
    signed = _ok(marta.post(
        f"/api/records/{draft['id']}/sign", json={"expected_version": filled["version"]}
    ))  # fmt: skip
    assert signed["status"] == "signed"

    # Euros, sem documento fiscal e sem dizer à contabilidade o que foi tratado.
    today = datetime.now(MADRID).date().isoformat()
    charge = _ok(admin.post("/api/finance/charges", json={
        "patient_id": patient, "due_on": today,
        "lines": [{"description": "Sesion individual", "unit_amount": 6050}],
    }))  # fmt: skip
    _ok(admin.post(
        f"/api/finance/charges/{charge['id']}/receipts", json={"amount": 6050, "method": "transfer"}
    ))  # fmt: skip
    book = admin.post(f"/api/finance/exports?since={today}&until={today}")
    rows = list(csv.DictReader(io.StringIO(book.content.decode("utf-8-sig"))))
    assert {(row["amount"], row["currency"]) for row in rows} == {("60.50", "EUR")}
    assert "Sesion" not in book.text and "psicolog" not in book.text.lower()
