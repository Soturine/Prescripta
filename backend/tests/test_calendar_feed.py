"""Calendário da equipe: um endereço secreto, só leitura, sem nada sobre o paciente."""

# As fixtures `clinic` e outras vêm de outros testes e reaparecem como parâmetro.
# ruff: noqa: F811

from __future__ import annotations

import logging
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_clinic_operations import Clinic, clinic  # noqa: F401  (fixture)

from app.core.security import digest
from app.database.clinic_models import CalendarFeedModel, ClinicAppointmentModel
from app.database.models import IdentityTokenModel, InstitutionModel, UserModel
from app.domain.ical import Event, calendar, fold
from app.main import app
from app.services.account_mail import AccountTokens

PATH = "/api/clinic/calendar-feed"


def _create(clinic: Clinic, who: str = "doctor") -> str:
    answer = clinic.client.post(PATH, headers=clinic.headers[who])
    assert answer.status_code == 201, answer.text
    assert answer.headers["cache-control"] == "no-store"
    return answer.json()["token"]


def _read(token: str):
    return TestClient(app).get(f"/api/calendar/{token}.ics")


def test_lines_are_folded_without_cutting_a_letter() -> None:
    line = "LOCATION:" + "São João " * 20
    parts = fold(line).split("\r\n")
    assert all(len(part.encode()) <= 75 for part in parts)
    assert all(part.startswith(" ") for part in parts[1:])
    assert parts[0] + "".join(part[1:] for part in parts[1:]) == line


def test_a_line_uses_up_to_75_octets_counting_the_space_it_starts_with() -> None:
    parts = fold("A" * 149).split("\r\n")
    assert [len(part) for part in parts] == [74, 75, 2]


def test_a_name_cannot_create_another_field() -> None:
    now = datetime(2027, 1, 4, 12, tzinfo=UTC)
    text = calendar([Event("a@b", 1, now, now, "Casa; Azul, 2\nX:1", "")], now=now)
    assert "SUMMARY:Casa\\; Azul\\, 2 X:1\r\n" in text


def test_the_calendar_shows_only_the_own_appointments_and_no_patient(clinic: Clinic) -> None:
    mine = clinic.book(9).json()
    cancelled = clinic.book(11).json()
    clinic.act(cancelled, "cancel", reason_code="clinic_unavailable")
    token = _create(clinic)
    answer = _read(token)
    assert answer.status_code == 200
    assert answer.headers["content-type"].startswith("text/calendar")
    assert answer.headers["cache-control"] == "private, no-store"
    text = answer.text
    assert f"UID:prescripta-{mine['id']}@" in text
    assert text.count("BEGIN:VEVENT") == 2 and "STATUS:CANCELLED" in text
    for secret in ("Ana Ficticia", "Consulta"):
        assert secret not in text
    # Hora e local são o motivo do calendário: iguais aos da agenda, em UTC.
    event = text.replace("\r\n ", "").split(f"UID:prescripta-{mine['id']}@")[1]
    event = event.split("END:VEVENT")[0]
    start, end = (
        datetime.fromisoformat(mine[key]).astimezone(UTC) for key in ("starts_at", "ends_at")
    )
    assert end > start
    for line in (
        f"DTSTART:{start:%Y%m%dT%H%M%SZ}",
        f"DTEND:{end:%Y%m%dT%H%M%SZ}",
        f"LOCATION:{mine['location']['name']}",
        "STATUS:CONFIRMED",
    ):
        assert f"{line}\r\n" in event
    assert "REFRESH-INTERVAL;VALUE=DURATION:PT60M\r\n" in text
    # Outra pessoa da equipe recebe só os dela.
    assert "BEGIN:VEVENT" not in _read(_create(clinic, "reception")).text


def test_a_new_address_turns_off_the_older_one_and_it_can_be_removed(clinic: Clinic) -> None:
    older, newer = _create(clinic), _create(clinic)
    assert _read(older).status_code == 404
    assert _read(newer).status_code == 200
    headers = clinic.headers["doctor"]
    state = clinic.client.get(PATH, headers=headers).json()
    assert state["active"] is True and state["last_read_at"]
    assert clinic.client.delete(PATH, headers=headers).status_code == 204
    assert _read(newer).status_code == 404
    assert clinic.client.get(PATH, headers=headers).json() == {
        "active": False, "created_at": None, "last_read_at": None,
    }  # fmt: skip


def test_turning_off_one_calendar_leaves_the_colleagues_alone(clinic: Clinic) -> None:
    # Uma conta criada antes e outra depois da que mexe no próprio endereço.
    people = ("reception", "doctor", "other_doctor")
    addresses = {who: _create(clinic, who) for who in people}
    addresses["doctor"] = _create(clinic, "doctor")
    assert [_read(addresses[who]).status_code for who in people] == [200, 200, 200]
    assert clinic.client.delete(PATH, headers=clinic.headers["doctor"]).status_code == 204
    assert [_read(addresses[who]).status_code for who in people] == [200, 404, 200]
    states = [clinic.client.get(PATH, headers=clinic.headers[who]).json() for who in people]
    assert [state["active"] for state in states] == [True, False, True]


def test_the_calendar_has_only_the_own_hours_from_30_days_ago_to_180_ahead(
    clinic: Clinic, db_session
) -> None:
    hours = [clinic.book(hour).json()["id"] for hour in (8, 9, 10, 11)]
    others = clinic.book(
        9, practitioner_id=clinic.ids["other_doctor"], patient_id=clinic.ids["second_patient"]
    ).json()["id"]
    now = datetime.now(UTC)
    for record, days in zip(hours, (-31, -29, 179, 181), strict=True):
        item = db_session.get_one(ClinicAppointmentModel, record)
        item.starts_at = now + timedelta(days=days)
        item.ends_at = item.starts_at + timedelta(minutes=30)
        item.occupied_until = item.ends_at
    db_session.commit()
    mine, theirs = (_read(_create(clinic, who)).text for who in ("doctor", "other_doctor"))
    assert [f"UID:prescripta-{record}@" in mine for record in hours] == [False, True, True, False]
    assert f"UID:prescripta-{others}@" not in mine
    assert theirs.count("BEGIN:VEVENT") == 1 and f"UID:prescripta-{others}@" in theirs


def test_recovering_the_password_closes_the_address_in_every_clinic(
    clinic: Clinic, db_session
) -> None:
    """Quem recupera a conta pode estar tirando dela quem entrou e copiou um endereço."""

    mine, colleague, elsewhere = (
        _create(clinic, who) for who in ("doctor", "other_doctor", "outside_doctor")
    )
    doctor = db_session.get(UserModel, clinic.ids["doctor"])
    # A mesma pessoa atende nas duas clínicas.
    db_session.get(UserModel, clinic.ids["outside_doctor"]).identity_id = doctor.identity_id
    token = "endereco-de-uso-unico"
    db_session.add(
        IdentityTokenModel(
            identity_id=doctor.identity_id, purpose="password", token_sha256=digest(token),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )  # fmt: skip
    db_session.commit()
    assert [_read(item).status_code for item in (mine, colleague, elsewhere)] == [200, 200, 200]
    AccountTokens(db_session).reset_password(token, "outra-senha-longa")
    db_session.commit()
    assert [_read(item).status_code for item in (mine, colleague, elsewhere)] == [404, 200, 404]


@pytest.mark.parametrize("change", ["inactive", "module", "closed", "another_job"])
def test_losing_access_closes_the_calendar(clinic: Clinic, db_session, change: str) -> None:
    token = _create(clinic)
    feed = db_session.scalars(select(CalendarFeedModel)).one()
    institution = db_session.get_one(InstitutionModel, feed.institution_id)
    if change == "inactive":
        db_session.get_one(UserModel, feed.user_id).is_active = False
    elif change == "module":
        institution.module_overrides = {"scheduling": False}
    elif change == "another_job":
        db_session.get_one(UserModel, feed.user_id).capabilities = ["audit.read"]
    else:
        institution.status = "archived"
    db_session.commit()
    assert _read(token).status_code == 404


def test_the_code_is_kept_only_as_a_hash_and_reading_writes_little(
    clinic: Clinic, db_session
) -> None:
    token = _create(clinic)
    _read(token)
    feed = db_session.scalars(select(CalendarFeedModel)).one()
    assert token not in str(vars(feed))
    first = feed.last_read_at
    _read(token)
    db_session.expire_all()
    assert db_session.scalars(select(CalendarFeedModel)).one().last_read_at == first
    feed.last_read_at = datetime.now(UTC) - timedelta(hours=2)
    db_session.commit()
    _read(token)
    db_session.expire_all()
    # A leitura nova avança a data; "diferente" aceitaria a data antiga posta acima.
    assert db_session.scalars(select(CalendarFeedModel)).one().last_read_at >= first


def test_the_own_request_log_appears_and_never_has_an_identifier(tmp_path) -> None:
    """Num processo só dele: a suíte já instala os próprios coletores de registro."""

    script = (
        "from fastapi.testclient import TestClient\n"
        "from app.main import app\n"
        "with TestClient(app) as client:\n"
        "    client.get('/api/calendar/segredo-do-calendario.ics')\n"
        "    client.get('/api/patients/4711')\n"
    )
    database = f"sqlite:///{(tmp_path / 'log.db').as_posix()}"
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).parents[1],
        capture_output=True,
        text=True,
        timeout=120,
        env=os.environ
        | {"PRESCRIPTA_DATABASE_URL": database, "PRESCRIPTA_AUTO_SEED": "false"},
    )
    written = result.stdout + result.stderr
    assert '"event":"http_request_complete"' in written, written[-2000:]
    assert "/patients/{patient_id}" in written
    assert "segredo-do-calendario" not in written and "4711" not in written
    assert logging.getLogger("prescripta.http").propagate
