"""Entrar com a conta da organização: a ligação é da própria pessoa, nunca pelo e-mail."""

from __future__ import annotations

import time
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import identity_provider as fake
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_account_security import totp

from app.core.config import (
    Settings,
    UnsafeRuntimeConfiguration,
    settings,
    validate_runtime_settings,
)
from app.core.security import digest
from app.database.models import (
    AuditEventModel,
    IdentityLoginModel,
    IdentityModel,
    IdentityTokenModel,
    UserModel,
)
from app.database.tenancy import acting_for
from app.domain.user import UserRole
from app.main import app
from app.services import identity_provider
from app.services.account_mail import AccountTokens
from app.services.calendar_feed import CalendarFeed

PASSWORD = "Admin@12345"
BASE = "/api/auth/provider"


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> Iterator[fake.Provider]:
    server = fake.Provider()
    changed = replace(
        settings,
        oidc_issuer=server.url,
        oidc_client_id=fake.CLIENT,
        oidc_client_secret=fake.SECRET,
        oidc_name="Conta da rede",
    )
    monkeypatch.setattr(identity_provider, "settings", changed)
    identity_provider.forget_provider()
    yield server
    server.close()
    identity_provider.forget_provider()


@pytest.fixture
def people(client, create_test_user) -> dict[str, TestClient]:
    """Duas pessoas já dentro, cada uma no próprio navegador."""

    found = {}
    for name in ("ana", "bia"):
        create_test_user(email=f"{name}@clinica.test", role=UserRole.MEDICO)
        found[name] = TestClient(app)
        entered = found[name].post(
            "/api/auth/login", json={"email": f"{name}@clinica.test", "password": PASSWORD}
        )
        assert entered.status_code == 200, entered.text
    return found


def _link(browser: TestClient, provider: fake.Provider, subject: str = "pessoa-1", **extra):
    started = browser.post(f"{BASE}/link/start", json={"password": PASSWORD} | extra)
    if started.status_code != 200:
        return started
    state, code = provider.sign_in(started.json()["authorize_url"], subject)
    return browser.post(f"{BASE}/link/finish", json={"state": state, "code": code})


def _enter(browser: TestClient, provider: fake.Provider, subject: str = "pessoa-1"):
    started = browser.post(f"{BASE}/start")
    assert started.status_code == 200, started.text
    state, code = provider.sign_in(started.json()["authorize_url"], subject)
    return browser.post(f"{BASE}/finish", json={"state": state, "code": code})


def _code(answer) -> str:
    return answer.json()["detail"]["code"]


def test_a_linked_person_enters_without_the_password(provider, people, db_session) -> None:
    assert _link(people["ana"], provider).status_code == 204
    entered = _enter(TestClient(app), provider)
    assert entered.status_code == 200, entered.text
    assert entered.json()["session"]["user"]["email"] == "ana@clinica.test"
    state = people["ana"].get(f"{BASE}/link").json()
    assert (state["linked"], state["provider"]) == (True, "Conta da rede")
    assert state["last_used_at"]
    kept = str([vars(item) for model in (AuditEventModel, IdentityLoginModel)
                for item in db_session.scalars(select(model))])  # fmt: skip
    assert "pessoa-1" not in kept and fake.SECRET not in kept and "acesso-nao-usado" not in kept


def test_the_request_asks_for_nothing_but_who_the_person_is(provider, people) -> None:
    started = TestClient(app).post(f"{BASE}/start")
    address = started.json()["authorize_url"]
    assert "scope=openid&" in address and "code_challenge_method=S256" in address
    assert fake.SECRET not in address
    cookie = started.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_the_same_email_at_the_provider_opens_nothing(
    provider, client, create_test_user, db_session
) -> None:
    """O provedor diz `email_verified`. Ainda assim só a ligação feita por dentro vale."""

    create_test_user(email="admin@b.local", role=UserRole.ADMIN)
    refused = _enter(TestClient(app), provider)
    assert (refused.status_code, _code(refused)) == (403, "login_not_linked")
    assert db_session.scalar(select(IdentityLoginModel)) is None


def test_linking_asks_for_the_password_and_one_account_serves_one_person(provider, people) -> None:
    refused = _link(people["ana"], provider, password="errada")
    assert (refused.status_code, _code(refused)) == (403, "reauthentication_failed")
    assert _link(people["ana"], provider).status_code == 204
    taken = _link(people["bia"], provider)
    assert (taken.status_code, _code(taken)) == (409, "login_taken")
    # Ligar outra conta troca a anterior, que deixa de valer.
    assert _link(people["ana"], provider, "pessoa-2").status_code == 204
    assert _enter(TestClient(app), provider).status_code == 403
    assert _enter(TestClient(app), provider, "pessoa-2").status_code == 200


@pytest.mark.parametrize(("who", "colleague"), [("ana", "bia"), ("bia", "ana")])
def test_changing_the_own_link_never_touches_the_colleague(
    provider, people, who: str, colleague: str
) -> None:
    for name in people:
        assert _link(people[name], provider, subject=f"conta-{name}").status_code == 204
    # Nos dois sentidos: quem tem o cadastro mais antigo e quem tem o mais novo.
    taken = _link(people[who], provider, subject=f"conta-{colleague}")
    assert (taken.status_code, _code(taken)) == (409, "login_taken")
    assert _link(people[who], provider, subject="conta-nova").status_code == 204
    removed = people[who].post(f"{BASE}/link/remove", json={"password": PASSWORD})
    assert removed.status_code == 204, removed.text
    assert people[who].get(f"{BASE}/link").json()["linked"] is False
    entered = _enter(TestClient(app), provider, subject=f"conta-{colleague}")
    assert entered.json()["session"]["user"]["email"] == f"{colleague}@clinica.test"


def test_a_trip_belongs_to_the_browser_and_to_the_person_who_started(provider, people) -> None:
    started = people["ana"].post(f"{BASE}/link/start", json={"password": PASSWORD})
    state, code = provider.sign_in(started.json()["authorize_url"], "pessoa-1")
    body = {"state": state, "code": code}
    # Sem o cookie, com o cookie de outra pessoa e por outro caminho.
    for answer in (
        people["bia"].post(f"{BASE}/link/finish", json=body),
        people["ana"].post(f"{BASE}/finish", json=body),
        people["ana"].post(f"{BASE}/link/finish", json=body | {"state": state[:-1] + "_"}),
    ):
        assert (answer.status_code, _code(answer)) == (409, "trip_invalid")
    people["bia"].cookies.set("prescripta_provider", started.cookies["prescripta_provider"])
    assert people["bia"].post(f"{BASE}/link/finish", json=body).status_code == 409


def test_a_code_is_used_once(provider, people) -> None:
    _link(people["ana"], provider)
    browser = TestClient(app)
    started = browser.post(f"{BASE}/start")
    state, code = provider.sign_in(started.json()["authorize_url"], "pessoa-1")
    body = {"state": state, "code": code}
    assert browser.post(f"{BASE}/finish", json=body).status_code == 200
    again = browser.post(f"{BASE}/finish", json=body)
    assert (again.status_code, _code(again)) == (409, "trip_invalid")
    browser.cookies.set("prescripta_provider", started.cookies["prescripta_provider"])
    assert browser.post(f"{BASE}/finish", json=body).status_code == 502


@pytest.mark.parametrize(
    "claims",
    [
        {"iss": "https://outro.test"}, {"aud": "outro-cliente"}, {"nonce": "outro"},
        {"nonce": None}, {"sub": None}, {"sub": ""}, {"exp": int(time.time()) - 600},
        {"exp": None}, {"aud": [fake.CLIENT, "outro"]},
        {"aud": [fake.CLIENT, "outro"], "azp": "outro"},
    ],
    ids=["emissor", "destino", "nonce", "sem-nonce", "sem-pessoa", "pessoa-vazia", "vencido",
         "sem-prazo", "dois-destinos", "pedido-por-outro"],
)  # fmt: skip
def test_an_answer_that_is_not_for_this_trip_is_refused(provider, people, claims) -> None:
    _link(people["ana"], provider)
    provider.claims = claims
    refused = _enter(TestClient(app), provider)
    assert (refused.status_code, _code(refused)) == (502, "provider_refused")


@pytest.mark.parametrize("how", ["none", "hs256", "other_key"])
def test_a_signature_that_proves_nothing_is_refused(provider, people, how) -> None:
    _link(people["ana"], provider)
    headers = {"kid": provider.kid}
    known = provider.public_key()["n"]
    other = fake.rsa.generate_private_key(public_exponent=65537, key_size=2048)
    provider.sign = {
        "none": lambda claims: jwt.encode(claims, None, algorithm="none", headers=headers),
        "hs256": lambda claims: jwt.encode(claims, known, algorithm="HS256", headers=headers),
        "other_key": lambda claims: jwt.encode(claims, other, algorithm="RS256", headers=headers),
    }[how]
    assert _enter(TestClient(app), provider).status_code == 502


@pytest.mark.parametrize(
    "changes",
    [
        {"issuer": "https://outro.test"}, {"code_challenge_methods_supported": ["plain"]},
        {"token_endpoint": "http://169.254.169.254/latest"}, {"authorization_endpoint": None},
    ],
    ids=["emissor", "sem-pkce", "endereco-interno", "incompleto"],
)  # fmt: skip
def test_a_provider_that_describes_itself_wrong_is_refused(provider, people, changes) -> None:
    provider.changes = changes
    refused = TestClient(app).post(f"{BASE}/start")
    assert (refused.status_code, _code(refused)) == (502, "provider_refused")


def test_a_new_key_is_found_and_the_description_is_read_once(provider, people) -> None:
    _link(people["ana"], provider)
    provider.new_key()
    assert _enter(TestClient(app), provider).status_code == 200
    assert provider.asked.count("/.well-known/openid-configuration") == 1
    assert provider.asked.count("/keys") == 2


def test_the_second_factor_of_the_account_is_still_asked(provider, people, db_session) -> None:
    _link(people["ana"], provider)
    started = people["ana"].post("/api/auth/mfa/enrollment", json={"password": PASSWORD})
    secret = started.json()["secret"]
    now = time.time()
    confirmed = people["ana"].post(
        "/api/auth/mfa/enrollment/confirm", json={"code": totp(secret, now - 30)}
    )
    assert confirmed.status_code == 200, confirmed.text
    browser = TestClient(app)
    waiting = _enter(browser, provider)
    assert waiting.json() == {"mfa_required": True, "session": None}
    assert browser.get("/api/auth/me").status_code == 401
    wrong = browser.post(f"{BASE}/mfa", json={"code": "000000"})
    assert (wrong.status_code, _code(wrong)) == (401, "mfa_invalid")
    done = browser.post(f"{BASE}/mfa", json={"code": totp(secret, now)})
    assert done.status_code == 200, done.text
    assert browser.get("/api/auth/me").status_code == 200


def test_who_lost_access_does_not_enter(provider, people, db_session) -> None:
    _link(people["ana"], provider)
    person = db_session.scalar(select(UserModel).where(UserModel.email == "ana@clinica.test"))
    person.is_active = False
    db_session.commit()
    refused = _enter(TestClient(app), provider)
    assert refused.status_code == 403
    assert "set-cookie" not in refused.headers


def test_turning_it_off_and_recovering_the_password_remove_the_link(
    provider, people, db_session
) -> None:
    _link(people["ana"], provider)
    wrong = people["ana"].post(f"{BASE}/link/remove", json={"password": "errada"})
    assert wrong.status_code == 403
    done = people["ana"].post(f"{BASE}/link/remove", json={"password": PASSWORD})
    assert done.status_code == 204
    assert _enter(TestClient(app), provider).status_code == 403
    # Quem recupera a senha pode estar tirando da conta quem entrou nela.
    _link(people["ana"], provider)
    identity = db_session.scalar(
        select(IdentityModel).where(IdentityModel.email == "ana@clinica.test")
    )
    token = "endereco-de-uso-unico"
    now = datetime.now(UTC)
    db_session.add(
        IdentityTokenModel(
            identity_id=identity.id,
            purpose="password",
            token_sha256=digest(token),
            expires_at=now + timedelta(hours=1),
        )
    )
    db_session.commit()
    AccountTokens(db_session).reset_password(token, "outra-senha-longa")
    db_session.commit()
    assert _enter(TestClient(app), provider).status_code == 403


def test_changing_the_password_removes_who_linked_an_account_or_copied_the_calendar(
    provider, people, db_session
) -> None:
    _link(people["ana"], provider)
    person = db_session.scalar(select(UserModel).where(UserModel.email == "ana@clinica.test"))
    with acting_for(db_session, person.institution_id):
        address = CalendarFeed(db_session).create(person)
    db_session.commit()
    done = people["ana"].post(
        "/api/auth/password", json={"password": PASSWORD, "new_password": "outra-senha-longa"}
    )
    assert done.status_code == 204, done.text
    assert _enter(TestClient(app), provider).status_code == 403
    assert CalendarFeed(db_session).read(address) is None


def test_a_provider_that_does_not_mention_pkce_is_still_used_with_it(provider, people) -> None:
    """A Microsoft não publica este campo, que é opcional na norma. O código vai com PKCE igual."""

    provider.changes = {"code_challenge_methods_supported": None}
    _link(people["ana"], provider)
    assert _enter(TestClient(app), provider).status_code < 400


def test_the_screen_offers_it_only_when_it_is_set(provider, client) -> None:
    assert client.get("/api/auth/options").json()["provider"] == "Conta da rede"


def test_without_configuration_there_is_no_provider(client) -> None:
    assert client.get("/api/auth/options").json()["provider"] is None
    off = client.post(f"{BASE}/start")
    assert (off.status_code, _code(off)) == (404, "provider_off")


@pytest.mark.parametrize(
    ("values", "problem"),
    [
        ({"oidc_issuer": "http://entrada.test", "oidc_client_id": "a"}, "OIDC_ISSUER"),
        ({"oidc_issuer": "https://entrada.test"}, "OIDC_CLIENT_ID"),
        (
            {"oidc_issuer": "https://entrada.test", "oidc_client_id": "a", "public_url": ""},
            "PUBLIC_URL",
        ),
    ],
)
def test_outside_a_local_machine_the_configuration_is_checked(values, problem) -> None:
    with pytest.raises(UnsafeRuntimeConfiguration, match=problem):
        validate_runtime_settings(Settings(environment="staging", **values))
