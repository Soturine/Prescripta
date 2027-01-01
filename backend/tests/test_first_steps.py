"""Os primeiros passos de uma clínica nova saem do que ela já fez, e não de uma lista marcada."""

# A fixture `clinic` vem de outro teste e reaparece como parâmetro.
# ruff: noqa: F811

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from test_clinic_operations import Clinic, clinic  # noqa: F401  (fixture)

from app.database.models import InstitutionModel, UserModel
from app.domain.user import UserRole
from app.services import first_steps

PATH = "/api/organization/first-steps"


@pytest.fixture
def owner(client, create_test_user, auth_headers, db_session):
    create_test_user(email="dona@nova.test", role=UserRole.ADMIN, institution_id="clinica-nova")
    headers = auth_headers("dona@nova.test", "Admin@12345")
    return lambda: {
        item["code"]: item["done"] for item in client.get(PATH, headers=headers).json()
    }


def test_a_new_clinic_starts_with_everything_to_do(owner) -> None:
    assert owner() == {
        "team": False, "location": False, "service": False, "hours": False,
        "portal_term": False, "second_factor": False,
    }  # fmt: skip


def test_each_step_closes_when_the_work_is_done(clinic: Clinic) -> None:
    headers = clinic.headers["admin"]
    steps = clinic.client.get(PATH, headers=headers).json()
    done = {item["code"] for item in steps if item["done"]}
    assert {"team", "location", "service", "hours"} <= done
    assert "second_factor" not in done


def test_a_module_that_is_off_asks_for_nothing(owner, db_session) -> None:
    institution = db_session.get(InstitutionModel, "clinica-nova")
    institution.module_overrides = {"scheduling": False, "portal": False}
    db_session.commit()
    assert set(owner()) == {"team", "second_factor"}


def test_only_who_runs_the_organization_sees_the_steps(clinic: Clinic) -> None:
    assert clinic.client.get(PATH, headers=clinic.headers["doctor"]).status_code == 403


@pytest.mark.parametrize("home", ["a-nova", "z-nova"])
def test_the_work_of_another_clinic_closes_nothing(
    clinic: Clinic, create_test_user, auth_headers, home: str
) -> None:
    create_test_user(email="dona@nova.test", role=UserRole.ADMIN, institution_id=home)
    headers = auth_headers("dona@nova.test", "Admin@12345")
    steps = clinic.client.get(PATH, headers=headers).json()
    assert [item["code"] for item in steps if item["done"]] == []


def test_the_team_step_counts_whoever_came_first_and_is_still_there(
    client, create_test_user, auth_headers, db_session
) -> None:
    for name in ("primeira", "segunda"):
        create_test_user(
            email=f"{name}@nova.test", role=UserRole.ADMIN, institution_id="clinica-nova"
        )
    headers = auth_headers("segunda@nova.test", "Admin@12345")

    def team() -> bool:
        return client.get(PATH, headers=headers).json()[0] == {"code": "team", "done": True}

    assert team()
    db_session.query(UserModel).filter_by(email="primeira@nova.test").one().is_active = False
    db_session.commit()
    assert not team()


def test_with_mail_the_own_address_has_to_be_confirmed(owner, db_session, monkeypatch) -> None:
    monkeypatch.setattr(first_steps, "mail_is_on", lambda: True)
    assert owner()["email"] is False
    person = db_session.query(UserModel).filter_by(email="dona@nova.test").one()
    person.identity.email_confirmed_at = datetime.now(UTC)
    db_session.commit()
    assert owner()["email"] is True
