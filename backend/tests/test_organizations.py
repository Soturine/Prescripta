"""Organizações: convite, troca, plano, estado, console da plataforma, exportação e exclusão."""

from __future__ import annotations

import base64
import csv
import io
import json
import zipfile
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select

from app.cli.organization import main as organization_cli
from app.core import security
from app.core.config import settings
from app.core.security import encrypt_mfa_secret
from app.database.models import (
    AIProviderSettingsModel,
    AuditEventModel,
    IdentityLoginModel,
    IdentityModel,
    IdentityTokenModel,
    InstitutionInvitationModel,
    InstitutionModel,
    MedicationModel,
    PatientModel,
    UserModel,
)
from app.database.seed import DEMO_USERS, SECOND_CLINIC_ADMIN, seed_demo_data
from app.database.tenancy import declare
from app.domain.organization import (
    PLANS,
)
from app.domain.user import UserRole
from app.main import app
from app.services.organization_archive import purge

PASSWORD = "Admin@12345"
RFC_SECRET = base64.b32encode(b"12345678901234567890").decode("ascii")


class Person:
    """Um navegador com a própria sessão."""

    def __init__(self, email: str | None = None, password: str = PASSWORD) -> None:
        self.http = TestClient(app)
        if email:
            answer = self.http.post(
                "/api/auth/login", json={"email": email, "password": password}
            )
            assert answer.status_code == 200, answer.text

    def __getattr__(self, name: str):
        return getattr(self.http, name)


@pytest.fixture
def operator(create_test_user) -> Person:
    create_test_user(email="operator@test.local")
    return Person("operator@test.local")


@pytest.fixture
def clinic_admin(create_test_user) -> Person:
    create_test_user(email="admin@b.local", institution_id="clinica-b")
    return Person("admin@b.local")


def _code(answer) -> str:
    return answer.json()["detail"]["code"]


def _invite(admin: Person, email: str, role: str = "psicologo", **extra) -> str:
    answer = admin.post(
        "/api/organization/invitations",
        json={"name": "Pessoa Convidada", "email": email, "role": role} | extra,
    )
    assert answer.status_code == 201, answer.text
    assert answer.headers["cache-control"] == "no-store"
    return answer.json()["token"]


def _accept(token: str, password: str = PASSWORD, **extra):
    browser = Person()
    return browser, browser.post(
        "/api/auth/invitations/accept", json={"token": token, "password": password} | extra
    )


def _plan(operator: Person, institution_id: str, **values):
    return operator.put(
        f"/api/platform/organizations/{institution_id}/plan", json={"plan": "complete"} | values
    )


def _status(operator: Person, institution_id: str, status: str):
    return operator.put(
        f"/api/platform/organizations/{institution_id}/status",
        json={"status": status, "reason": "Motivo de teste"},
    )


def _patient(person: Person, name: str = "Pessoa Fictícia"):
    return person.post("/api/patients", json={"name": name, "age": 40, "weight_kg": 70})


# Convite ---------------------------------------------------------------------------------------


def test_invited_person_creates_the_account_and_enters_the_right_organization(
    clinic_admin, db_session
) -> None:
    token = _invite(clinic_admin, "nova@test.local")
    preview = Person().post("/api/auth/invitations/preview", json={"token": token}).json()
    assert (preview["email"], preview["role"]) == ("nova@test.local", "psicologo")
    browser, answer = _accept(token)
    assert answer.status_code == 200, answer.text
    assert browser.get("/api/organization").json()["id"] == "clinica-b"
    member = db_session.scalar(select(UserModel).where(UserModel.email == "nova@test.local"))
    assert "user.manage" not in member.capabilities
    stored = db_session.scalar(select(InstitutionInvitationModel))
    assert token not in json.dumps(
        {column.name: str(getattr(stored, column.name)) for column in stored.__table__.columns}
    )
    listed = clinic_admin.get("/api/organization/invitations").json()
    assert "token" not in json.dumps(listed)


def test_an_invitation_works_once(clinic_admin) -> None:
    token = _invite(clinic_admin, "nova@test.local")
    assert _accept(token)[1].status_code == 200
    assert _accept(token)[1].status_code == 404
    preview = Person().post("/api/auth/invitations/preview", json={"token": token})
    assert _code(preview) == "invitation_invalid"


def test_expired_revoked_and_replaced_invitations_are_refused(clinic_admin, db_session) -> None:
    expired = _invite(clinic_admin, "a@test.local")
    row = db_session.scalar(select(InstitutionInvitationModel))
    row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()
    replaced = _invite(clinic_admin, "b@test.local")
    current = _invite(clinic_admin, "b@test.local")
    revoked = _invite(clinic_admin, "c@test.local")
    target = next(
        item
        for item in clinic_admin.get("/api/organization/invitations").json()
        if item["email"] == "c@test.local"
    )
    assert clinic_admin.delete(f"/api/organization/invitations/{target['id']}").status_code == 204
    for token in (expired, replaced, revoked, "x" * 43):
        assert _accept(token)[1].status_code == 404
    assert _accept(current)[1].status_code == 200


def test_an_invitation_never_takes_over_an_existing_account(
    clinic_admin, create_test_user, db_session
) -> None:
    create_test_user(email="pessoa@test.local", password="Original@123", role=UserRole.PSICOLOGO)
    token = _invite(clinic_admin, "pessoa@test.local")
    assert _code(_accept(token, "Outra@12345")[1]) == "wrong_password"
    # A senha continua a mesma e o convite não foi gasto pela tentativa errada.
    browser, answer = _accept(token, "Original@123")
    assert answer.status_code == 200
    assert db_session.scalar(
        select(func.count()).where(IdentityModel.email == "pessoa@test.local")
    ) == 1
    assert {item["institution_id"] for item in browser.get("/api/auth/memberships").json()} == {
        "demo",
        "clinica-b",
    }


def test_wrong_passwords_on_an_invitation_lock_the_account(clinic_admin, create_test_user) -> None:
    create_test_user(email="pessoa@test.local", password="Original@123")
    token = _invite(clinic_admin, "pessoa@test.local")
    statuses = [_accept(token, "Errada@1234")[1].status_code for _ in range(12)]
    assert statuses[0] == 403
    assert statuses[-1] == 429
    assert _accept(token, "Original@123")[1].status_code == 429


def test_an_account_with_second_factor_must_present_it(
    clinic_admin, create_test_user, db_session, monkeypatch
) -> None:
    user = create_test_user(email="mfa@test.local")
    user.identity.mfa_enabled = True
    user.identity.mfa_secret_encrypted = encrypt_mfa_secret(RFC_SECRET)
    db_session.commit()
    token = _invite(clinic_admin, "mfa@test.local")
    assert _code(_accept(token)[1]) == "mfa_required"
    assert _code(_accept(token, mfa_code="000000")[1]) == "mfa_invalid"
    monkeypatch.setattr(security.time, "time", lambda: 59)
    accepted = _accept(token, mfa_code="287082")[1]
    assert accepted.status_code == 200, accepted.text


def test_an_administrator_cannot_invite_with_more_than_the_role_allows(clinic_admin) -> None:
    answer = clinic_admin.post(
        "/api/organization/invitations",
        json={
            "name": "Recepção",
            "email": "r@test.local",
            "role": "recepcao",
            "capabilities": ["patient.read", "user.manage"],
        },
    )
    assert answer.status_code == 422
    assert _code(answer) == "invalid_profile"


def test_invitations_of_another_organization_are_invisible(clinic_admin, operator) -> None:
    _invite(clinic_admin, "nova@test.local")
    invitation = clinic_admin.get("/api/organization/invitations").json()[0]
    assert operator.get("/api/organization/invitations").json() == []
    answer = operator.delete(f"/api/organization/invitations/{invitation['id']}")
    assert answer.status_code == 404


# Pessoa com mais de um vínculo -----------------------------------------------------------------


@pytest.fixture
def shared_person(clinic_admin, create_test_user) -> Person:
    create_test_user(email="duas@test.local", role=UserRole.PSICOLOGO)
    browser, answer = _accept(_invite(clinic_admin, "duas@test.local", role="recepcao"))
    assert answer.status_code == 200
    return browser


def test_switching_changes_role_data_and_ends_the_previous_session(shared_person) -> None:
    before = shared_person.cookies["prescripta_session"]
    me = shared_person.get("/api/auth/me").json()
    assert (me["institution_id"], me["role"]) == ("clinica-b", "recepcao")
    answer = shared_person.post("/api/auth/switch", json={"institution_id": "demo"})
    assert answer.status_code == 200, answer.text
    me = shared_person.get("/api/auth/me").json()
    assert (me["institution_id"], me["role"]) == ("demo", "psicologo")
    old = TestClient(app, headers={"Authorization": f"Bearer {before}"})
    assert old.get("/api/auth/me").status_code == 401


def test_switching_to_an_organization_without_membership_is_refused(clinic_admin) -> None:
    before = clinic_admin.get("/api/auth/me").json()
    existing = clinic_admin.post("/api/auth/switch", json={"institution_id": "demo"})
    invented = clinic_admin.post("/api/auth/switch", json={"institution_id": "nao-existe"})
    # A resposta é a mesma: não revela quais organizações existem.
    assert existing.status_code == invented.status_code == 404
    assert existing.json() == invented.json()
    assert "set-cookie" not in existing.headers
    assert clinic_admin.get("/api/auth/me").json() == before
    assert before["institution_id"] == "clinica-b"


def test_one_organization_removes_the_person_without_affecting_the_other(
    shared_person, clinic_admin
) -> None:
    member = next(
        item for item in clinic_admin.get("/api/users").json() if item["email"] == "duas@test.local"
    )
    answer = clinic_admin.patch(f"/api/users/{member['id']}/status", json={"is_active": False})
    assert answer.status_code == 200
    assert shared_person.get("/api/auth/me").status_code == 401
    other = Person("duas@test.local")
    assert other.get("/api/auth/me").json()["institution_id"] == "demo"
    assert other.post("/api/auth/switch", json={"institution_id": "clinica-b"}).status_code == 404


def test_an_organization_cannot_reset_the_second_factor_of_a_shared_account(
    shared_person, clinic_admin, db_session
) -> None:
    identity = db_session.scalar(
        select(IdentityModel).where(IdentityModel.email == "duas@test.local")
    )
    identity.mfa_enabled = True
    db_session.commit()
    member = next(
        item for item in clinic_admin.get("/api/users").json() if item["email"] == "duas@test.local"
    )
    assert clinic_admin.post(f"/api/users/{member['id']}/mfa/reset").status_code == 409
    db_session.refresh(identity)
    assert identity.mfa_enabled


# Plano, módulos e limites ----------------------------------------------------------------------


def test_a_module_outside_the_plan_is_refused_by_the_api(operator, clinic_admin) -> None:
    assert clinic_admin.get("/api/medications").status_code == 200
    assert _plan(operator, "clinica-b", plan="practice").status_code == 200
    answer = clinic_admin.get("/api/medications")
    assert (answer.status_code, _code(answer)) == (403, "module_disabled")
    assert clinic_admin.get("/api/patients").status_code == 200
    assert clinic_admin.get("/api/organization").json()["modules"] == [
        "finance", "portal", "records", "scheduling"
    ]


def test_a_module_does_not_grant_the_capability(create_test_user) -> None:
    create_test_user(email="recepcao@test.local", role=UserRole.RECEPCAO)
    answer = Person("recepcao@test.local").get("/api/medications")
    assert answer.status_code == 403
    assert isinstance(answer.json()["detail"], str)


def test_module_dependencies_and_unknown_values_are_refused(operator, clinic_admin) -> None:
    for body, code in (
        ({"plan": "practice", "modules": {"pharmacy": True}}, "module_dependency"),
        ({"plan": "gold"}, "unknown_plan"),
        ({"modules": {"telepathy": True}}, "unknown_module"),
        ({"limits": {"rooms": 1}}, "unknown_limit"),
        ({"limits": {"users": -1}}, "invalid_limit"),
    ):
        answer = _plan(operator, "clinica-b", **body)
        assert (answer.status_code, _code(answer)) == (422, code)


def test_limits_stop_new_records_and_keep_what_exists(operator, clinic_admin) -> None:
    assert _patient(clinic_admin).status_code == 201
    assert _plan(operator, "clinica-b", limits={"patients": 1, "users": 1}).status_code == 200
    refused = _patient(clinic_admin, "Outra Pessoa")
    assert (refused.status_code, _code(refused)) == (409, "plan_limit_reached")
    accepted = _accept(_invite(clinic_admin, "nova@test.local"))[1]
    assert (accepted.status_code, _code(accepted)) == (409, "plan_limit_reached")
    assert len(clinic_admin.get("/api/patients").json()) == 1
    usage = clinic_admin.get("/api/organization/plan").json()
    assert usage["usage"] == {"users": 1, "patients": 1, "document_storage_mb": 0}
    assert _plan(operator, "clinica-b", limits={"patients": 2}).status_code == 200
    assert _patient(clinic_admin, "Outra Pessoa").status_code == 201


# Estado da organização -------------------------------------------------------------------------


def test_suspension_keeps_the_records_readable_and_blocks_changes(operator, clinic_admin) -> None:
    patient = _patient(clinic_admin).json()
    assert _status(operator, "clinica-b", "suspended").status_code == 200
    assert clinic_admin.get(f"/api/patients/{patient['id']}").status_code == 200
    assert _code(_patient(clinic_admin)) == "organization_read_only"
    exported = clinic_admin.post("/api/organization/export", json={"password": PASSWORD})
    assert exported.status_code == 200
    assert _status(operator, "clinica-b", "active").status_code == 200
    assert _patient(clinic_admin, "Outra Pessoa").status_code == 201


def test_archived_organization_does_not_open(operator, clinic_admin) -> None:
    assert _status(operator, "clinica-b", "archived").status_code == 200
    answer = clinic_admin.get("/api/auth/me")
    assert (answer.status_code, _code(answer)) == (403, "organization_closed")
    login = TestClient(app).post(
        "/api/auth/login", json={"email": "admin@b.local", "password": PASSWORD}
    )
    assert login.status_code == 403


def test_asking_and_undoing_deletion_does_not_lift_a_suspension(operator, clinic_admin) -> None:
    assert _status(operator, "clinica-b", "suspended").status_code == 200
    asked = clinic_admin.post(
        "/api/organization/deletion", json={"password": PASSWORD, "reason": "Encerramento"}
    )
    assert asked.json()["status"] == "deletion_requested"
    undone = clinic_admin.post("/api/organization/deletion/cancel")
    assert undone.json()["status"] == "suspended"


def test_the_operator_organization_cannot_lock_itself_out(operator) -> None:
    for status in ("suspended", "archived", "deletion_requested"):
        assert _code(_status(operator, "demo", status)) == "operator_organization"


# Console da plataforma -------------------------------------------------------------------------


def test_only_the_operator_organization_reaches_the_platform_console(clinic_admin) -> None:
    for answer in (
        clinic_admin.get("/api/platform/organizations"),
        clinic_admin.get("/api/platform/plans"),
        _plan(clinic_admin, "clinica-b", plan="complete"),
        _status(clinic_admin, "demo", "suspended"),
    ):
        assert (answer.status_code, _code(answer)) == (403, "operator_only")


def test_without_an_operator_nobody_reaches_the_console(operator, monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.organization_service.operates_platform", lambda _id: False
    )
    monkeypatch.setattr("app.core.auth.operates_platform", lambda _id: False)
    for path in ("organizations", "plans"):
        answer = operator.get(f"/api/platform/{path}")
        assert (answer.status_code, _code(answer)) == (403, "operator_only")


def test_the_console_shows_counts_and_no_patient_or_staff(operator, clinic_admin) -> None:
    _patient(clinic_admin, "Nome Muito Reservado")
    answer = operator.get("/api/platform/organizations", params={"search": "clinica"})
    body = answer.json()
    assert body["total"] == 1
    assert body["items"][0]["usage"] == {"users": 1, "patients": 1, "document_storage_mb": 0}
    assert "Reservado" not in answer.text
    assert "admin@b.local" not in answer.text
    assert "Nome Muito Reservado" not in operator.get("/api/patients").text


def test_operator_creates_an_organization_and_its_first_administrator(
    operator, db_session
) -> None:
    body = {
        "id": "nova-clinica",
        "name": "Nova Clínica",
        "kind": "physiotherapy",
        "plan": "clinic",
        "admin_name": "Primeira Pessoa",
        "admin_email": "primeira@test.local",
    }
    created = operator.post("/api/platform/organizations", json=body)
    assert created.status_code == 201, created.text
    token = created.json()["admin_invitation"]["token"]
    assert _code(operator.post("/api/platform/organizations", json=body)) == "organization_exists"
    # Quem opera não ganha vínculo com a organização que criou.
    assert operator.post(
        "/api/auth/switch", json={"institution_id": "nova-clinica"}
    ).status_code == 404
    first, answer = _accept(token)
    assert answer.status_code == 200
    assert first.get("/api/users").json()[0]["email"] == "primeira@test.local"
    invalid = operator.post(
        "/api/platform/organizations",
        json=body | {"id": "outra-clinica", "admin_email": "x@test.local", "plan": "gold"},
    )
    assert invalid.status_code == 422
    assert db_session.get(InstitutionModel, "outra-clinica") is None


def test_platform_changes_reach_both_trails(operator, clinic_admin) -> None:
    _status(operator, "clinica-b", "suspended")
    seen = {
        name: {item["action"] for item in person.get("/api/audit").json()["items"]}
        for name, person in (("operator", operator), ("clinic", clinic_admin))
    }
    assert "platform.organization.status_changed" in seen["operator"]
    assert "organization.status_changed" in seen["clinic"]
    assert "platform.organization.status_changed" not in seen["clinic"]


def test_a_clinic_cannot_change_the_catalog_that_everyone_uses(
    operator, clinic_admin, db_session
) -> None:
    body = {
        "brand_name": "Catálogo",
        "active_ingredient": "ficticio",
        "therapeutic_class": "teste",
        "max_daily_dose_mg": 100,
        "allowed_routes": ["oral"],
    }
    assert _code(clinic_admin.post("/api/medications", json=body)) == "operator_only"
    created = operator.post("/api/medications", json=body)
    assert created.status_code == 201, created.text
    path = f"/api/medications/{created.json()['id']}"
    change = {"max_daily_dose_mg": 9999}
    assert _code(clinic_admin.put(path, json=change)) == "operator_only"
    medication = db_session.scalar(select(MedicationModel))
    assert medication.max_daily_dose_mg == 100
    foreign = operator.post("/api/medications", json=body | {"institution_id": "clinica-b"})
    assert foreign.status_code == 422


# Exportação e exclusão -------------------------------------------------------------------------


@pytest.fixture
def two_clinics(db_session) -> None:
    seed_demo_data(db_session)


def _archive(person: Person, password: str) -> tuple[zipfile.ZipFile, dict]:
    answer = person.post("/api/organization/export", json={"password": password})
    assert answer.status_code == 200, answer.text
    assert answer.headers["cache-control"] == "no-store"
    archive = zipfile.ZipFile(io.BytesIO(answer.content))
    return archive, json.loads(archive.read("manifest.json"))


def test_export_has_only_the_organization_and_no_credentials(two_clinics, db_session) -> None:
    _name, email, password = SECOND_CLINIC_ADMIN
    second = Person(email, password)
    db_session.add(
        PatientModel(name="Pessoa do Espaço", weight_kg=70, institution_id="espaco-escuta")
    )
    db_session.commit()
    archive, manifest = _archive(second, password)
    content = b"".join(archive.read(item) for item in archive.namelist())
    assert "Pessoa do Espaço".encode() in content
    for forbidden in (b"$argon2", b"hashed_password", b"token_sha256", b"mfa_secret", b'"demo"'):
        assert forbidden not in content, forbidden
    rows = [json.loads(line) for line in archive.read("data/patients.jsonl").splitlines()]
    assert {row["institution_id"] for row in rows} == {"espaco-escuta"}
    demo_archive, demo = _archive(Person(*DEMO_USERS[0][1:3]), DEMO_USERS[0][2])
    records = {entry["file"]: entry["records"] for entry in demo["entries"]}
    assert records["data/patients.jsonl"] > 1
    assert records["data/audit_events.jsonl"] > 0
    assert b"espaco-escuta" not in b"".join(map(demo_archive.read, demo_archive.namelist()))
    assert manifest["organization"]["name"] == "Espaço Escuta (fictício)"


def test_export_needs_the_password_and_the_capability(create_test_user) -> None:
    create_test_user(email="a@test.local")
    create_test_user(email="m@test.local", role=UserRole.MEDICO)
    answer = Person("a@test.local").post("/api/organization/export", json={"password": "x"})
    assert (answer.status_code, _code(answer)) == (403, "reauthentication_failed")
    body = {"password": PASSWORD}
    assert Person("m@test.local").post("/api/organization/export", json=body).status_code == 403


def _remaining(db, institution_id: str) -> dict[str, int]:
    from app.database.tenant_tables import belongs_to, owned_tables

    return {
        table.name: count
        for table in owned_tables()
        if (
            count := db.scalar(
                select(func.count())
                .select_from(table)
                .where(belongs_to(table, institution_id))
            )
        )
    }


def test_purge_erases_one_clinic_and_leaves_the_other_untouched(
    two_clinics, db_session, monkeypatch
) -> None:
    from app.services.organization_archive import OrganizationError

    before = _remaining(db_session, "espaco-escuta")
    assert before["users"] == 2
    demo = db_session.get(InstitutionModel, "demo")
    with pytest.raises(OrganizationError, match="pedida"):
        purge(db_session, "demo")
    demo.status = "deletion_requested"
    demo.purge_after = datetime.now(UTC) + timedelta(days=1)
    db_session.flush()
    with pytest.raises(OrganizationError, match="prazo"):
        purge(db_session, "demo")
    # Pedir senha nova ou ligar uma conta externa não pode prender a pessoa aqui para sempre.
    for number, person in enumerate(db_session.scalars(select(IdentityModel)).all()):
        declare(db_session, identity_id=person.id)
        db_session.add_all([
            IdentityTokenModel(identity_id=person.id, purpose="password",
                               token_sha256=f"token-{number}", expires_at=datetime.now(UTC)),
            IdentityLoginModel(identity_id=person.id, issuer="https://conta.test",
                               login_sha256=f"login-{number}"),
        ])  # fmt: skip
        db_session.flush()
    declare(db_session, identity_id=None)
    removed = purge(db_session, "demo", now=datetime.now(UTC) + timedelta(days=2))
    db_session.commit()
    assert removed["patients"] > 1
    left = set(db_session.scalars(select(IdentityModel.id)))
    for model in (IdentityTokenModel, IdentityLoginModel):
        assert set(db_session.scalars(select(model.identity_id))) == left
    assert _remaining(db_session, "demo") == {}
    assert _remaining(db_session, "espaco-escuta") == before
    # A psicóloga também atende no outro lugar: a conta dela continua.
    emails = set(db_session.scalars(select(IdentityModel.email)))
    assert emails == {"psicologia@prescripta.local", SECOND_CLINIC_ADMIN[1]}
    assert db_session.get(InstitutionModel, "demo").status == "purged"
    assert db_session.scalar(select(func.count()).select_from(MedicationModel)) > 0


def test_command_line_creates_the_first_organization_of_an_empty_installation(
    db_session, capsys, tmp_path
) -> None:
    from app.cli.organization import main

    create = [
        "create", "central", "--name", "Clínica Central",
        "--admin-name", "Primeira Pessoa", "--admin-email", "primeira@test.local",
    ]  # fmt: skip
    assert main(create, db_session) == 0
    token = next(line for line in capsys.readouterr().out.splitlines() if len(line) == 43)
    browser, answer = _accept(token)
    assert answer.status_code == 200, answer.text
    assert browser.get("/api/organization").json()["name"] == "Clínica Central"
    assert main(create, db_session) == 1
    target = tmp_path / "central.zip"
    assert main(["export", "central", "--output", str(target)], db_session) == 0
    assert zipfile.is_zipfile(target)
    assert main(["export", "central", "--output", str(target)], db_session) == 1
    assert main(["purge", "central", "--confirm", "outra"], db_session) == 1
    assert main(["purge", "central", "--confirm", "central"], db_session) == 1
    assert db_session.scalar(select(func.count()).select_from(UserModel)) == 1


def test_audit_of_one_organization_does_not_show_in_the_other(operator, clinic_admin) -> None:
    _patient(clinic_admin)
    TestClient(app).post(
        "/api/auth/login", json={"email": "admin@b.local", "password": "errada-123"}
    )
    text = operator.get("/api/audit").text
    assert "patient.create" not in text
    actions = [item["action"] for item in clinic_admin.get("/api/audit").json()["items"]]
    assert "patient.create" in actions
    exported = clinic_admin.get("/api/exports/audit.csv")
    if exported.status_code == 200:
        assert list(csv.reader(io.StringIO(exported.text)))


def test_plans_have_no_price(operator) -> None:
    listed = operator.get("/api/platform/plans")
    assert {item["code"] for item in listed.json()} == set(PLANS)
    assert "price" not in listed.text
    assert settings.platform_institution_id == "demo"


def test_every_seeded_audit_event_has_an_owner(two_clinics, db_session) -> None:
    orphans = select(func.count()).where(
        AuditEventModel.institution_id.is_(None), AuditEventModel.user_id.is_not(None)
    )
    assert db_session.scalar(orphans) == 0
    assert db_session.scalar(select(func.count()).select_from(PatientModel)) > 1


def _member_id(admin: Person, email: str) -> int:
    return next(user["id"] for user in admin.get("/api/users").json() if user["email"] == email)


def test_the_organization_always_keeps_someone_to_manage_it(
    clinic_admin, create_test_user
) -> None:
    own = f"/api/users/{_member_id(clinic_admin, 'admin@b.local')}"
    changes = (
        (f"{own}/status", {"is_active": False}),
        (f"{own}/role", {"role": "psicologo"}),
        (f"{own}/clinical-profile", {"capabilities": ["audit.read"]}),
    )
    for path, change in changes:
        refused = clinic_admin.patch(path, json=change)
        assert refused.status_code == 409, path
        assert _code(refused) == "last_administrator"
    assert clinic_admin.get("/api/users").status_code == 200

    # Administração desativada não conta; de outra organização também não.
    create_test_user(email="parada@b.local", institution_id="clinica-b", is_active=False)
    create_test_user(email="operator@test.local")
    assert clinic_admin.patch(f"{own}/status", json={"is_active": False}).status_code == 409

    create_test_user(email="segunda@b.local", institution_id="clinica-b")
    assert clinic_admin.patch(f"{own}/role", json={"role": "psicologo"}).status_code == 200


def test_the_database_owner_resets_a_second_factor_shared_by_clinics(
    clinic_admin, create_test_user, db_session, capsys
) -> None:
    user = create_test_user(email="pessoa@test.local")
    user.identity.mfa_secret_encrypted = encrypt_mfa_secret(RFC_SECRET)
    db_session.commit()
    _browser, answer = _accept(_invite(clinic_admin, "pessoa@test.local"))
    assert answer.status_code == 200, answer.text
    signed_in = Person("pessoa@test.local")
    user.identity.mfa_enabled = True
    db_session.commit()

    command = ["reset-mfa", "pessoa@test.local", "--confirm"]
    assert organization_cli([*command, "outra@test.local"], db_session) == 1
    db_session.refresh(user.identity)
    assert user.identity.mfa_enabled
    assert organization_cli([*command, "pessoa@test.local"], db_session) == 0
    assert "pessoa@test.local" not in capsys.readouterr().out

    db_session.refresh(user.identity)
    assert not user.identity.mfa_enabled
    assert user.identity.mfa_secret_encrypted is None
    assert signed_in.get("/api/auth/me").status_code == 401
    # Cada organização da pessoa fica sabendo.
    recorded = db_session.scalars(
        select(AuditEventModel.institution_id).where(AuditEventModel.action == "user.mfa_reset")
    ).all()
    assert sorted(recorded) == ["clinica-b", "demo"]
    missing = ["reset-mfa", "x@test.local", "--confirm", "x@test.local"]
    assert organization_cli(missing, db_session) == 1


def test_a_new_unit_starts_with_the_time_zone_of_its_organization(clinic_admin) -> None:
    changed = clinic_admin.patch("/api/organization", json={"timezone": "America/Manaus"})
    assert changed.status_code == 200
    inherited = clinic_admin.post("/api/clinic/locations", json={"name": "Unidade Norte"})
    chosen = clinic_admin.post(
        "/api/clinic/locations", json={"name": "Unidade Acre", "timezone": "America/Rio_Branco"}
    )
    assert inherited.json()["timezone"] == "America/Manaus"
    assert chosen.json()["timezone"] == "America/Rio_Branco"


# Achados da revisão independente -------------------------------------------------------------


def test_the_operator_cannot_invite_someone_into_an_organization_in_use(
    operator, clinic_admin
) -> None:
    path = "/api/platform/organizations/clinica-b/admin-invitation"
    who = {"name": "Quem Opera", "email": "operator@test.local"}
    refused = operator.post(path, json=who)
    assert (refused.status_code, _code(refused)) == (409, "organization_in_use")
    assert clinic_admin.get("/api/organization/invitations").json() == []
    # A trilha da clínica não registra convite que não aconteceu.
    actions = [item["action"] for item in clinic_admin.get("/api/audit").json()["items"]]
    assert "organization.invitation.created" not in actions


def test_the_server_owner_can_invite_an_administrator_when_nobody_can_enter(
    clinic_admin, db_session, capsys
) -> None:
    arguments = ["invite-admin", "clinica-b", "--name", "Pessoa Nova", "--email", "nova@test.local"]
    assert organization_cli([*arguments, "--confirm", "outra"], db_session) == 1
    assert organization_cli([*arguments, "--confirm", "clinica-b"], db_session) == 0
    token = next(line for line in capsys.readouterr().out.splitlines() if len(line) == 43)
    browser, answer = _accept(token)
    assert answer.status_code == 200
    assert "user.manage" in browser.get("/api/auth/me").json()["capabilities"]


GIVEN, OWN = "Senha-dada-1", "Senha-propria-1"


@pytest.fixture
def given_account(operator) -> Person:
    """Conta cuja senha foi escolhida por quem administra outra organização."""

    created = operator.post(
        "/api/users",
        json={
            "name": "Pessoa",
            "email": "p@test.local",
            "password": GIVEN,
            "role": "psicologo",
            "capabilities": [],
        },
    )
    assert created.status_code == 201, created.text
    return Person("p@test.local", GIVEN)


def test_a_password_chosen_by_someone_else_does_not_reach_another_organization(
    given_account, clinic_admin
) -> None:
    token = _invite(clinic_admin, "p@test.local", role="admin")
    assert _code(_accept(token, GIVEN)[1]) == "new_password_required"
    assert _code(_accept(token, OWN, new_password=OWN)[1]) == "wrong_password"
    assert _code(_accept(token, GIVEN, new_password=GIVEN)[1]) == "same_password"
    joined, answer = _accept(token, GIVEN, new_password=OWN)
    assert answer.status_code == 200, answer.text
    assert joined.get("/api/organization").json()["id"] == "clinica-b"
    # Quem escolheu a senha antiga não entra mais, nem pela sessão que já estava aberta.
    assert given_account.get("/api/auth/me").status_code == 401
    login = Person().post("/api/auth/login", json={"email": "p@test.local", "password": GIVEN})
    assert login.status_code == 401
    assert Person("p@test.local", OWN).get("/api/auth/me").status_code == 200


def test_a_person_changes_the_password_and_other_sessions_end(given_account, clinic_admin) -> None:
    other = Person("p@test.local", GIVEN)
    wrong = given_account.post(
        "/api/auth/password", json={"password": "errada-123", "new_password": OWN}
    )
    assert (wrong.status_code, _code(wrong)) == (403, "reauthentication_failed")
    same = given_account.post(
        "/api/auth/password", json={"password": GIVEN, "new_password": GIVEN}
    )
    assert (same.status_code, _code(same)) == (422, "same_password")
    changed = given_account.post(
        "/api/auth/password", json={"password": GIVEN, "new_password": OWN}
    )
    assert changed.status_code == 204, changed.text
    assert given_account.get("/api/auth/me").status_code == 200
    assert other.get("/api/auth/me").status_code == 401
    # A senha agora é da pessoa: o convite não pede outra.
    token = _invite(clinic_admin, "p@test.local")
    assert _accept(token, OWN)[1].status_code == 200


def test_changing_the_password_needs_the_second_factor_when_there_is_one(
    create_test_user, db_session, monkeypatch
) -> None:
    user = create_test_user(email="mfa@test.local")
    person = Person("mfa@test.local")
    user.identity.mfa_enabled = True
    user.identity.mfa_secret_encrypted = encrypt_mfa_secret(RFC_SECRET)
    db_session.commit()
    body = {"password": PASSWORD, "new_password": OWN}
    assert _code(person.post("/api/auth/password", json=body)) == "reauthentication_failed"
    counters = {"287082": 1}
    monkeypatch.setattr(
        "app.services.account_security.matching_totp_counter",
        lambda code, _secret: counters.get(code),
    )
    assert person.post("/api/auth/password", json=body | {"code": "287082"}).status_code == 204


def _meanwhile(db, statement: str) -> None:
    """O que outra transação já gravou, sem o ORM desta sessão saber."""

    db.connection().exec_driver_sql(statement)


def test_a_suspension_during_the_deletion_request_is_not_undone(
    operator, clinic_admin, monkeypatch
) -> None:
    import app.api.routes.organization as routes

    real = routes.confirm_identity

    def slow(db, *args, **kwargs) -> None:
        real(db, *args, **kwargs)
        _meanwhile(db, "UPDATE institutions SET status = 'suspended' WHERE id = 'clinica-b'")

    monkeypatch.setattr(routes, "confirm_identity", slow)
    body = {"password": PASSWORD, "reason": "Encerramento"}
    assert clinic_admin.post("/api/organization/deletion", json=body).status_code == 200
    assert clinic_admin.post("/api/organization/deletion/cancel").json()["status"] == "suspended"


def test_an_invitation_revoked_while_being_accepted_is_refused(clinic_admin, monkeypatch) -> None:
    import app.api.routes.auth as routes

    token, real = _invite(clinic_admin, "r@test.local"), routes._reject_if_locked

    def slow(throttle, email) -> None:
        real(throttle, email)
        _meanwhile(throttle.db, "UPDATE institution_invitations SET revoked_at = expires_at")

    monkeypatch.setattr(routes, "_reject_if_locked", slow)
    assert _code(_accept(token)[1]) == "invitation_invalid"


def test_no_content_reaches_the_ai_when_the_module_is_off(
    operator, clinic_admin, db_session, monkeypatch
) -> None:
    from app.services.ai_settings import AISettingsService

    db_session.add(
        AIProviderSettingsModel(
            provider="ollama", selected_model="modelo-local", enable_external_calls=True
        )
    )
    db_session.commit()
    sent = []
    monkeypatch.setattr(
        AISettingsService,
        "_external_completion_with_retry",
        lambda _self, _config, _system, payload, purpose: sent.append(purpose) or "{}",
    )
    listed = clinic_admin.get("/api/protocols").json()
    protocol = (listed if isinstance(listed, list) else listed["items"])[0]["id"]

    def explain() -> int:
        body = {"context": {}, "question": "texto livre"}
        return clinic_admin.post(f"/api/protocols/{protocol}/explain", json=body).status_code

    assert _plan(operator, "clinica-b", plan="clinic").status_code == 200
    assert explain() == 200
    assert sent == []
    assert _plan(operator, "clinica-b", plan="complete").status_code == 200
    assert explain() == 200
    assert len(sent) == 1


def test_a_long_history_can_be_erased(clinic_admin, db_session, monkeypatch) -> None:
    import app.services.organization_archive as archive

    monkeypatch.setattr(archive, "BATCH", 7)
    db_session.add_all(
        AuditEventModel(
            action="patient.update", resource_type="patient", institution_id="clinica-b", details={}
        )
        for _ in range(40)
    )
    clinic = db_session.get(InstitutionModel, "clinica-b")
    clinic.status, clinic.purge_after = "deletion_requested", datetime.now(UTC)
    db_session.commit()
    largest = 0

    def measure(_connection, _cursor, _statement, parameters, *_rest) -> None:
        nonlocal largest
        largest = max(largest, len(parameters))

    event.listen(db_session.get_bind(), "before_cursor_execute", measure)
    try:
        removed = purge(db_session, "clinica-b", now=datetime.now(UTC) + timedelta(days=1))
    finally:
        event.remove(db_session.get_bind(), "before_cursor_execute", measure)
    assert removed["audit_events"] > 40
    assert _remaining(db_session, "clinica-b") == {}
    assert largest <= 14
