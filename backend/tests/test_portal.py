"""Portal do paciente: quem entra, o que alcança e até quando."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_clinic_operations import SP, Clinic, _start_a_visit, clinic  # noqa: F401  (fixture)

from app.database.clinic_models import ClinicAppointmentModel
from app.database.models import AuditEventModel, InstitutionModel, PatientModel
from app.database.portal_models import PortalLinkModel, PortalSessionModel
from app.main import app

BIRTH = date(1990, 5, 20)
PASSWORD = "senha-de-paciente"


@dataclass
class Portal:
    clinic: Clinic
    db: Session
    ids: dict[str, int] = field(default_factory=dict)

    def invite(self, patient: str = "patient", who: str = "reception", **extra: Any):
        payload = {
            "patient_id": self.clinic.ids[patient],
            "name": "Ana Fictícia",
            "email": "ana@portal.test",
            "relation": "self",
        }
        return self.clinic.client.post(
            "/api/portal-admin/invitations",
            headers=self.clinic.headers[who],
            json=payload | extra,
        )

    def accept(self, invitation: Any, *, birth: date = BIRTH, password: str = PASSWORD):
        """Cada pessoa usa o próprio aparelho: um cliente, um pote de cookies."""

        person = TestClient(app, headers={"user-agent": "Mozilla/5.0 (iPhone) Safari/605"})
        answer = person.post(
            "/api/portal/invitations/accept",
            json={
                "token": invitation.json()["token"],
                "birth_date": str(birth),
                "password": password,
            },
        )
        return person, answer

    def enter(self, patient: str = "patient", **extra: Any) -> TestClient:
        invitation = self.invite(patient, **extra)
        assert invitation.status_code == 201, invitation.text
        person, answer = self.accept(invitation)
        assert answer.status_code == 204, answer.text
        return person

    def for_another(self, **extra: Any) -> dict[str, Any]:
        return {
            "name": "Rui Fictício",
            "email": "rui@portal.test",
            "relation": "legal_representative",
            "basis": "Termo de guarda conferido na recepção",
            "valid_until": str(datetime.now(SP).date() + timedelta(days=30)),
        } | extra

    def appointments(self, person: TestClient, patient: str = "patient"):
        return person.get(f"/api/portal/patients/{self.clinic.ids[patient]}/appointments")

    def offer(self) -> None:
        answer = self.clinic.client.patch(
            f"/api/clinic/services/{self.clinic.ids['service']}",
            headers=self.clinic.headers["admin"],
            json={"portal_bookable": True},
        )
        assert answer.json()["portal_bookable"] is True

    def ask(self, person: TestClient, hour: int, patient: str = "patient", **extra: Any):
        ids = self.clinic.ids
        return person.post(
            f"/api/portal/patients/{ids[patient]}/appointments",
            json={
                "service_id": ids["service"],
                "location_id": ids["location"],
                "practitioner_id": ids["doctor"],
                "starts_at": self.clinic.at(hour),
            }
            | extra,
        )


@pytest.fixture
def portal(clinic: Clinic, db_session: Session) -> Portal:  # noqa: F811
    for patient in db_session.scalars(select(PatientModel)):
        patient.birth_date = BIRTH
    db_session.commit()
    return Portal(clinic, db_session)


# Entrada -----------------------------------------------------------------------------------------


def test_a_person_enters_by_invitation_and_sees_only_the_own_schedule(portal: Portal) -> None:
    portal.clinic.book(9)
    portal.clinic.book(10, patient_id=portal.clinic.ids["second_patient"])
    person = portal.enter()

    me = person.get("/api/portal/me").json()
    assert me["name"] == "Ana Fictícia"
    assert [item["patient_id"] for item in me["people"]] == [portal.clinic.ids["patient"]]
    mine = portal.appointments(person)
    assert mine.status_code == 200, mine.text
    assert [item["status"] for item in mine.json()] == ["scheduled"]
    assert set(mine.json()[0]) == {
        "id", "status", "version", "starts_at", "ends_at", "timezone", "location_name",
        "service_name", "practitioner_name", "can_confirm", "can_cancel", "return_suggested_on",
    }  # fmt: skip
    for other in ("second_patient", "foreign_patient"):
        assert portal.appointments(person, other).status_code == 404


def test_the_two_kinds_of_session_never_open_each_other(portal: Portal) -> None:
    person = portal.enter()
    code = person.cookies["prescripta_portal"]
    for path in ("/api/auth/me", "/api/patients", "/api/clinic/setup"):
        assert person.get(path).status_code == 401
        assert (
            person.get(path, headers={"Authorization": f"Bearer {code}"}).status_code == 401
        )
    staff = portal.clinic.headers["doctor"]["Authorization"].removeprefix("Bearer ")
    stranger = TestClient(app, cookies={"prescripta_portal": staff})
    assert stranger.get("/api/portal/me").status_code == 401
    assert (
        TestClient(app)
        .get("/api/portal/me", headers=portal.clinic.headers["doctor"])
        .status_code
        == 401
    )


def test_the_session_cookie_is_out_of_reach_of_scripts_and_other_sites(portal: Portal) -> None:
    _person, answer = portal.accept(portal.invite())
    cookie = answer.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api/portal" in cookie


def test_an_invitation_works_once_and_a_new_one_replaces_it(portal: Portal) -> None:
    first, second = portal.invite(), portal.invite()
    assert portal.accept(first)[1].status_code == 404
    assert portal.accept(second)[1].status_code == 204
    assert portal.accept(second)[1].status_code == 404


def test_the_invitation_alone_is_not_enough(portal: Portal) -> None:
    """Link vazado: sem a data de nascimento ele não abre, e tentar demais o encerra."""

    invitation = portal.invite()
    preview = portal.clinic.client.post(
        "/api/portal/invitations/preview", json={"token": invitation.json()["token"]}
    )
    assert preview.status_code == 200
    # Quem tem só o link não descobre de quem é o prontuário.
    assert "Ana Ficticia" not in preview.text and "birth" not in preview.text
    answers = [portal.accept(invitation, birth=date(1980, 1, 1))[1] for _ in range(5)]
    assert {answer.json()["detail"]["code"] for answer in answers} == {"birth_date_mismatch"}
    assert portal.accept(invitation)[1].status_code == 404


def test_an_existing_account_needs_its_password_to_gain_another_patient(portal: Portal) -> None:
    person = portal.enter()
    invitation = portal.invite("second_patient", **portal.for_another(email="ana@portal.test"))
    assert portal.accept(invitation, password="outra-senha-qualquer")[1].status_code == 403
    assert len(person.get("/api/portal/me").json()["people"]) == 1
    assert portal.accept(invitation)[1].status_code == 204
    assert len(person.get("/api/portal/me").json()["people"]) == 2


def test_wrong_password_and_unknown_person_get_the_same_answer_and_are_limited(
    portal: Portal,
) -> None:
    portal.enter()
    door = TestClient(app)

    def attempt(email: str, password: str, institution: str = "demo"):
        return door.post(
            "/api/portal/login",
            json={"institution_id": institution, "email": email, "password": password},
        )

    wrong = attempt("ana@portal.test", "errada-errada")
    unknown = attempt("ninguem@portal.test", "errada-errada")
    elsewhere = attempt("ana@portal.test", PASSWORD, "outra")
    assert wrong.status_code == unknown.status_code == elsewhere.status_code == 401
    assert wrong.json() == unknown.json() == elsewhere.json()
    assert attempt("ANA@portal.test", PASSWORD).status_code == 204
    for _ in range(5):
        attempt("ana@portal.test", "errada-errada")
    assert attempt("ana@portal.test", PASSWORD).status_code == 429


# Vínculo -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"basis": " "}, "basis_required"),
        ({"valid_until": None}, "end_required"),
        ({"valid_until": "2099-01-01"}, "end_required"),
        ({"valid_until": "2020-01-01"}, "end_required"),
        ({"scopes": []}, "scope_required"),
        ({"relation": "self"}, "self_has_no_limits"),
    ],
)
def test_being_family_does_not_open_a_chart(portal: Portal, change: dict, code: str) -> None:
    refused = portal.invite(**portal.for_another(**change))
    assert refused.status_code == 422, refused.text
    assert refused.json()["detail"]["code"] == code


def test_access_of_another_person_has_a_scope_and_an_end(portal: Portal) -> None:
    portal.clinic.book(9)
    helper = portal.enter(**portal.for_another(scopes=["requests"]))
    assert portal.appointments(helper).status_code == 404

    link = portal.db.scalars(select(PortalLinkModel)).one()
    link.scopes = ["appointments"]
    portal.db.commit()
    assert portal.appointments(helper).status_code == 200
    link.valid_until = datetime.now(UTC) - timedelta(minutes=1)
    portal.db.commit()
    assert portal.appointments(helper).status_code == 404
    assert helper.get("/api/portal/me").json()["people"] == []
    # O vínculo vencido não impede um acordo novo.
    portal.enter(**portal.for_another())


def test_ending_the_access_takes_effect_at_once(portal: Portal) -> None:
    person = portal.enter()
    headers = portal.clinic.headers["reception"]
    path = f"/api/portal-admin/patients/{portal.clinic.ids['patient']}/access"
    [access] = portal.clinic.client.get(path, headers=headers).json()
    assert (access["kind"], access["relation"]) == ("link", "self")
    assert portal.appointments(person).status_code == 200
    ended = portal.clinic.client.delete(
        f"/api/portal-admin/links/{access['id']}", headers=headers
    )
    assert ended.status_code == 204
    assert portal.appointments(person).status_code == 404
    assert portal.clinic.client.get(path, headers=headers).json() == []


def test_a_patient_has_a_single_own_account(portal: Portal) -> None:
    waiting = portal.invite(email="irma@portal.test")
    portal.enter()
    refused = portal.invite(email="outra@portal.test")
    assert refused.json()["detail"]["code"] == "self_already_linked"
    # O convite que já estava na rua também não vira uma segunda "própria pessoa".
    assert portal.accept(waiting)[1].status_code == 409


def test_only_who_may_invite_invites_and_only_inside_the_clinic(portal: Portal) -> None:
    assert portal.invite(who="doctor").status_code == 403
    assert portal.invite("foreign_patient").status_code == 404
    assert portal.invite(who="outsider").status_code == 404
    link = portal.enter() and portal.db.scalars(select(PortalLinkModel)).one()
    other = portal.clinic.headers["outsider"]
    assert (
        portal.clinic.client.delete(f"/api/portal-admin/links/{link.id}", headers=other).status_code
        == 404
    )


def test_a_patient_without_birth_date_cannot_be_invited(portal: Portal) -> None:
    patient = portal.db.get_one(PatientModel, portal.clinic.ids["patient"])
    patient.birth_date = None
    portal.db.commit()
    assert portal.invite().json()["detail"]["code"] == "birth_date_required"


# Conta e organização -----------------------------------------------------------------------------


def test_changing_the_password_ends_the_other_devices(portal: Portal) -> None:
    first = portal.enter()
    second = TestClient(app)
    login = {"institution_id": "demo", "email": "ana@portal.test", "password": PASSWORD}
    assert second.post("/api/portal/login", json=login).status_code == 204
    devices = second.get("/api/portal/account/sessions").json()
    assert {item["device"] for item in devices} == {"Safari, iPhone", ""}
    assert [item["current"] for item in devices] == [True, False]

    change = {"password": "errada-errada", "new_password": "outra-senha-boa"}
    assert second.post("/api/portal/account/password", json=change).status_code == 403
    change["password"] = PASSWORD
    assert second.post("/api/portal/account/password", json=change).status_code == 204
    assert first.get("/api/portal/me").status_code == 401
    assert second.get("/api/portal/me").status_code == 200


def test_leaving_ends_the_session_on_the_server(portal: Portal) -> None:
    person = portal.enter()
    copied = TestClient(app, cookies={"prescripta_portal": person.cookies["prescripta_portal"]})
    assert copied.get("/api/portal/me").status_code == 200
    assert person.post("/api/portal/account/logout").status_code == 204
    assert copied.get("/api/portal/me").status_code == 401


def test_nobody_ends_the_session_of_someone_else(portal: Portal) -> None:
    portal.enter()
    helper = portal.enter("second_patient", **portal.for_another())
    theirs = portal.db.scalars(select(PortalSessionModel).order_by(PortalSessionModel.id)).first()
    assert helper.delete(f"/api/portal/account/sessions/{theirs.id}").status_code == 404


def test_the_clinic_decides_if_the_portal_is_open(portal: Portal) -> None:
    portal.offer()
    person = portal.enter()
    clinic_row = portal.db.get_one(InstitutionModel, "demo")
    clinic_row.status = "suspended"
    portal.db.commit()
    # Suspensa, a clínica não recebe pedido, mas a pessoa continua vendo o que é dela.
    assert portal.appointments(person).status_code == 200
    assert person.get("/api/portal/me").json()["read_only"] is True
    refused = portal.ask(person, 9)
    assert refused.json()["detail"]["code"] == "organization_read_only"
    clinic_row.status, clinic_row.module_overrides = "active", {"portal": False}
    portal.db.commit()
    assert person.get("/api/portal/me").status_code == 401
    assert portal.invite("second_patient").json()["detail"]["code"] == "module_disabled"


# Agenda ------------------------------------------------------------------------------------------


def test_a_request_waits_for_the_clinic_and_the_person_confirms(portal: Portal) -> None:
    person = portal.enter()
    options = f"/api/portal/patients/{portal.clinic.ids['patient']}/booking-options"
    assert person.get(options).json()["services"] == []
    assert portal.ask(person, 9).status_code == 404

    portal.offer()
    assert [item["name"] for item in person.get(options).json()["services"]] == ["Consulta"]
    slots = person.get(
        f"/api/portal/patients/{portal.clinic.ids['patient']}/slots",
        params={
            "service_id": portal.clinic.ids["service"],
            "location_id": portal.clinic.ids["location"],
            "date_from": str(portal.clinic.day),
        },
    ).json()["slots"]
    # O mesmo horário existe com os dois profissionais e com nenhum outro dado deles.
    assert set(slots[0]) == {"starts_at", "practitioner_id", "practitioner_name"}

    asked = portal.ask(person, 9)
    assert asked.status_code == 201, asked.text
    assert asked.json()["status"] == "requested"
    assert portal.ask(person, 9).status_code == 409

    [record] = [
        item
        for item in portal.clinic.client.get(
            "/api/clinic/appointments",
            headers=portal.clinic.headers["reception"],
            params={
                "starts_from": f"{portal.clinic.day}T00:00:00Z",
                "starts_until": f"{portal.clinic.day + timedelta(days=1)}T00:00:00Z",
            },
        ).json()
        if item["id"] == asked.json()["id"]
    ]
    approved = portal.clinic.act(record, "approve").json()
    path = f"/api/portal/appointments/{approved['id']}"
    stale = person.post(f"{path}/confirm", json={"expected_version": 1})
    assert stale.json()["detail"]["code"] == "stale_version"
    confirmed = person.post(
        f"{path}/confirm", json={"expected_version": approved["version"]}
    ).json()
    assert (confirmed["status"], confirmed["can_confirm"]) == ("confirmed", False)
    actions = set(
        portal.db.scalars(
            select(AuditEventModel.action).where(AuditEventModel.action.like("portal.app%"))
        )
    )
    assert actions == {"portal.appointment.requested", "portal.appointment.confirm"}


def test_every_time_offered_can_really_be_requested(portal: Portal) -> None:
    """O compromisso da própria pessoa ocupa a hora dela com qualquer profissional."""

    person = portal.enter()
    portal.offer()
    base = f"/api/portal/patients/{portal.clinic.ids['patient']}"
    place = {
        "service_id": portal.clinic.ids["service"],
        "location_id": portal.clinic.ids["location"],
    }

    def offered() -> list[dict]:
        params = place | {"date_from": str(portal.clinic.day)}
        return person.get(f"{base}/slots", params=params).json()["slots"]

    before = offered()
    taken = portal.ask(person, 9).json()["starts_at"]
    assert {item["starts_at"] for item in before} >= {taken}
    assert taken not in {item["starts_at"] for item in offered()}
    # O vizinho mais próximo oferecido tem que caber, com o intervalo que o serviço pede.
    for _ in range(2):
        near = offered()[0]
        chosen = {key: near[key] for key in ("starts_at", "practitioner_id")}
        answer = person.post(f"{base}/appointments", json=place | chosen)
        assert answer.status_code == 201, (near, answer.text)


def test_nobody_changes_an_appointment_of_someone_else(portal: Portal) -> None:
    other = portal.clinic.book(9, patient_id=portal.clinic.ids["second_patient"]).json()
    person = portal.enter()
    for action in ("confirm", "cancel"):
        answer = person.post(
            f"/api/portal/appointments/{other['id']}/{action}",
            json={"expected_version": other["version"]},
        )
        assert answer.status_code == 404
    assert (
        person.post(
            f"/api/portal/appointments/{other['id']}/approve", json={"expected_version": 1}
        ).status_code
        == 422
    )


def test_cancelling_respects_the_notice_the_clinic_asks_for(portal: Portal) -> None:
    near = portal.clinic.book(9).json()
    far = portal.clinic.book(11).json()
    record = portal.db.get_one(ClinicAppointmentModel, near["id"])
    record.starts_at = datetime.now(UTC) + timedelta(hours=3)
    record.ends_at = record.starts_at + timedelta(minutes=30)
    record.occupied_until = record.ends_at
    portal.db.commit()
    person = portal.enter()

    def cancel(appointment: dict):
        return person.post(
            f"/api/portal/appointments/{appointment['id']}/cancel",
            json={"expected_version": appointment["version"]},
        )

    assert cancel(near).json()["detail"]["code"] == "too_late"
    assert cancel(far).json()["status"] == "cancelled"
    changed = portal.clinic.client.put(
        "/api/portal-admin/settings",
        headers=portal.clinic.headers["admin"],
        json={"cancel_notice_hours": 2, "contact": "Balcão da unidade"},
    )
    assert changed.status_code == 200, changed.text
    assert cancel(near).json()["status"] == "cancelled"
    assert person.get("/api/portal/me").json()["contact"] == "Balcão da unidade"


def test_requests_have_a_ceiling(concurrent_database, portal: Portal) -> None:
    portal.offer()
    person = portal.enter()
    assert [portal.ask(person, 8 + number).status_code for number in range(3)] == [201] * 3
    refused = portal.ask(person, 11)
    assert refused.json()["detail"]["code"] == "too_many_requests"
    # A recusa não deixa o horário preso.
    assert portal.clinic.book(11).status_code == 201


def test_a_suggested_return_shows_as_a_date_and_books_nothing(
    portal: Portal, db_session: Session
) -> None:
    encounter = _start_a_visit(portal.clinic, db_session, 9)
    portal.clinic.client.post(
        f"/api/clinic/encounters/{encounter}/finish",
        headers=portal.clinic.headers["doctor"],
        json={"follow_up_days": 30},
    )
    [visit] = portal.appointments(portal.enter()).json()
    today = datetime.now(SP).date()
    assert visit["return_suggested_on"] == str(today + timedelta(days=30))
    assert (visit["can_cancel"], visit["can_confirm"]) == (False, False)


