"""E-mail que sai de verdade: o canal, o envio um a um, o convite e a senha nova da equipe."""

# As fixtures `clinic`, `portal` e outras vêm de outros testes e reaparecem como parâmetro.
# ruff: noqa: F811

from __future__ import annotations

import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from smtp_server import SmtpServer
from sqlalchemy import select
from test_clinic_operations import clinic  # noqa: F401  (fixture)
from test_messages import _due, _messages, _want
from test_organizations import PASSWORD, Person, clinic_admin, operator  # noqa: F401  (fixtures)
from test_portal import BIRTH, Portal, portal  # noqa: F401  (fixture)

from app.cli.messages import send_all
from app.core.config import (
    Settings,
    UnsafeRuntimeConfiguration,
    settings,
    validate_runtime_settings,
)
from app.database.message_models import AccountMailModel, PortalPreferenceModel
from app.database.models import AuditEventModel, IdentityModel, IdentityTokenModel
from app.database.portal_models import PortalAccountModel
from app.domain.messaging import Channel
from app.main import app
from app.services import message_channels
from app.services.message_channels import (
    InvalidAddress,
    Outgoing,
    TemporaryFailure,
    adapter_for,
    channel_state,
)

NEW = "senha-nova-da-equipe"
ADMIN, HOME = "admin@b.local", "clinica-b"


def _configure(monkeypatch, **values) -> None:
    monkeypatch.setattr(message_channels, "settings", replace(settings, **values))


@pytest.fixture
def mail(monkeypatch):
    server = SmtpServer()
    _configure(monkeypatch, mail_url=server.url, mail_from="avisos@prescripta.test")
    yield server
    server.close()


def _outgoing(**values) -> Outgoing:
    return Outgoing(
        **{
            "channel": Channel.EMAIL,
            "address": "ana@portal.test",
            "subject": "Aviso da clínica",
            "text": "Há algo novo no portal.",
            "key": "fato-1",
        }
        | values
    )


def _text(message) -> str:
    return message.get_content()


def _send(db) -> dict:
    db.commit()
    counts = send_all(db)
    db.expire_all()
    return counts


# Canal --------------------------------------------------------------------------------------------


def test_the_message_leaves_by_smtp_and_repeats_its_identity(mail) -> None:
    channel = adapter_for(Channel.EMAIL)
    first, again = channel.send(_outgoing()), channel.send(_outgoing())
    other = channel.send(_outgoing(key="fato-2"))
    assert first == again != other
    message = mail.received[0]
    assert message["Subject"] == "Aviso da clínica"
    assert message["To"] == "ana@portal.test"
    assert message["From"] == "avisos@prescripta.test"
    assert message["Auto-Submitted"] == "auto-generated"
    assert message["Message-ID"] == mail.received[1]["Message-ID"]
    assert _text(message).strip() == "Há algo novo no portal."
    assert "fato-1" not in message.as_string()


def test_the_answer_of_the_server_says_if_it_is_worth_insisting(mail) -> None:
    mail.answers = {"nao@existe.test": "550 no such user", "cheia@caixa.test": "452 full"}
    channel = adapter_for(Channel.EMAIL)
    with pytest.raises(InvalidAddress):
        channel.send(_outgoing(address="nao@existe.test"))
    with pytest.raises(TemporaryFailure):
        channel.send(_outgoing(address="cheia@caixa.test"))
    mail.close()
    with pytest.raises(TemporaryFailure):
        channel.send(_outgoing())


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("550 5.1.1 User unknown", InvalidAddress),
        ("553 5.1.3 Bad address syntax", InvalidAddress),
        # O erro é da configuração de quem envia, não do endereço.
        ("554 5.7.1 Relay access denied", TemporaryFailure),
        ("550 5.7.1 Relaying denied", TemporaryFailure),
        ("530 5.7.0 Authentication required", TemporaryFailure),
        ("554 refused", TemporaryFailure),
    ],
)
def test_a_server_that_refuses_the_sender_does_not_condemn_the_address(
    mail, answer: str, problem: type[Exception]
) -> None:
    mail.answers = {"ana@portal.test": answer}
    with pytest.raises(problem):
        adapter_for(Channel.EMAIL).send(_outgoing())


def test_turning_email_on_again_gives_the_address_another_chance(portal, mail, db_session) -> None:
    person = portal.enter()
    _want(person, by_email=True)
    chosen = db_session.scalars(select(PortalPreferenceModel)).one()
    chosen.email_failed_at = datetime.now(UTC)
    db_session.commit()
    _want(person, by_email=True)  # Salvar outra preferência não muda nada.
    db_session.refresh(chosen)
    assert chosen.email_failed_at is not None
    _want(person, by_email=False)
    _want(person, by_email=True)
    db_session.refresh(chosen)
    assert chosen.email_failed_at is None


@pytest.mark.parametrize(
    ("environment", "mail_url", "state"),
    [
        ("development", "", {"email": "simulated", "sms": "simulated", "whatsapp": "simulated"}),
        ("development", "smtp://x", {"email": "real", "sms": "simulated", "whatsapp": "simulated"}),
        ("production", "", {"email": "off", "sms": "off", "whatsapp": "off"}),
        ("production", "smtps://x", {"email": "real", "sms": "off", "whatsapp": "off"}),
    ],
)
def test_outside_the_local_mode_nothing_pretends_to_be_sent(
    monkeypatch, environment: str, mail_url: str, state: dict[str, str]
) -> None:
    _configure(monkeypatch, environment=environment, mail_url=mail_url)
    assert {channel.value: channel_state(channel).value for channel in Channel} == state


def test_mail_outside_the_local_mode_needs_encryption_and_a_sender() -> None:
    safe = Settings(
        environment="production",
        database_url="postgresql+psycopg://x",
        secret_key="k" * 40,
        cors_origins=["https://clinica.test"],
        auto_seed=False,
        mail_url="smtp://user:pass@mail.test:587",
        mail_from="avisos@clinica.test",
        public_url="https://clinica.test",
        config_encryption_key="k" * 40,
    )
    validate_runtime_settings(safe)
    for wrong in (
        {"mail_url": "http://mail.test"},
        {"mail_from": ""},
        {"mail_from": "sem-arroba"},
        {"public_url": ""},
    ):
        with pytest.raises(UnsafeRuntimeConfiguration, match="PRESCRIPTA_"):
            validate_runtime_settings(replace(safe, **wrong))


def test_a_password_never_crosses_the_network_in_the_clear(monkeypatch) -> None:
    """Fora do ambiente local, servidor sem STARTTLS não recebe nem a senha nem a mensagem."""

    server = SmtpServer()
    url = server.url.replace("//", "//usuario:senha@")
    _configure(monkeypatch, environment="production", mail_url=url, mail_from="a@b.test")
    with pytest.raises(TemporaryFailure):
        adapter_for(Channel.EMAIL).send(_outgoing())
    server.close()
    assert server.received == []


# Um de cada vez -----------------------------------------------------------------------------------


def _two_waiting(portal: Portal, mail: SmtpServer) -> None:
    _want(portal.enter(), by_email=True)
    _send(portal.db)
    mail.received.clear()  # o convite do portal também foi por e-mail
    for hour in (9, 10):
        record = portal.clinic.book(hour).json()
        portal.clinic.act(record, "cancel", reason_code="clinic_unavailable")
    assert [item.status for item in _messages(portal)] == ["pending", "pending"]
    _due(portal)


def test_what_already_left_is_not_sent_again_after_a_crash(
    portal: Portal, mail, monkeypatch
) -> None:
    _two_waiting(portal, mail)
    original = message_channels.SmtpChannel.send

    def crash_on_the_second(self, message: Outgoing) -> str:
        assert not portal.db.in_transaction(), "nenhuma transação espera o servidor de e-mail"
        if mail.received:
            raise KeyboardInterrupt
        return original(self, message)

    monkeypatch.setattr(message_channels.SmtpChannel, "send", crash_on_the_second)
    with pytest.raises(KeyboardInterrupt):
        send_all(portal.db)
    portal.db.rollback()
    first, second = _messages(portal)
    assert (first.status, first.attempts) == ("sent", 1)
    assert (second.status, second.attempts) == ("pending", 1)

    monkeypatch.setattr(message_channels.SmtpChannel, "send", original)
    # A tentativa que caiu no meio já conta, e a próxima espera a hora dela.
    assert _send(portal.db)["demo"] == {}
    _due(portal)
    assert _send(portal.db)["demo"] == {"sent": 1}
    assert len(mail.received) == 2


def test_an_unexpected_answer_does_not_stop_the_others(portal: Portal, mail, monkeypatch) -> None:
    _two_waiting(portal, mail)
    original = message_channels.SmtpChannel.send

    def fails_once(self, message: Outgoing) -> str:
        monkeypatch.setattr(message_channels.SmtpChannel, "send", original)
        raise RuntimeError("resposta que ninguém previu")

    monkeypatch.setattr(message_channels.SmtpChannel, "send", fails_once)
    assert _send(portal.db)["demo"] == {"postponed": 1, "sent": 1}


def test_the_portal_says_which_channels_really_deliver(portal: Portal, mail) -> None:
    person = portal.enter()
    assert person.get("/api/portal/account/preferences").json()["channels"] == {
        "email": "real",
        "sms": "simulated",
        "whatsapp": "simulated",
    }


def test_a_channel_that_is_off_cannot_be_chosen(portal: Portal, monkeypatch) -> None:
    person = portal.enter()
    _configure(monkeypatch, environment="production")
    _want(person, by_email=True, expect=422)


# Convite da equipe --------------------------------------------------------------------------------


def _invite(admin: Person, email: str = "nova@equipe.test") -> dict:
    answer = admin.post(
        "/api/organization/invitations",
        json={"name": "Nova Pessoa", "email": email, "role": "psicologo"},
    )
    assert answer.status_code == 201, answer.text
    return answer.json()


def _link(message, path: str) -> str:
    found = re.search(rf"{path}#(\S+)", _text(message))
    assert found, _text(message)
    return found[1]


def _accept(fragment: str, **extra):
    token, _, proof = fragment.partition(".")
    return TestClient(app).post(
        "/api/auth/invitations/accept",
        json={"token": token, "mail_proof": proof or None, "password": PASSWORD} | extra,
    )


def _identity(db, email: str) -> IdentityModel:
    db.expire_all()
    return db.scalars(select(IdentityModel).where(IdentityModel.email == email)).one()


def test_an_invitation_by_mail_opens_the_account_and_proves_the_address(
    clinic_admin, mail, db_session
) -> None:
    assert _invite(clinic_admin)["emailed"] is True
    stored = db_session.scalars(select(AccountMailModel)).one()
    assert "http" not in (stored.link_encrypted or "")
    assert _send(db_session)[HOME] == {"sent": 1}
    message = mail.received[0]
    assert message["To"] == "nova@equipe.test"
    assert "sem-relacao" not in _text(message)
    db_session.refresh(stored)
    assert stored.status == "sent" and stored.link_encrypted is None
    assert _accept(_link(message, "/invite")).status_code == 200
    assert _identity(db_session, "nova@equipe.test").email_confirmed_at is not None


def test_the_link_copied_by_the_administrator_does_not_prove_the_address(
    clinic_admin, mail, db_session
) -> None:
    token = _invite(clinic_admin)["token"]
    assert _accept(f"{token}.{'0' * 64}").status_code == 200
    assert _identity(db_session, "nova@equipe.test").email_confirmed_at is None


def test_a_cancelled_or_replaced_invitation_is_not_sent(clinic_admin, mail, db_session) -> None:
    first = _invite(clinic_admin)
    _invite(clinic_admin)
    other = _invite(clinic_admin, "outra@equipe.test")
    clinic_admin.delete(f"/api/organization/invitations/{other['invitation']['id']}")
    assert _send(db_session)[HOME] == {"sent": 1}
    assert first["token"] not in _text(mail.received[0])
    assert all(item.link_encrypted is None for item in db_session.scalars(select(AccountMailModel)))


def test_without_mail_the_invitation_is_still_handed_over_by_link(clinic_admin, db_session) -> None:
    answer = _invite(clinic_admin)
    assert answer["emailed"] is False and len(answer["token"]) == 43
    assert db_session.scalars(select(AccountMailModel)).all() == []


def test_the_first_administrator_of_a_clinic_receives_the_invitation(
    operator, mail, db_session
) -> None:
    answer = operator.post(
        "/api/platform/organizations",
        json={
            "id": "clinica-nova", "name": "Clínica Nova", "kind": "multiprofessional",
            "plan": "clinic", "admin_name": "Dona Nova", "admin_email": "dona@nova.test",
        },
    )  # fmt: skip
    assert answer.status_code == 201, answer.text
    assert answer.json()["admin_invitation"]["emailed"] is True
    assert _send(db_session)["clinica-nova"] == {"sent": 1}
    assert mail.received[0]["To"] == "dona@nova.test"


def test_a_portal_invitation_goes_to_the_patient_and_proves_the_address(
    portal: Portal, mail
) -> None:
    answer = portal.invite()
    assert answer.json()["emailed"] is True
    assert _send(portal.db)["demo"] == {"sent": 1}
    fragment = _link(mail.received[0], "/portal/demo/convite")
    token, _, proof = fragment.partition(".")
    accepted = TestClient(app).post(
        "/api/portal/invitations/accept",
        json={
            "token": token, "mail_proof": proof, "password": PASSWORD,
            "birth_date": str(BIRTH),
        },
    )  # fmt: skip
    assert accepted.status_code == 204, accepted.text
    portal.db.expire_all()
    account = portal.db.scalars(select(PortalAccountModel)).one()
    assert account.email_confirmed_at is not None


# Senha esquecida ----------------------------------------------------------------------------------


def _forgot(email: str) -> int:
    return TestClient(app).post("/api/auth/password/forgotten", json={"email": email}).status_code


def _reset(token: str, password: str = NEW):
    return TestClient(app).post(
        "/api/auth/password/reset", json={"token": token, "new_password": password}
    )


def _enter(email: str, password: str, **extra):
    return TestClient(app).post(
        "/api/auth/login", json={"email": email, "password": password} | extra
    )


def test_a_forgotten_password_is_replaced_by_mail(clinic_admin, mail, db_session) -> None:
    # A mesma resposta para quem existe e quem não existe, e pedir de novo não enche a caixa.
    for address in (ADMIN, "ninguem@lugar.test", ADMIN.upper()):
        assert _forgot(address) == 204
    assert _send(db_session)[HOME] == {"sent": 1}
    assert len(mail.received) == 1
    token = _link(mail.received[0], "/password")
    trail = " ".join(str(item.details) for item in db_session.scalars(select(AuditEventModel)))
    assert token not in trail and ADMIN not in trail

    assert _reset(token, "curta").status_code == 422
    assert _reset(token).status_code == 204
    assert _reset(token).json()["detail"]["code"] == "reset_invalid"
    # Quem estava dentro com a senha antiga sai.
    assert clinic_admin.get("/api/auth/me").status_code == 401
    assert _enter(ADMIN, PASSWORD).status_code == 401
    assert _enter(ADMIN, NEW).status_code == 200
    assert _identity(db_session, ADMIN).email_confirmed_at is not None


def test_the_second_factor_still_guards_the_account_after_a_reset(
    clinic_admin, mail, db_session
) -> None:
    identity = _identity(db_session, ADMIN)
    identity.mfa_enabled = True
    _forgot(ADMIN)
    _send(db_session)
    assert _reset(_link(mail.received[0], "/password")).status_code == 204
    answer = _enter(ADMIN, NEW)
    assert (answer.status_code, answer.json()["detail"]["code"]) == (401, "mfa_required")


def test_a_newer_link_and_time_close_the_older_one(clinic_admin, mail, db_session) -> None:
    _forgot(ADMIN)
    _send(db_session)
    for item in db_session.scalars(select(IdentityTokenModel)):
        item.created_at = datetime.now(UTC) - timedelta(minutes=10)
    db_session.commit()
    _forgot(ADMIN)
    _send(db_session)
    older, newer = (_link(message, "/password") for message in mail.received)
    assert _reset(older).json()["detail"]["code"] == "reset_invalid"

    for item in db_session.scalars(select(IdentityTokenModel)):
        item.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()
    assert _reset(newer).json()["detail"]["code"] == "reset_invalid"


def test_without_mail_nobody_waits_for_a_message_that_never_comes(clinic_admin) -> None:
    visitor = TestClient(app)
    assert visitor.get("/api/auth/options").json()["password_recovery"] is False
    answer = visitor.post("/api/auth/password/forgotten", json={"email": ADMIN})
    assert (answer.status_code, answer.json()["detail"]["code"]) == (409, "mail_off")


def test_recovery_is_offered_with_mail(mail) -> None:
    assert TestClient(app).get("/api/auth/options").json()["password_recovery"] is True


# Confirmar o endereço -----------------------------------------------------------------------------


def test_the_person_confirms_the_address_from_the_account_page(
    clinic_admin, mail, db_session
) -> None:
    assert clinic_admin.get("/api/auth/me").json()["email_confirmed"] is False
    assert clinic_admin.post("/api/auth/email/confirmation").status_code == 204
    _send(db_session)
    token = _link(mail.received[0], "/confirm-email")
    confirm = TestClient(app).post("/api/auth/email/confirm", json={"token": token})
    assert confirm.status_code == 204, confirm.text
    assert clinic_admin.get("/api/auth/me").json()["email_confirmed"] is True
    # Um código de confirmação não serve para trocar a senha.
    assert clinic_admin.post("/api/auth/email/confirmation").json()["detail"]["code"] == (
        "already_confirmed"
    )


def test_a_confirmation_code_does_not_change_the_password(clinic_admin, mail, db_session) -> None:
    clinic_admin.post("/api/auth/email/confirmation")
    _send(db_session)
    token = _link(mail.received[0], "/confirm-email")
    assert _reset(token).json()["detail"]["code"] == "reset_invalid"


def test_mail_that_does_not_leave_is_given_up_and_forgets_the_link(
    clinic_admin, mail, db_session
) -> None:
    _invite(clinic_admin)
    mail.answers["nova@equipe.test"] = "550 no such user"
    assert _send(db_session)[HOME] == {"failed": 1}
    item = db_session.scalars(select(AccountMailModel)).one()
    assert (item.status, item.problem, item.link_encrypted) == ("dead", "invalid_address", None)
    shown = clinic_admin.get("/api/organization/invitations").json()[0]
    assert shown["mail"] == "dead"
