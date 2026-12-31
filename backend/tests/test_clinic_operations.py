"""Agenda clínica: regras puras, fluxo completo, conflito, isolamento e concorrência real."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.clinic_models import (
    ClinicAppointmentEventModel,
    ClinicAppointmentModel,
    ClinicBookingInviteModel,
    ClinicReminderModel,
    ClinicServiceModel,
)
from app.database.models import (
    AuditEventModel,
    CareEpisodeAssignmentModel,
    CareTeamMembershipModel,
    PatientClinicalTimelineEventModel,
    PatientModel,
    PrescriptionAuditModel,
    UserModel,
)
from app.domain.clinic import (
    AppointmentStatus,
    SlotConflictError,
    WeeklyWindow,
    as_utc,
    free_slots,
    neutral_reminder,
    next_status,
    windows_on,
)
from app.domain.user import Capability, UserRole
from app.main import app
from app.services.clinic_service import ENCOUNTER_CAPABILITIES, ClinicService

SP = ZoneInfo("America/Sao_Paulo")
NY = ZoneInfo("America/New_York")
POSTGRES = os.getenv("PRESCRIPTA_TEST_DATABASE_URL", "").startswith("postgresql")


# Regras puras ---------------------------------------------------------------------------------


def _window(weekday: int, start: time, end: time, **extra: Any) -> WeeklyWindow:
    return WeeklyWindow(weekday, start, end, extra.get("since", date(2020, 1, 1)), None)


def test_local_hours_follow_daylight_saving_instead_of_a_fixed_offset() -> None:
    windows = [_window(0, time(9), time(10))]
    winter = windows_on(date(2027, 3, 8), windows, NY)[0][0]
    summer = windows_on(date(2027, 3, 15), windows, NY)[0][0]
    assert (winter.hour, summer.hour) == (14, 13)


def test_nonexistent_and_repeated_hours_neither_vanish_nor_duplicate() -> None:
    # 14/03/2027: 02:00 salta para 03:00. A janela 01-04 dura duas horas reais.
    start, end = windows_on(date(2027, 3, 14), [_window(6, time(1), time(4))], NY)[0]
    assert end - start == timedelta(hours=2)
    # 07/11/2027: 01:00 acontece duas vezes. A janela 00-04 dura cinco horas reais.
    start, end = windows_on(date(2027, 11, 7), [_window(6, time(0), time(4))], NY)[0]
    assert end - start == timedelta(hours=5)
    slots = list(
        free_slots(
            [(start, end)],
            [],
            duration=timedelta(hours=1),
            buffer=timedelta(0),
            not_before=start,
        )
    )
    assert len({slot[0] for slot in slots}) == len(slots)


def test_slots_respect_buffer_and_accept_adjacent_bookings() -> None:
    begin = datetime(2027, 1, 4, 11, tzinfo=UTC)
    busy = [(begin + timedelta(minutes=30), begin + timedelta(minutes=60))]

    def starts(buffer: int) -> list[int]:
        return [
            int((slot[0] - begin).total_seconds() / 60)
            for slot in free_slots(
                [(begin, begin + timedelta(hours=2))],
                busy,
                duration=timedelta(minutes=30),
                buffer=timedelta(minutes=buffer),
                not_before=begin,
            )
        ]

    assert starts(0) == [0, 60, 90]
    assert starts(10) == [60, 90]


@pytest.mark.parametrize("final", ["completed", "cancelled", "no_show"])
def test_final_states_accept_no_action(final: str) -> None:
    for action in ("approve", "confirm", "check_in", "cancel", "no_show"):
        with pytest.raises(SlotConflictError):
            next_status(final, action)


def test_reminder_text_reveals_only_time_and_place() -> None:
    body = neutral_reminder(datetime(2027, 1, 4, 12, tzinfo=UTC), SP, "Unidade Central")
    assert body == "Você tem um compromisso em 04/01/2027 às 09:00, Unidade Central."


# API ------------------------------------------------------------------------------------------


@dataclass
class Clinic:
    client: TestClient
    headers: dict[str, dict[str, str]]
    ids: dict[str, int]
    day: date

    def at(self, hour: int, minute: int = 0) -> str:
        return datetime.combine(self.day, time(hour, minute), tzinfo=SP).isoformat()

    def booking(self, hour: int = 9, minute: int = 0, **extra: Any) -> dict[str, Any]:
        return {
            "patient_id": self.ids["patient"],
            "practitioner_id": self.ids["doctor"],
            "location_id": self.ids["location"],
            "service_id": self.ids["service"],
            "starts_at": self.at(hour, minute),
        } | extra

    def book(self, *args: Any, who: str = "reception", key: str | None = None, **extra: Any):
        headers = self.headers[who] | ({"Idempotency-Key": key} if key else {})
        return self.client.post(
            "/api/clinic/appointments", headers=headers, json=self.booking(*args, **extra)
        )

    def act(self, appointment: dict, action: str, who: str = "reception", **extra: Any):
        return self.client.post(
            f"/api/clinic/appointments/{appointment['id']}/transition",
            headers=self.headers[who],
            json={"action": action, "expected_version": appointment["version"]} | extra,
        )


@pytest.fixture
def clinic(
    client: TestClient,
    create_test_user: Callable[..., UserModel],
    auth_headers: Callable[[str, str], dict[str, str]],
    db_session: Session,
) -> Clinic:
    people = {
        "admin": (UserRole.ADMIN, "demo"),
        "reception": (UserRole.RECEPCAO, "demo"),
        "doctor": (UserRole.MEDICO, "demo"),
        "other_doctor": (UserRole.MEDICO, "demo"),
        "outsider": (UserRole.RECEPCAO, "outra"),
        "outside_doctor": (UserRole.MEDICO, "outra"),
    }
    headers, ids = {}, {}
    for name, (role, institution) in people.items():
        email = f"{name}@clinic.test"
        ids[name] = create_test_user(email=email, role=role, institution_id=institution).id
        headers[name] = auth_headers(email, "Admin@12345")
    patients = [
        PatientModel(
            name=name, age=40, weight_kg=70, institution_id=institution, allergies=["segredo"]
        )
        for name, institution in (
            ("Ana Ficticia", "demo"),
            ("Bia Ficticia", "demo"),
            ("Caio Alheio", "outra"),
        )
    ]
    db_session.add_all(patients)
    db_session.commit()
    ids |= {
        "patient": patients[0].id,
        "second_patient": patients[1].id,
        "foreign_patient": patients[2].id,
    }

    def create(path: str, payload: dict[str, Any]) -> int:
        response = client.post(f"/api/clinic/{path}", headers=headers["admin"], json=payload)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    ids["location"] = create("locations", {"name": "Unidade"})
    ids["service"] = create(
        "services", {"name": "Consulta", "duration_minutes": 30, "buffer_minutes": 10}
    )
    ids["room"] = create("resources", {"location_id": ids["location"], "name": "Sala 1"})
    day = datetime.now(SP).date() + timedelta(days=7)
    for practitioner in ("doctor", "other_doctor"):
        create(
            "availabilities",
            {
                "practitioner_id": ids[practitioner],
                "location_id": ids["location"],
                "weekday": day.weekday(),
                "start_time": "08:00",
                "end_time": "12:00",
                "valid_from": str(datetime.now(SP).date()),
            },
        )
    return Clinic(client, headers, ids, day)


def _move_to_today(db: Session, appointment_id: int, *, started_minutes_ago: int = 5) -> None:
    """O fluxo do dia não espera uma semana: desloca a reserva já criada."""

    record = db.get(ClinicAppointmentModel, appointment_id)
    now = datetime.now(UTC)
    start = now - timedelta(minutes=started_minutes_ago)
    if start.astimezone(SP).date() != now.astimezone(SP).date():
        start = now
    record.starts_at = start
    record.ends_at = start + timedelta(minutes=30)
    record.occupied_until = start + timedelta(minutes=40)
    db.commit()


def test_full_journey_opens_scoped_clinical_access_and_closes_it(
    clinic: Clinic, db_session: Session
) -> None:
    booked = clinic.book(reminder_opt_in=True)
    assert booked.status_code == 201, booked.text
    record = booked.json()
    assert record["status"] == "scheduled"
    chart = f"/api/patients/{clinic.ids['patient']}"
    assert clinic.client.get(chart, headers=clinic.headers["doctor"]).status_code == 404

    record = clinic.act(record, "confirm").json()
    _move_to_today(db_session, record["id"])
    record = clinic.act(record, "check_in").json()
    # Chegada na recepção ainda não abre o prontuário.
    assert clinic.client.get(chart, headers=clinic.headers["doctor"]).status_code == 404

    url = f"/api/clinic/appointments/{record['id']}/encounter"
    params = {"expected_version": record["version"]}
    for intruder in ("other_doctor", "reception"):
        denied = clinic.client.post(url, headers=clinic.headers[intruder], params=params)
        assert denied.status_code in {403, 404}
    started = clinic.client.post(url, headers=clinic.headers["doctor"], params=params)
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "in_progress"
    assert clinic.client.get(chart, headers=clinic.headers["doctor"]).status_code == 200
    assert clinic.client.get(chart, headers=clinic.headers["other_doctor"]).status_code == 404

    finish = f"/api/clinic/encounters/{started.json()['encounter']['id']}/finish"
    done = clinic.client.post(
        finish, headers=clinic.headers["doctor"], json={"follow_up_days": 30}
    )
    assert done.json()["status"] == "completed"
    assert done.json()["encounter"]["follow_up_days"] == 30
    again = clinic.client.post(finish, headers=clinic.headers["doctor"], json={})
    assert again.status_code == 409
    assert clinic.client.get(chart, headers=clinic.headers["doctor"]).status_code == 404

    history = clinic.client.get(
        f"/api/clinic/appointments/{record['id']}/events", headers=clinic.headers["reception"]
    ).json()
    assert [event["action"] for event in history] == [
        "create",
        "confirm",
        "check_in",
        "start_encounter",
        "finish_encounter",
    ]
    # Agenda não fabrica prescrição nem evento clínico que alimente pesquisa.
    for model in (PrescriptionAuditModel, PatientClinicalTimelineEventModel):
        assert db_session.scalar(select(func.count()).select_from(model)) == 0


def _start_a_visit(clinic: Clinic, db: Session, hour: int) -> int:
    record = clinic.book(hour).json()
    record = clinic.act(record, "confirm").json()
    _move_to_today(db, record["id"])
    record = clinic.act(record, "check_in").json()
    started = clinic.client.post(
        f"/api/clinic/appointments/{record['id']}/encounter",
        headers=clinic.headers["doctor"],
        params={"expected_version": record["version"]},
    ).json()
    return started["encounter"]["id"]


def _finish_a_visit(clinic: Clinic, db: Session, hour: int, **choice: Any) -> dict:
    done = clinic.client.post(
        f"/api/clinic/encounters/{_start_a_visit(clinic, db, hour)}/finish",
        headers=clinic.headers["doctor"],
        json=choice,
    )
    assert done.status_code == 200, done.text
    # Libera o horário de agora: outra visita do mesmo teste também acontece hoje.
    record = db.scalars(
        select(ClinicAppointmentModel).order_by(ClinicAppointmentModel.id.desc()).limit(1)
    ).one()
    for name in ("starts_at", "ends_at", "occupied_until"):
        setattr(record, name, as_utc(getattr(record, name)) - timedelta(days=record.id))
    db.commit()
    return done.json()


def test_only_who_attends_ends_the_visit(clinic: Clinic, db_session: Session) -> None:
    finish = f"/api/clinic/encounters/{_start_a_visit(clinic, db_session, 9)}/finish"
    # Vê a agenda inteira e atende, mas este atendimento é de outra pessoa.
    colleague = db_session.get(UserModel, clinic.ids["other_doctor"])
    colleague.capabilities = [*colleague.capabilities, "schedule.read_unit"]
    db_session.commit()
    other = clinic.client.post(finish, headers=clinic.headers["other_doctor"], json={})
    assert other.status_code == 404
    assert clinic.client.post(finish, headers=clinic.headers["doctor"], json={}).status_code == 200


def test_a_professional_may_keep_following_for_a_stated_time(
    clinic: Clinic, db_session: Session
) -> None:
    patient = clinic.ids["patient"]
    chart = f"/api/patients/{patient}"
    follow_up = f"/api/access/patients/{patient}/follow-up"
    doctor, other = clinic.headers["doctor"], clinic.headers["other_doctor"]
    _finish_a_visit(clinic, db_session, 9, keep_access_days=30)

    assert clinic.client.get(chart, headers=doctor).status_code == 200
    # O acompanhamento é de quem atendeu, não da equipe inteira.
    assert clinic.client.get(chart, headers=other).status_code == 404
    until = datetime.fromisoformat(clinic.client.get(follow_up, headers=doctor).json()["until"])
    assert timedelta(days=29) < until - datetime.now(UTC) <= timedelta(days=30)
    assert clinic.client.get(follow_up, headers=other).status_code == 404

    membership = db_session.scalars(select(CareTeamMembershipModel)).one()
    assert set(membership.capabilities) <= ENCOUNTER_CAPABILITIES
    event = db_session.scalars(
        select(AuditEventModel).where(AuditEventModel.action == "care_team.assign")
    ).one()
    assert event.details["source"] == "encounter"

    assert clinic.client.post(f"{follow_up}/end", headers=doctor).status_code == 204
    assert clinic.client.get(chart, headers=doctor).status_code == 404


def test_the_administration_sees_and_ends_a_follow_up(
    clinic: Clinic, db_session: Session
) -> None:
    _finish_a_visit(clinic, db_session, 9, keep_access_days=30)
    admin, doctor = clinic.headers["admin"], clinic.headers["doctor"]
    path = "/api/access/follow-ups"
    (row,) = clinic.client.get(path, headers=admin).json()
    assert set(row) == {"id", "professional_name", "patient_name", "until"}
    assert clinic.client.get(path, headers=doctor).status_code == 403

    ended = clinic.client.post(
        f"/api/access/care-team/{row['id']}/revoke",
        headers=admin,
        json={"reason": "Mudança de equipe"},
    )
    assert ended.status_code == 200
    assert clinic.client.get(path, headers=admin).json() == []
    chart = f"/api/patients/{clinic.ids['patient']}"
    assert clinic.client.get(chart, headers=doctor).status_code == 404


def test_ending_a_visit_does_not_give_back_a_revoked_access(
    clinic: Clinic, db_session: Session
) -> None:
    doctor = clinic.headers["doctor"]
    encounter = _start_a_visit(clinic, db_session, 9)
    link = db_session.scalars(select(CareEpisodeAssignmentModel)).one()
    revoked = clinic.client.post(
        f"/api/access/care-episodes/{link.id}/revoke",
        headers=clinic.headers["admin"],
        json={"reason": "Conflito de interesse"},
    )
    assert revoked.status_code == 200
    finish = f"/api/clinic/encounters/{encounter}/finish"
    refused = clinic.client.post(finish, headers=doctor, json={"keep_access_days": 180})
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "access_revoked")
    assert clinic.client.post(finish, headers=doctor, json={}).status_code == 200
    chart = f"/api/patients/{clinic.ids['patient']}"
    assert clinic.client.get(chart, headers=doctor).status_code == 404


def test_the_follow_up_expires_and_a_new_visit_renews_it(
    clinic: Clinic, db_session: Session
) -> None:
    chart = f"/api/patients/{clinic.ids['patient']}"
    doctor = clinic.headers["doctor"]
    _finish_a_visit(clinic, db_session, 9, keep_access_days=180)
    membership = db_session.scalars(select(CareTeamMembershipModel)).one()
    longest = membership.expires_at
    _finish_a_visit(clinic, db_session, 11, keep_access_days=30)
    db_session.expire_all()
    # Um prazo menor não encurta o que já valia, e a segunda visita não duplica o vínculo.
    assert db_session.scalars(select(CareTeamMembershipModel)).one().expires_at == longest

    membership = db_session.scalars(select(CareTeamMembershipModel)).one()
    membership.starts_at = datetime.now(UTC) - timedelta(days=200)
    membership.expires_at = datetime.now(UTC) - timedelta(days=1)
    db_session.commit()
    assert clinic.client.get(chart, headers=doctor).status_code == 404

    _finish_a_visit(clinic, db_session, 10, keep_access_days=30)
    assert clinic.client.get(chart, headers=doctor).status_code == 200


@pytest.mark.parametrize("days", [0, 181])
def test_the_follow_up_has_a_ceiling(clinic: Clinic, days: int) -> None:
    refused = clinic.client.post(
        "/api/clinic/encounters/1/finish",
        headers=clinic.headers["doctor"],
        json={"keep_access_days": days},
    )
    assert refused.status_code == 422
    assert [item["loc"][-1] for item in refused.json()["detail"]] == ["keep_access_days"]


def test_overlaps_are_refused_for_practitioner_patient_and_room(clinic: Clinic) -> None:
    room = clinic.ids["room"]
    assert clinic.book(9, resource_id=room).status_code == 201
    second = clinic.ids["second_patient"]
    other = clinic.ids["other_doctor"]
    # 09:30 cai no intervalo de 10 minutos depois da consulta.
    cases = [
        (clinic.book(9, 30, patient_id=second), "practitioner_busy"),
        (clinic.book(9, 0, practitioner_id=other), "patient_busy"),
        (clinic.book(9, 0, practitioner_id=other, patient_id=second, resource_id=room),
         "resource_busy"),
    ]
    for response, code in cases:
        assert (response.status_code, response.json()["detail"]["code"]) == (409, code)
    assert clinic.book(9, 40, patient_id=second).status_code == 201


def test_booking_needs_availability_and_fit_in_never_allows_overlap(clinic: Clinic) -> None:
    outside = clinic.book(13)
    assert outside.json()["detail"]["code"] == "outside_availability"
    assert clinic.book(11, 45).json()["detail"]["code"] == "outside_availability"
    assert clinic.book(13, fit_in=True).status_code == 201
    clash = clinic.book(13, fit_in=True, patient_id=clinic.ids["second_patient"])
    assert clash.status_code == 409
    naive = clinic.booking() | {"starts_at": f"{clinic.day}T09:00:00"}
    response = clinic.client.post(
        "/api/clinic/appointments", headers=clinic.headers["reception"], json=naive
    )
    assert response.status_code == 422


def test_block_hides_slots_and_reports_existing_bookings(clinic: Clinic) -> None:
    clinic.book(9)
    block = {
        "practitioner_id": clinic.ids["doctor"],
        "kind": "vacation",
        "starts_at": clinic.at(8),
        "ends_at": clinic.at(12),
    }
    created = clinic.client.post(
        "/api/clinic/blocks", headers=clinic.headers["admin"], json=block
    )
    assert created.json()["affected_appointments"] == 1
    params = {
        "service_id": clinic.ids["service"],
        "location_id": clinic.ids["location"],
        "date_from": str(clinic.day),
        "days": 1,
    }
    slots = clinic.client.get(
        "/api/clinic/slots", headers=clinic.headers["reception"], params=params
    ).json()
    assert {slot["practitioner"]["id"] for slot in slots} == {clinic.ids["other_doctor"]}
    assert clinic.book(10).json()["detail"]["code"] == "blocked"


def test_failed_reschedule_keeps_the_old_slot(clinic: Clinic) -> None:
    first = clinic.book(9).json()
    clinic.book(10, patient_id=clinic.ids["second_patient"])
    first = clinic.act(first, "confirm").json()
    url = f"/api/clinic/appointments/{first['id']}/reschedule"
    body = {"expected_version": first["version"], "reason_code": "patient_request"}
    headers = clinic.headers["reception"]
    clash = clinic.client.post(url, headers=headers, json=body | {"starts_at": clinic.at(10)})
    assert clash.status_code == 409
    day = {"starts_from": clinic.at(0), "starts_until": clinic.at(23)}
    agenda = clinic.client.get("/api/clinic/appointments", headers=headers, params=day).json()
    kept = next(item for item in agenda if item["id"] == first["id"])
    assert (kept["status"], kept["version"]) == ("confirmed", first["version"])
    assert datetime.fromisoformat(kept["starts_at"]) == datetime.fromisoformat(clinic.at(9))

    # Meia hora depois, sobre o próprio horário antigo, é permitido.
    moved = clinic.client.post(url, headers=headers, json=body | {"starts_at": clinic.at(9, 15)})
    assert moved.status_code == 200, moved.text
    assert moved.json()["status"] == "scheduled"
    stale = clinic.client.post(url, headers=headers, json=body | {"starts_at": clinic.at(11)})
    assert stale.json()["detail"]["code"] == "stale_version"


def test_cancel_needs_reason_keeps_history_and_frees_the_slot(
    clinic: Clinic, db_session: Session
) -> None:
    record = clinic.book(9, reminder_opt_in=True).json()
    assert clinic.act(record, "cancel").json()["detail"]["code"] == "reason_required"
    assert clinic.act(record, "no_show").json()["detail"]["code"] == "too_early"
    assert clinic.act(record, "check_in").json()["detail"]["code"] == "wrong_day"
    cancelled = clinic.act(record, "cancel", reason_code="patient_request")
    assert cancelled.json()["status"] == "cancelled"
    assert clinic.book(9, patient_id=clinic.ids["second_patient"]).status_code == 201
    events = db_session.scalars(
        select(ClinicAppointmentEventModel.action).where(
            ClinicAppointmentEventModel.appointment_id == record["id"]
        )
    ).all()
    assert events == ["create", "cancel"]
    assert db_session.scalars(select(ClinicReminderModel.status)).all() == ["cancelled"]


def test_replay_with_the_same_key_books_once(clinic: Clinic, db_session: Session) -> None:
    first = clinic.book(9, key="chave-unica-1")
    replay = clinic.book(9, key="chave-unica-1")
    assert (first.status_code, replay.json()["id"]) == (201, first.json()["id"])
    changed = clinic.book(10, key="chave-unica-1")
    assert changed.json()["detail"]["code"] == "idempotency_key_reused"
    assert db_session.scalar(select(func.count()).select_from(ClinicAppointmentModel)) == 1


def test_reception_reaches_only_administrative_data(
    clinic: Clinic, db_session: Session
) -> None:
    user = db_session.get(UserModel, clinic.ids["reception"])
    assert set(user.capabilities) == {
        Capability.SCHEDULE_READ_UNIT.value,
        Capability.SCHEDULE_MANAGE.value,
        Capability.PORTAL_MANAGE.value,
    }
    headers = clinic.headers["reception"]
    found = clinic.client.get("/api/clinic/patients", headers=headers, params={"q": "fictic"})
    assert [set(item) for item in found.json()] == [{"id", "name", "birth_date"}] * 2
    assert "segredo" not in found.text
    # Curinga do LIKE é texto, não "traga todos".
    assert clinic.client.get(
        "/api/clinic/patients", headers=headers, params={"q": "%%"}
    ).json() == []
    patient = clinic.ids["patient"]
    for path in (
        "patients",
        f"patients/{patient}",
        f"patients/{patient}/documents",
        "medications",
        "reports",
        "audit",
        "research/studies",
        "dashboard",
        "users",
        f"portal-admin/patients/{patient}/shares",
        "portal-admin/uploads",
    ):
        status = clinic.client.get(f"/api/{path}", headers=headers).status_code
        assert status in {403, 404}, (path, status)
    audit = db_session.scalars(
        select(AuditEventModel).where(AuditEventModel.action == "clinic.directory.searched")
    ).all()
    assert audit and all("fictic" not in str(event.details) for event in audit)


def test_each_role_sees_only_its_part_of_the_schedule(clinic: Clinic) -> None:
    clinic.book(9)
    clinic.book(
        9, practitioner_id=clinic.ids["other_doctor"], patient_id=clinic.ids["second_patient"]
    )
    params = {"starts_from": clinic.at(0), "starts_until": clinic.at(23)}

    def agenda(who: str, **extra: Any):
        return clinic.client.get(
            "/api/clinic/appointments", headers=clinic.headers[who], params=params | extra
        )

    assert len(agenda("reception").json()) == 2
    assert [item["practitioner"]["id"] for item in agenda("doctor").json()] == [
        clinic.ids["doctor"]
    ]
    assert agenda("doctor", practitioner_id=clinic.ids["other_doctor"]).json() == []
    assert agenda("admin").status_code == 403
    assert clinic.book(10, who="doctor").status_code == 403
    assert clinic.book(10, who="admin").status_code == 403


def test_other_institution_gets_not_found_everywhere(clinic: Clinic) -> None:
    record = clinic.book(9).json()
    headers = clinic.headers["outsider"]
    client = clinic.client
    day = {"starts_from": clinic.at(0), "starts_until": clinic.at(23)}
    assert client.get("/api/clinic/appointments", headers=headers, params=day).json() == []
    assert client.get("/api/clinic/setup", headers=headers).json()["locations"] == []
    base = f"/api/clinic/appointments/{record['id']}"
    assert client.get(f"{base}/events", headers=headers).status_code == 404
    assert clinic.act(record, "cancel", who="outsider", reason_code="other").status_code == 404
    moved = client.post(
        f"{base}/reschedule",
        headers=headers,
        json={"starts_at": clinic.at(10), "expected_version": 1, "reason_code": "other"},
    )
    assert moved.status_code == 404
    assert clinic.book(10, who="outsider").status_code == 404
    # Nem a recepção da casa consegue agendar com id de fora.
    for field, foreign in (
        ("patient_id", clinic.ids["foreign_patient"]),
        ("practitioner_id", clinic.ids["outside_doctor"]),
    ):
        assert clinic.book(10, **{field: foreign}).status_code == 404


def test_waitlist_booking_closes_the_request(clinic: Clinic) -> None:
    headers = clinic.headers["reception"]
    body = {
        "patient_id": clinic.ids["patient"],
        "service_id": clinic.ids["service"],
        "location_id": clinic.ids["location"],
    }
    waiting = clinic.client.post("/api/clinic/waitlist", headers=headers, json=body).json()
    repeated = clinic.client.post("/api/clinic/waitlist", headers=headers, json=body)
    assert repeated.json()["detail"]["code"] == "already_waiting"
    wrong = clinic.book(
        9, waitlist_id=waiting["id"], patient_id=clinic.ids["second_patient"]
    )
    assert wrong.status_code == 409
    assert clinic.book(9, waitlist_id=waiting["id"]).status_code == 201
    assert clinic.client.get("/api/clinic/waitlist", headers=headers).json() == []


def test_metrics_expose_denominators_and_never_invent_a_rate(
    clinic: Clinic, db_session: Session
) -> None:
    params = {
        "location_id": clinic.ids["location"],
        "date_from": str(clinic.day),
        "date_to": str(clinic.day),
    }

    def metrics() -> dict[str, Any]:
        return clinic.client.get(
            "/api/clinic/metrics", headers=clinic.headers["admin"], params=params
        ).json()

    clinic.book(9)
    before = metrics()
    # Dois profissionais, quatro horas cada.
    assert (before["offered_minutes"], before["booked_minutes"]) == (480, 30)
    assert before["occupancy_rate"] == 0.0625
    assert before["no_show_rate"] is None and before["median_wait_minutes"] is None

    record = clinic.book(10, patient_id=clinic.ids["second_patient"]).json()
    _move_to_today(db_session, record["id"])
    missed = clinic.act(record, "no_show")
    assert missed.status_code == 200, missed.text
    params |= {"date_from": str(datetime.now(SP).date())}
    after = metrics()
    assert (after["attended_or_missed"], after["no_show_rate"]) == (1, 1.0)
    assert clinic.client.get(
        "/api/clinic/metrics", headers=clinic.headers["doctor"], params=params
    ).status_code == 403


def test_reminders_are_opt_in_neutral_and_sent_once(
    clinic: Clinic, db_session: Session
) -> None:
    clinic.book(9)
    record = clinic.book(10, reminder_opt_in=True, patient_id=clinic.ids["second_patient"]).json()
    reminder = db_session.scalar(select(ClinicReminderModel))
    assert reminder.appointment_id == record["id"]
    reminder.due_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.commit()

    def dispatch() -> dict[str, int]:
        return clinic.client.post(
            "/api/clinic/reminders/dispatch", headers=clinic.headers["admin"]
        ).json()

    assert dispatch() == {"sent": 1, "cancelled": 0}
    assert dispatch() == {"sent": 0, "cancelled": 0}
    db_session.expire_all()
    body = db_session.scalar(select(ClinicReminderModel.body))
    for private in ("Bia", "Consulta", "Usuario"):
        assert private not in body


# Solicitação pelo paciente ----------------------------------------------------------------------


@pytest.fixture
def public_booking() -> None:
    object.__setattr__(settings, "public_booking_enabled", True)
    yield
    object.__setattr__(settings, "public_booking_enabled", False)


def _invite(clinic: Clinic):
    return clinic.client.post(
        "/api/clinic/invites",
        headers=clinic.headers["reception"],
        json={
            "patient_id": clinic.ids["patient"],
            "service_id": clinic.ids["service"],
            "location_id": clinic.ids["location"],
            "practitioner_id": clinic.ids["doctor"],
        },
    )


def test_public_booking_is_off_by_default(clinic: Clinic) -> None:
    assert _invite(clinic).status_code == 404
    body = {"token": "x" * 40, "date_from": str(clinic.day)}
    assert clinic.client.post("/api/public/booking/slots", json=body).status_code == 404


def test_invite_requests_one_slot_and_waits_for_a_person(
    clinic: Clinic, db_session: Session, public_booking: None
) -> None:
    token = _invite(clinic).json()["token"]
    stored = db_session.scalar(select(ClinicBookingInviteModel.token_sha256))
    assert token not in stored
    anonymous = TestClient(app)
    slots = anonymous.post(
        "/api/public/booking/slots", json={"token": token, "date_from": str(clinic.day)}
    )
    assert slots.status_code == 200, slots.text
    # Nem paciente, nem profissional, nem serviço saem nesta resposta.
    assert set(slots.json()) == {"timezone", "location_name", "slots"}
    chosen = {"token": token, "starts_at": slots.json()["slots"][0]}
    asked = anonymous.post("/api/public/booking/request", json=chosen)
    assert asked.status_code == 201, asked.text
    assert anonymous.post("/api/public/booking/request", json=chosen).status_code == 404
    record = db_session.scalar(select(ClinicAppointmentModel))
    assert (record.status, record.origin) == (AppointmentStatus.REQUESTED, "patient_request")
    approved = clinic.act({"id": record.id, "version": 1}, "approve")
    assert approved.json()["status"] == "scheduled"


def test_guessing_invites_is_uniform_and_throttled(
    clinic: Clinic, db_session: Session, public_booking: None
) -> None:
    token = _invite(clinic).json()["token"]
    invite = db_session.scalar(select(ClinicBookingInviteModel))
    invite.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()

    def attempt(value: str):
        return clinic.client.post(
            "/api/public/booking/slots", json={"token": value, "date_from": str(clinic.day)}
        )

    expired, unknown = attempt(token), attempt("y" * 43)
    assert expired.status_code == unknown.status_code == 404
    assert expired.json() == unknown.json()
    statuses = [attempt("z" * 43).status_code for _ in range(4)]
    assert statuses[-1] == 429


def test_invite_follows_the_same_rules_as_the_reception(
    clinic: Clinic, db_session: Session, public_booking: None
) -> None:
    token = _invite(clinic).json()["token"]
    far = {"token": token, "date_from": "9999-12-31"}
    assert clinic.client.post("/api/public/booking/slots", json=far).status_code == 422
    db_session.get(ClinicServiceModel, clinic.ids["service"]).active = False
    db_session.commit()
    asked = clinic.client.post(
        "/api/public/booking/request", json={"token": token, "starts_at": clinic.at(9)}
    )
    assert asked.json()["detail"]["code"] == "inactive"
    assert db_session.scalar(select(func.count()).select_from(ClinicAppointmentModel)) == 0


def test_replay_of_a_waitlist_booking_returns_the_booking(clinic: Clinic) -> None:
    waiting = clinic.client.post(
        "/api/clinic/waitlist",
        headers=clinic.headers["reception"],
        json={
            "patient_id": clinic.ids["patient"],
            "service_id": clinic.ids["service"],
            "location_id": clinic.ids["location"],
        },
    ).json()
    first, again = (clinic.book(9, key="espera-1", waitlist_id=waiting["id"]) for _ in range(2))
    assert (first.status_code, again.status_code) == (201, 201)
    assert first.json()["id"] == again.json()["id"]
    other_key = clinic.book(10, key="espera-2", waitlist_id=waiting["id"])
    assert other_key.json()["detail"]["code"] == "waitlist_closed"


# Concorrência -----------------------------------------------------------------------------------

postgres_only = pytest.mark.skipif(not POSTGRES, reason="restrição de exclusão é do PostgreSQL")


@pytest.fixture
def busy_clinic(concurrent_database: None, clinic: Clinic, db_session: Session) -> Clinic:
    db_session.rollback()  # Não segura leitura aberta enquanto os outros disputam.
    return clinic


def _race(calls: list[Callable[[], Any]]) -> list[Any]:
    barrier = threading.Barrier(len(calls))
    results: list[Any] = [None] * len(calls)

    def run(index: int) -> None:
        barrier.wait()
        results[index] = calls[index]()

    threads = [threading.Thread(target=run, args=(index,)) for index in range(len(calls))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return results


def test_concurrent_requests_for_one_slot_have_one_winner(busy_clinic: Clinic) -> None:
    clinic = busy_clinic
    for hour in (8, 9, 10, 11):
        responses = _race(
            [
                lambda hour=hour: clinic.book(hour),
                lambda hour=hour: clinic.book(hour, patient_id=clinic.ids["second_patient"]),
                lambda hour=hour: clinic.book(hour, practitioner_id=clinic.ids["other_doctor"]),
            ]
        )
        codes = [response.status_code for response in responses]
        assert set(codes) <= {201, 409}, [response.text for response in responses]
        # Os dois primeiros disputam o profissional; primeiro e terceiro, a mesma pessoa.
        assert 1 <= codes.count(201) <= 2
        assert not (codes[0] == 201 and 201 in codes[1:])


def test_concurrent_moves_into_one_slot_lose_no_booking(
    busy_clinic: Clinic, db_session: Session
) -> None:
    clinic = busy_clinic
    first = clinic.book(8).json()
    second = clinic.book(9, patient_id=clinic.ids["second_patient"]).json()

    def move(record: dict[str, Any]):
        return clinic.client.post(
            f"/api/clinic/appointments/{record['id']}/reschedule",
            headers=clinic.headers["reception"],
            json={
                "starts_at": clinic.at(11),
                "expected_version": 1,
                "reason_code": "patient_request",
            },
        )

    responses = _race([lambda: move(first), lambda: move(second)])
    assert sorted(item.status_code for item in responses) == [200, 409]
    starts = db_session.scalars(select(ClinicAppointmentModel.starts_at)).all()
    hours = sorted(as_utc(start).astimezone(SP).hour for start in starts)
    assert hours in ([8, 11], [9, 11])


def test_same_key_in_parallel_books_once(busy_clinic: Clinic, db_session: Session) -> None:
    clinic = busy_clinic
    responses = _race([lambda: clinic.book(9, key="corrida-de-chave")] * 3)
    assert {item.status_code for item in responses} == {201}
    assert len({item.json()["id"] for item in responses}) == 1
    assert db_session.scalar(select(func.count()).select_from(ClinicAppointmentModel)) == 1


def test_one_waitlist_entry_becomes_one_booking(
    busy_clinic: Clinic, db_session: Session
) -> None:
    clinic = busy_clinic
    waiting = clinic.client.post(
        "/api/clinic/waitlist",
        headers=clinic.headers["reception"],
        json={
            "patient_id": clinic.ids["patient"],
            "service_id": clinic.ids["service"],
            "location_id": clinic.ids["location"],
        },
    ).json()
    responses = _race(
        [lambda hour=hour: clinic.book(hour, waitlist_id=waiting["id"]) for hour in (8, 9, 10)]
    )
    assert sorted(item.status_code for item in responses) == [201, 409, 409]


def test_failure_after_the_reservation_leaves_nothing(
    busy_clinic: Clinic, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("falha depois da reserva")

    monkeypatch.setattr(ClinicService, "_event", broken)
    browser = TestClient(app, raise_server_exceptions=False)
    answer = browser.post(
        "/api/clinic/appointments",
        headers=busy_clinic.headers["reception"],
        json=busy_clinic.booking(9),
    )
    assert answer.status_code == 500
    assert db_session.scalar(select(func.count()).select_from(ClinicAppointmentModel)) == 0


@postgres_only
@pytest.mark.parametrize("column", ["practitioner_id", "patient_id", "resource_id"])
def test_database_refuses_overlap_even_if_the_service_is_bypassed(
    clinic: Clinic, db_session: Session, column: str
) -> None:
    record = clinic.book(9, resource_id=clinic.ids["room"]).json()
    shared = {
        "practitioner_id": clinic.ids["other_doctor"],
        "patient_id": clinic.ids["second_patient"],
        "resource_id": None,
    }
    original = db_session.get(ClinicAppointmentModel, record["id"])
    shared[column] = getattr(original, column)
    db_session.add(
        ClinicAppointmentModel(
            institution_id="demo",
            location_id=original.location_id,
            service_id=original.service_id,
            starts_at=original.starts_at + timedelta(minutes=5),
            ends_at=original.ends_at,
            occupied_until=original.ends_at,
            status="scheduled",
            **shared,
        )
    )
    with pytest.raises(IntegrityError, match=f"ex_clinic_appointments_{column}"):
        db_session.flush()
    db_session.rollback()
    assert db_session.scalar(text("SELECT count(*) FROM clinic_appointments")) == 1
