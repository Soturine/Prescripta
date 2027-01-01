import base64
import hashlib
import subprocess
import sys
import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

import app.main as main_module
from app.api.routes import auth as auth_routes
from app.core import security
from app.core.config import settings
from app.database.models import (
    AuditEventModel,
    InstitutionModel,
    LoginThrottleModel,
    MfaRecoveryCodeModel,
    UserModel,
)
from app.database.session import expected_revision
from app.domain.user import UserRole
from app.main import app
from app.services.account_security import AccountSecurityService

EMAIL, PASSWORD = "conta@example.test", "Senha@12345"


@pytest.fixture
def clock(monkeypatch):
    now = {"value": 1_800_000_000.0}
    monkeypatch.setattr(security.time, "time", lambda: now["value"])
    return now


@pytest.fixture
def user(create_test_user):
    return create_test_user(email=EMAIL, password=PASSWORD, role=UserRole.MEDICO)


def totp(secret: str, at: float) -> str:
    key = base64.b32decode(secret)
    counter = int(at) // 30
    digest = security.hmac.new(key, counter.to_bytes(8, "big"), security.hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def sign_in(code: str | None = None, *, email: str = EMAIL, password: str = PASSWORD):
    """Cada chamada é um navegador novo: só o cookie identifica a sessão."""

    browser = TestClient(app)
    body = {"email": email, "password": password, "mfa_code": code}
    return browser, browser.post("/api/auth/login", json=body)


def enroll(browser: TestClient, clock) -> tuple[str, list[str]]:
    started = browser.post("/api/auth/mfa/enrollment", json={"password": PASSWORD})
    assert started.status_code == 200, started.text
    assert started.headers["cache-control"] == "no-store"
    secret = started.json()["secret"]
    confirmed = browser.post(
        "/api/auth/mfa/enrollment/confirm", json={"code": totp(secret, clock["value"])}
    )
    assert confirmed.status_code == 200, confirmed.text
    return secret, confirmed.json()["recovery_codes"]


def test_enrollment_needs_password_and_a_correct_code(user, clock) -> None:
    browser, _ = sign_in()
    wrong = browser.post("/api/auth/mfa/enrollment", json={"password": "errada"})
    assert wrong.status_code == 403
    started = browser.post("/api/auth/mfa/enrollment", json={"password": PASSWORD}).json()
    query = parse_qs(urlparse(started["otpauth_uri"]).query)
    assert query["secret"] == [started["secret"]]

    # Segredo gerado e ainda não confirmado: o login segue sem segundo fator.
    assert sign_in()[1].status_code == 200
    bad = browser.post("/api/auth/mfa/enrollment/confirm", json={"code": "000000"})
    assert bad.status_code == 422
    assert browser.get("/api/auth/mfa").json() == {"enabled": False, "recovery_codes_remaining": 0}


def test_enabling_ends_other_sessions_and_keeps_this_one(user, clock) -> None:
    other, _ = sign_in()
    browser, _ = sign_in()
    enroll(browser, clock)
    assert other.get("/api/auth/me").status_code == 401
    assert browser.get("/api/auth/mfa").json() == {"enabled": True, "recovery_codes_remaining": 10}
    assert browser.post("/api/auth/mfa/enrollment", json={"password": PASSWORD}).status_code == 409


def test_login_asks_for_code_and_refuses_the_same_code_twice(user, clock) -> None:
    browser, _ = sign_in()
    secret, _codes = enroll(browser, clock)
    asked = sign_in()[1]
    assert asked.status_code == 401
    assert asked.json()["detail"]["code"] == "mfa_required"

    # O código que confirmou o cadastro já foi consumido.
    assert sign_in(totp(secret, clock["value"]))[1].json()["detail"]["code"] == "mfa_invalid"
    clock["value"] += 30
    fresh = totp(secret, clock["value"])
    assert sign_in(fresh)[1].status_code == 200
    assert sign_in(fresh)[1].status_code == 401


def test_recovery_code_works_once_and_is_stored_only_as_hash(user, clock, db_session) -> None:
    browser, _ = sign_in()
    _secret, codes = enroll(browser, clock)
    assert len(set(codes)) == 10
    stored = set(db_session.scalars(select(MfaRecoveryCodeModel.code_hash)))
    plain = {code.replace("-", "") for code in codes}
    assert len(stored) == 10
    assert not stored & (set(codes) | plain)
    # Um hash rápido e sem sal poderia ser conferido por quem tivesse só uma cópia do banco.
    assert not stored & {hashlib.sha256(code.encode()).hexdigest() for code in plain}

    recovered, first = sign_in(codes[0].lower())
    assert first.status_code == 200, first.text
    assert sign_in(codes[0])[1].status_code == 401
    assert recovered.get("/api/auth/mfa").json()["recovery_codes_remaining"] == 9
    trail = str([row.details for row in db_session.scalars(select(AuditEventModel))])
    assert codes[0] not in trail


def test_renewing_recovery_codes_invalidates_the_previous_set(user, clock) -> None:
    browser, _ = sign_in()
    secret, old = enroll(browser, clock)
    clock["value"] += 30
    renewed = browser.post(
        "/api/auth/mfa/recovery-codes",
        json={"password": PASSWORD, "code": totp(secret, clock["value"])},
    )
    assert renewed.status_code == 200, renewed.text
    assert sign_in(old[0])[1].status_code == 401
    assert sign_in(renewed.json()["recovery_codes"][0])[1].status_code == 200


def test_disabling_needs_both_factors(user, clock) -> None:
    browser, _ = sign_in()
    _secret, codes = enroll(browser, clock)
    denied = browser.post(
        "/api/auth/mfa/disable", json={"password": PASSWORD, "code": "000000"}
    )
    assert denied.status_code == 403
    assert browser.get("/api/auth/me").status_code == 200
    done = browser.post("/api/auth/mfa/disable", json={"password": PASSWORD, "code": codes[1]})
    assert done.status_code == 204
    assert browser.get("/api/auth/me").status_code == 200
    assert sign_in()[1].status_code == 200


def test_guessing_the_password_inside_a_session_is_throttled(user, clock) -> None:
    browser, _ = sign_in()
    body = {"password": "errada"}
    attempts = [browser.post("/api/auth/mfa/enrollment", json=body) for _ in range(6)]
    assert [item.status_code for item in attempts] == [403] * 5 + [429]


def test_ending_other_sessions(user) -> None:
    stolen, _ = sign_in()
    browser, _ = sign_in()
    assert browser.post("/api/auth/sessions/end-others").status_code == 204
    assert stolen.get("/api/auth/me").status_code == 401
    assert browser.get("/api/auth/me").status_code == 200


def test_admin_resets_a_colleague_but_not_themselves(user, clock, create_test_user) -> None:
    admin_row = create_test_user(email="adm@example.test", password=PASSWORD, role=UserRole.ADMIN)
    browser, _ = sign_in()
    enroll(browser, clock)
    admin, _ = sign_in(email="adm@example.test")
    assert admin.post(f"/api/users/{admin_row.id}/mfa/reset").status_code == 409
    assert admin.post(f"/api/users/{user.id}/mfa/reset").status_code == 204
    assert browser.get("/api/auth/me").status_code == 401
    assert sign_in()[1].status_code == 200
    doctor, _ = sign_in()
    assert doctor.post(f"/api/users/{admin_row.id}/mfa/reset").status_code == 403


def test_deactivation_does_not_leave_a_session_to_resume(user, create_test_user) -> None:
    create_test_user(email="adm@example.test", password=PASSWORD, role=UserRole.ADMIN)
    browser, _ = sign_in()
    admin, _ = sign_in(email="adm@example.test")
    for active in (False, True):
        changed = admin.patch(f"/api/users/{user.id}/status", json={"is_active": active})
        assert changed.status_code == 200
    assert browser.get("/api/auth/me").status_code == 401


def test_account_administration_stays_in_the_institution(
    user, create_test_user, db_session
) -> None:
    create_test_user(email="adm@example.test", password=PASSWORD, role=UserRole.ADMIN)
    outsider = create_test_user(email="fora@example.test", password=PASSWORD, role=UserRole.MEDICO)
    db_session.add(InstitutionModel(id="outra", name="Outra"))
    db_session.flush()
    outsider.institution_id = "outra"
    db_session.commit()
    admin, _ = sign_in(email="adm@example.test")
    assert "fora@example.test" not in {row["email"] for row in admin.get("/api/users").json()}
    base = f"/api/users/{outsider.id}"
    assert admin.patch(f"{base}/status", json={"is_active": False}).status_code == 404
    assert admin.patch(f"{base}/role", json={"role": "admin"}).status_code == 404
    assert admin.patch(f"{base}/clinical-profile", json={"crm_uf": "SP"}).status_code == 404
    assert admin.post(f"{base}/mfa/reset").status_code == 404
    created = admin.post(
        "/api/users",
        json={
            "name": "Pessoa Sintética",
            "email": "nova@example.test",
            "password": PASSWORD,
            "role": "medico",
            "institution_id": "outra",
        },
    )
    assert created.status_code == 403


def test_unknown_email_costs_a_password_check(client: TestClient, monkeypatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(auth_routes, "burn_password_check", calls.append)
    answer = client.post(
        "/api/auth/login", json={"email": "ninguem@example.test", "password": "qualquer"}
    )
    assert answer.status_code == 401
    assert calls == ["qualquer"]


def test_demo_accounts_exist_only_with_local_seed(client: TestClient, monkeypatch) -> None:
    def listed(**changes) -> list[dict]:
        monkeypatch.setattr(auth_routes, "settings", replace(settings, **changes))
        return client.get("/api/auth/demo-accounts").json()

    roles = [row["role"] for row in listed(auto_seed=True, environment="local")]
    assert roles[0] == "admin" and len(roles) == len(set(roles))
    # Profissões que atendem do mesmo jeito: uma conta de fisioterapia mostra todas.
    assert set(UserRole) - set(roles) == {
        "fonoaudiologo", "nutricionista", "dentista", "profissional_saude"
    }  # fmt: skip
    assert listed(auto_seed=False, environment="local") == []
    assert listed(auto_seed=True, environment="production") == []


def test_ready_reports_database_and_migration_failures(client: TestClient, monkeypatch) -> None:
    blank = create_engine("sqlite://")
    monkeypatch.setattr(main_module, "engine", blank)
    assert client.get("/ready").json() == {"status": "ready"}

    production = replace(settings, environment="production")
    monkeypatch.setattr(main_module, "settings", production)
    unmigrated = client.get("/api/ready")
    assert (unmigrated.status_code, unmigrated.json()) == (503, {"status": "unavailable"})

    class Down:
        def connect(self):
            raise OperationalError("SELECT 1", {}, Exception("host=segredo"))

    monkeypatch.setattr(main_module, "engine", Down())
    down = client.get("/ready")
    assert (down.status_code, down.json()) == (503, {"status": "unavailable"})
    # O processo segue vivo: reiniciar não conserta o banco.
    assert client.get("/health").status_code == 200


def _age_failures(db_session, minutes: int) -> None:
    for row in db_session.scalars(select(LoginThrottleModel)):
        row.window_started_at = datetime.now(UTC) - timedelta(minutes=minutes)
        if row.locked_until:
            row.locked_until = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()


def test_lockout_still_works_after_an_old_failure(user, db_session) -> None:
    assert sign_in(password="errada")[1].status_code == 401
    _age_failures(db_session, 16)
    statuses = [sign_in(password="errada")[1].status_code for _ in range(7)]
    assert statuses == [401] * 5 + [429] * 2
    # Vencido o bloqueio, a conta volta a responder e a contagem recomeça.
    _age_failures(db_session, 1)
    assert sign_in(password="errada")[1].status_code == 401
    assert sign_in()[1].status_code == 200


def test_second_factor_cannot_be_guessed_after_an_old_failure(user, clock, db_session) -> None:
    secret, _codes = enroll(sign_in()[0], clock)
    assert sign_in("000000")[1].status_code == 401
    _age_failures(db_session, 16)
    clock["value"] += 60
    statuses = [sign_in("000000")[1].status_code for _ in range(6)]
    assert statuses == [401] * 5 + [429]
    assert sign_in(totp(secret, clock["value"]))[1].status_code == 429


def test_parallel_guesses_are_all_counted(concurrent_database, user, db_session) -> None:
    db_session.rollback()
    barrier, statuses = threading.Barrier(12), []

    def guess() -> None:
        barrier.wait()
        statuses.append(sign_in(password="errada")[1].status_code)

    threads = [threading.Thread(target=guess) for _ in range(12)]
    [thread.start() for thread in threads]
    [thread.join(timeout=60) for thread in threads]
    assert set(statuses) <= {401, 429}
    count = db_session.scalar(select(LoginThrottleModel.failure_count))
    assert count == statuses.count(401) >= 5
    assert sign_in()[1].status_code == 429


def test_digits_of_other_scripts_are_a_wrong_code_not_a_crash(user, clock) -> None:
    browser, _ = sign_in()
    enroll(browser, clock)
    assert sign_in("\u0661\u0662\u0663\u0664\u0665\u0666")[1].status_code == 422
    body = {"password": PASSWORD, "code": "códigos"}
    assert browser.post("/api/auth/mfa/disable", json=body).status_code == 403


def test_two_sessions_ending_the_others_get_different_versions(
    concurrent_database, user, db_session
) -> None:
    user_id, new_session = user.id, sessionmaker(bind=db_session.get_bind())
    db_session.rollback()
    with new_session() as first, new_session() as second:
        copies = [first.get(UserModel, user_id), second.get(UserModel, user_id)]
        versions = []
        for session, copy in ((first, copies[0]), (second, copies[1])):
            identity = copy.identity
            session.expunge(copy)
            session.expunge(identity)
            session.rollback()
            session.add(copy)
        for session, copy in ((first, copies[0]), (second, copies[1])):
            AccountSecurityService(session).end_sessions(copy)
            versions.append(copy.identity.session_version)
            session.commit()
    assert versions[0] != versions[1]


def test_expected_revision_does_not_depend_on_the_working_directory(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    expected_revision.cache_clear()
    assert expected_revision()


def test_passwords_are_stored_with_the_recommended_argon2_cost() -> None:
    """Os testes usam um custo menor; outro processo mostra o que a aplicação usa."""

    stored = subprocess.run(
        [sys.executable, "-c", "from app.core.security import hash_password as h; print(h('x'))"],
        capture_output=True, text=True, check=True,
    ).stdout
    assert stored.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
