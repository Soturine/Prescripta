"""Mensagens ao paciente: quem recebe, o que o texto diz, repetição, falha e aviso de entrega."""

# As fixtures `clinic` e `portal` vêm de outros testes e reaparecem como parâmetro.
# ruff: noqa: F811

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_clinic_operations import _start_a_visit, clinic  # noqa: F401  (fixture)
from test_portal import PASSWORD, Portal, portal  # noqa: F401  (fixture)

from app.cli.messages import dispatch_all
from app.core.config import settings
from app.database.clinic_models import ClinicReminderModel
from app.database.message_models import (
    MessageReceiptModel,
    OutboundMessageModel,
    PortalPreferenceModel,
)
from app.database.models import AuditEventModel, InstitutionModel, PatientModel
from app.database.portal_models import PortalAccountModel, PortalLinkModel, PortalSessionModel
from app.domain.messaging import MAX_ATTEMPTS, MessageKind, after_quiet_hours, compose
from app.main import app
from app.services import message_channels, message_outbox

SP = ZoneInfo("America/Sao_Paulo")
SECRET = "-".join(["segredo", "de", "teste"] * 3)
ALWAYS = {"timezone": "America/Sao_Paulo", "quiet_start": 0, "quiet_end": 0}


@pytest.fixture(autouse=True)
def sent(monkeypatch) -> message_channels.SimulatedChannel:
    """Um simulador novo por teste."""

    channel = message_channels.SimulatedChannel()
    monkeypatch.setattr(message_channels, "simulator", channel)
    return channel


def _want(person: TestClient, *, expect: int = 200, **choice: Any) -> dict:
    answer = person.put("/api/portal/account/preferences", json=ALWAYS | choice)
    assert answer.status_code == expect, answer.text
    return answer.json()


def _dispatch(portal: Portal) -> dict[str, int]:
    answer = portal.clinic.client.post(
        "/api/clinic/reminders/dispatch", headers=portal.clinic.headers["admin"]
    )
    assert answer.status_code == 200, answer.text
    portal.db.expire_all()
    return {key: value for key, value in answer.json().items() if value}


def _due(portal: Portal) -> None:
    for model in (ClinicReminderModel, OutboundMessageModel):
        for item in portal.db.scalars(select(model).where(model.status == "pending")):
            item.due_at = datetime.now(UTC) - timedelta(minutes=1)
    portal.db.commit()


def _cancelled_by_the_clinic(portal: Portal, hour: int) -> None:
    record = portal.clinic.book(hour).json()
    answer = portal.clinic.act(record, "cancel", reason_code="clinic_unavailable")
    assert answer.status_code == 200, answer.text


def _messages(portal: Portal) -> list[OutboundMessageModel]:
    portal.db.expire_all()
    return list(portal.db.scalars(select(OutboundMessageModel).order_by(OutboundMessageModel.id)))


# Regras puras ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("hour", "start", "end", "leaves"),
    [
        (12, 21, 8, "04 12:30"),  # fora do silêncio
        (22, 21, 8, "05 08:00"),  # silêncio que atravessa a meia-noite
        (3, 21, 8, "04 08:00"),
        (8, 21, 8, "04 08:30"),  # o fim já é hora de sair
        (21, 21, 8, "05 08:00"),  # o começo já é silêncio
        (13, 12, 14, "04 14:00"),
        (3, 0, 0, "04 03:30"),  # horas iguais: sem silêncio
    ],
)
def test_nothing_leaves_during_quiet_hours(hour: int, start: int, end: int, leaves: str) -> None:
    moment = datetime(2027, 1, 4, hour, 30, tzinfo=SP).astimezone(UTC)
    allowed = after_quiet_hours(moment, SP, start, end)
    assert allowed.astimezone(SP).strftime("%d %H:%M") == leaves


def test_quiet_hours_follow_the_clock_of_who_receives() -> None:
    moment = datetime(2027, 1, 4, 11, tzinfo=UTC)
    assert after_quiet_hours(moment, SP, 21, 8) == moment
    new_york = after_quiet_hours(moment, ZoneInfo("America/New_York"), 21, 8)
    assert new_york == datetime(2027, 1, 4, 13, tzinfo=UTC)


def test_the_person_chooses_the_language_of_the_messages(portal: Portal) -> None:
    person = portal.enter()
    _want(person, by_email=True, locale="en-US")
    assert person.get("/api/portal/me").json()["locale"] == "en-US"
    _want(person, by_email=True)
    assert person.get("/api/portal/me").json()["locale"] == "en-US"


@pytest.mark.parametrize("locale", ["pt-BR", "en-US", "es-ES"])
def test_every_text_is_neutral_and_complete(locale: str) -> None:
    for kind in MessageKind:
        text = compose(kind, locale, starts_at=datetime(2027, 1, 4, 9), link="https://x.test/a")
        assert "{" not in text and "None" not in text and len(text) < 230
    assert compose(MessageKind.CONTENT_RELEASED, "xx") == compose(
        MessageKind.CONTENT_RELEASED, "pt-BR"
    )


# Quem recebe -------------------------------------------------------------------------------------


def test_nobody_receives_anything_without_choosing(portal: Portal, sent) -> None:
    person = portal.enter()
    chosen = person.get("/api/portal/account/preferences").json()
    assert (chosen["by_email"], chosen["by_sms"], chosen["by_whatsapp"]) == (False, False, False)
    assert (chosen["quiet_start"], chosen["quiet_end"]) == (21, 8)
    portal.clinic.book(9)
    _due(portal)
    assert _dispatch(portal) == {}
    assert _messages(portal) == [] and not sent.recent


def test_a_reminder_says_only_when_and_goes_once(portal: Portal, sent) -> None:
    person = portal.enter()
    _want(person, by_email=True, by_sms=True, phone="+5511999990000")
    portal.clinic.book(9)
    assert _dispatch(portal) == {}
    _due(portal)
    assert _dispatch(portal) == {"sent": 2}
    assert _dispatch(portal) == {}

    texts = {message.text for message in sent.recent}
    day = portal.clinic.day.strftime("%d/%m/%Y")
    expected = f"Lembrete de sua clínica: você tem um horário em {day} às 09:00."
    assert texts == {f"{expected} Detalhes no portal."}
    assert {message.address for message in sent.recent} == {"ana@portal.test", "+5511999990000"}
    # A equipe acompanha sem ler texto nem endereço.
    listed = portal.clinic.client.get(
        "/api/portal-admin/messages", headers=portal.clinic.headers["reception"]
    )
    assert {item["status"] for item in listed.json()} == {"sent"}
    assert "portal.test" not in listed.text and "999990000" not in listed.text


def test_the_same_fact_registered_twice_is_one_message(portal: Portal) -> None:
    _want(portal.enter(), by_email=True)
    patient = portal.clinic.ids["patient"]
    institution = portal.db.get(PatientModel, patient).institution_id
    outbox = message_outbox.MessageOutbox(portal.db, institution)
    queued = [
        outbox.notify(MessageKind.CONTENT_RELEASED, patient, fact) for fact in ("1", "1", "2")
    ]
    portal.db.commit()
    assert queued == [1, 0, 1]
    assert len(_messages(portal)) == 2


def test_the_reminder_follows_what_happened_to_the_visit(
    portal: Portal, sent
) -> None:
    person = portal.enter()
    _want(person, by_email=True)
    _cancelled_by_the_clinic(portal, 9)
    kinds = [item.kind for item in _messages(portal)]
    assert kinds == ["appointment_changed"]
    _due(portal)
    assert _dispatch(portal) == {"sent": 1}
    assert "mudou" in sent.recent[0].text

    # Cancelado depois de entrar na caixa: o lembrete não sai.
    portal.clinic.book(10)
    for reminder in portal.db.scalars(select(ClinicReminderModel)):
        reminder.due_at = datetime.now(UTC) - timedelta(minutes=1)
    portal.db.get_one(PortalPreferenceModel, 1).quiet_start = datetime.now(SP).hour
    portal.db.get_one(PortalPreferenceModel, 1).quiet_end = (datetime.now(SP).hour + 2) % 24
    portal.db.commit()
    assert _dispatch(portal) == {"postponed": 1}
    appointment = _messages(portal)[-1].appointment_id
    listed = person.get(f"/api/portal/patients/{portal.clinic.ids['patient']}/appointments")
    current = next(item for item in listed.json() if item["id"] == appointment)
    done = person.post(
        f"/api/portal/appointments/{appointment}/cancel",
        json={"expected_version": current["version"]},
    )
    assert done.status_code == 200, done.text
    _due(portal)
    assert _dispatch(portal) == {}
    last = _messages(portal)[-1]
    assert (last.status, last.problem) == ("cancelled", "no_longer_needed")
    # Quem cancelou foi a própria pessoa: não recebe aviso do que ela mesma fez.
    assert [item.kind for item in _messages(portal)].count("appointment_changed") == 1


@pytest.mark.parametrize("change", ["turned_off", "access_ended", "no_address"])
def test_what_changed_after_queueing_is_checked_again(
    portal: Portal, sent, change: str
) -> None:
    person = portal.enter()
    _want(person, by_email=True)
    _cancelled_by_the_clinic(portal, 9)
    if change == "turned_off":
        _want(person, by_email=False)
    elif change == "access_ended":
        portal.db.scalar(select(PortalLinkModel)).revoked_at = datetime.now(UTC)
    else:
        portal.db.scalar(select(PortalAccountModel)).blocked_at = datetime.now(UTC)
    portal.db.commit()
    _due(portal)
    assert _dispatch(portal)["cancelled"] >= 1
    assert _messages(portal)[0].problem == change
    assert not sent.recent


def test_a_moved_visit_brings_one_reminder_with_the_new_time(portal: Portal, sent) -> None:
    person = portal.enter()
    hour = datetime.now(SP).hour
    _want(person, by_email=True, quiet_start=hour, quiet_end=(hour + 2) % 24)
    record = portal.clinic.book(9).json()
    for reminder in portal.db.scalars(select(ClinicReminderModel)):
        reminder.due_at = datetime.now(UTC) - timedelta(minutes=1)
    portal.db.commit()
    assert _dispatch(portal) == {"postponed": 1}
    moved = portal.clinic.client.post(
        f"/api/clinic/appointments/{record['id']}/reschedule",
        headers=portal.clinic.headers["reception"],
        json={
            "expected_version": record["version"],
            "starts_at": portal.clinic.at(11),
            "reason_code": "clinic_unavailable",
        },
    )
    assert moved.status_code == 200, moved.text
    _want(person, by_email=True)
    _due(portal)
    _dispatch(portal)
    reminders = [message.text for message in sent.recent if message.text.startswith("Lembrete")]
    assert len(reminders) == 1 and "11:00" in reminders[0]


def test_nobody_is_told_of_what_was_withdrawn(portal: Portal, sent) -> None:
    _want(portal.enter(), by_email=True)
    _start_a_visit(portal.clinic, portal.db, 9)
    headers = portal.clinic.headers["doctor"]
    body = {"patient_id": portal.clinic.ids["patient"], "title": "Preparo", "text": "Jejum"}
    client = portal.clinic.client
    share = client.post("/api/portal-admin/shares", headers=headers, json=body).json()["id"]
    assert (
        client.delete(f"/api/portal-admin/shares/{share}", headers=headers).status_code == 204
    )
    assert _dispatch(portal) == {} and not sent.recent


def test_without_the_portal_nothing_points_to_it(portal: Portal, sent) -> None:
    _want(portal.enter(), by_email=True)
    _cancelled_by_the_clinic(portal, 9)
    clinic_row = portal.db.get_one(InstitutionModel, "demo")
    clinic_row.module_overrides = {"portal": False}
    portal.db.commit()
    assert _dispatch(portal) == {} and not sent.recent
    _cancelled_by_the_clinic(portal, 10)
    assert len(_messages(portal)) == 1
    portal.db.get_one(InstitutionModel, "demo").module_overrides = {}
    portal.db.commit()
    assert _dispatch(portal) == {"sent": 1}


def test_only_who_the_release_reaches_is_told(portal: Portal) -> None:
    own = portal.enter()
    other = portal.enter(**portal.for_another(scopes=["appointments"]))
    third = portal.enter(**portal.for_another(email="bia@portal.test"))
    for person in (own, other, third):
        _want(person, by_email=True)
    body = {"patient_id": portal.clinic.ids["patient"], "title": "Preparo", "text": "Jejum"}
    headers = portal.clinic.headers["doctor"]
    _start_a_visit(portal.clinic, portal.db, 9)
    for shared, told in ((False, 1), (True, 1 + 2)):
        answer = portal.clinic.client.post(
            "/api/portal-admin/shares",
            headers=headers,
            json=body | {"with_representatives": shared},
        )
        assert answer.status_code == 201, answer.text
        assert len(_messages(portal)) == told
    assert {item.kind for item in _messages(portal)} == {"content_released"}


# Falha e repetição -------------------------------------------------------------------------------


def test_an_unavailable_channel_is_tried_again_and_then_waits_for_someone(
    portal: Portal, sent
) -> None:
    person = portal.enter(email="ana+fora-do-ar@portal.test")
    _want(person, by_email=True)
    _cancelled_by_the_clinic(portal, 9)
    for attempt in range(1, MAX_ATTEMPTS):
        _due(portal)
        before = datetime.now(UTC)
        assert _dispatch(portal) == {"postponed": 1}
        message = _messages(portal)[0]
        assert message.attempts == attempt
        assert message.due_at.replace(tzinfo=UTC) > before + timedelta(seconds=50)
        assert _dispatch(portal) == {}, "não tenta antes da hora"
    _due(portal)
    assert _dispatch(portal) == {"failed": 1}
    message = _messages(portal)[0]
    assert (message.status, message.problem) == ("dead", "channel_unavailable")

    portal.db.get_one(PortalAccountModel, message.account_id).email = "ana@portal.test"
    portal.db.commit()
    retry = f"/api/portal-admin/messages/{message.id}/retry"
    headers = portal.clinic.headers
    assert portal.clinic.client.post(retry, headers=headers["doctor"]).status_code == 403
    assert portal.clinic.client.post(retry, headers=headers["reception"]).status_code == 204
    assert portal.clinic.client.post(retry, headers=headers["reception"]).status_code == 404
    assert _dispatch(portal) == {"sent": 1}
    assert len(sent.recent) == 1


def test_an_address_that_does_not_exist_stops_every_message(portal: Portal) -> None:
    person = portal.enter()
    _want(person, by_sms=True, phone="+5511999990002")
    _cancelled_by_the_clinic(portal, 9)
    assert _dispatch(portal) == {"failed": 1}
    (message,) = _messages(portal)
    assert message.problem == "invalid_address"
    refused = portal.clinic.client.post(
        f"/api/portal-admin/messages/{message.id}/retry",
        headers=portal.clinic.headers["reception"],
    )
    assert refused.json()["detail"]["code"] == "address_must_change"
    assert person.get("/api/portal/account/preferences").json()["phone_failed_at"]
    _cancelled_by_the_clinic(portal, 10)
    assert len(_messages(portal)) == 1
    # Trocar o telefone abre o canal de novo.
    assert _want(person, by_sms=True, phone="+5511999990003")["phone_failed_at"] is None
    _cancelled_by_the_clinic(portal, 11)
    assert _dispatch(portal) == {"sent": 1}


def test_an_old_message_is_not_delivered_late(portal: Portal, sent) -> None:
    person = portal.enter()
    _want(person, by_email=True)
    _cancelled_by_the_clinic(portal, 9)
    _messages(portal)[0].expires_at = datetime.now(UTC) - timedelta(seconds=1)
    portal.db.commit()
    assert _dispatch(portal) == {"cancelled": 1}
    assert not sent.recent


def test_phone_channels_need_an_international_number(portal: Portal) -> None:
    person = portal.enter()
    _want(person, by_sms=True, expect=422)
    for phone in ("11999990000", "+0511999990000", "+55 11 99999", "+5511999990000;"):
        _want(person, by_sms=True, phone=phone, expect=422)
    _want(person, by_email=True, timezone="Marte/Base", expect=422)


def test_the_command_covers_every_open_clinic(portal: Portal) -> None:
    _want(portal.enter(), by_email=True)
    _cancelled_by_the_clinic(portal, 9)
    portal.db.get_one(InstitutionModel, "demo").status = "suspended"
    portal.db.commit()
    assert "demo" not in dispatch_all(portal.db)
    portal.db.get_one(InstitutionModel, "demo").status = "active"
    portal.db.commit()
    assert dispatch_all(portal.db)["demo"]["sent"] == 1


# Aviso de entrega --------------------------------------------------------------------------------


@pytest.fixture
def receipts(portal: Portal, monkeypatch):
    monkeypatch.setattr(
        message_outbox, "settings", replace(settings, message_webhook_secret=SECRET)
    )
    references = []
    original = message_channels.SimulatedChannel.send

    def send(self, message):
        references.append(original(self, message))
        return references[-1]

    monkeypatch.setattr(message_channels.SimulatedChannel, "send", send)
    _want(portal.enter(), by_email=True)
    _cancelled_by_the_clinic(portal, 9)
    assert _dispatch(portal) == {"sent": 1}

    def post(
        status: str = "delivered", event: str = "evt-1", *, at: float | None = None,
        secret: str = SECRET, tamper: bool = False, reference: str | None = None,
    ):  # fmt: skip
        content = {
            "event_id": event, "message_ref": reference or references[0], "status": status,
        }  # fmt: skip
        body = json.dumps(content).encode()
        stamp = str(int(at if at is not None else datetime.now(UTC).timestamp()))
        signature = message_outbox.receipt_signature(secret, stamp, body)
        return TestClient(app).post(
            "/api/messages/receipts",
            content=body.replace(b"delivered", b"failed   ") if tamper else body,
            headers={"X-Message-Timestamp": stamp, "X-Message-Signature": signature},
        )

    return post


def test_a_signed_receipt_marks_delivery_once(portal: Portal, receipts) -> None:
    assert receipts().json() == {"recorded": True}
    assert _messages(portal)[0].status == "delivered"
    assert receipts().json() == {"recorded": False}
    # Aviso antigo que chega depois não desfaz a entrega.
    assert receipts("failed", "evt-0").json() == {"recorded": True}
    assert _messages(portal)[0].status == "delivered"
    assert len(portal.db.scalars(select(MessageReceiptModel)).all()) == 2
    assert receipts(event="evt-9", reference="sim-desconhecida").json() == {"recorded": False}


def test_a_receipt_reports_what_was_not_delivered(portal: Portal, receipts) -> None:
    assert receipts("invalid_address").status_code == 202
    message = _messages(portal)[0]
    assert (message.status, message.problem) == ("dead", "invalid_address")
    assert portal.db.scalar(select(PortalPreferenceModel)).email_failed_at is not None


def test_a_late_delivery_wins_over_a_failure(portal: Portal, receipts) -> None:
    receipts("failed")
    assert _messages(portal)[0].status == "dead"
    receipts("delivered", "evt-2")
    assert (_messages(portal)[0].status, _messages(portal)[0].problem) == ("delivered", None)


def test_trying_again_after_a_failed_delivery_really_sends(portal: Portal, receipts, sent) -> None:
    receipts("failed")
    again = portal.clinic.client.post(
        f"/api/portal-admin/messages/{_messages(portal)[0].id}/retry",
        headers=portal.clinic.headers["reception"],
    )
    assert again.status_code == 204
    assert _dispatch(portal) == {"sent": 1}
    # O canal ignora chave repetida: só uma chave nova chega de novo à pessoa.
    assert len({message.key for message in sent.recent}) == len(sent.recent) == 2


def test_only_who_has_the_secret_and_the_right_time_is_heard(
    portal: Portal, receipts, monkeypatch
) -> None:
    now = datetime.now(UTC).timestamp()
    for refused in (
        receipts(secret="outro-segredo-qualquer-de-32-bytes!!"),
        receipts(tamper=True),
        receipts(at=now - 600),
        receipts(at=now + 600),
        TestClient(app).post("/api/messages/receipts", content=b"{}"),
    ):
        assert refused.status_code == 401
    assert receipts("lost").status_code == 422
    large = TestClient(app).post("/api/messages/receipts", content=b"x" * 10_001)
    assert large.status_code == 413
    monkeypatch.setattr(message_outbox, "settings", replace(settings, message_webhook_secret=""))
    assert receipts(secret="").status_code == 401
    assert _messages(portal)[0].status == "sent"


# Senha -------------------------------------------------------------------------------------------


def _forgot(email: str) -> int:
    return (
        TestClient(app)
        .post("/api/portal/password/forgotten", json={"institution_id": "demo", "email": email})
        .status_code
    )


def _login(password: str) -> int:
    body = {"institution_id": "demo", "email": "ana@portal.test", "password": password}
    return TestClient(app).post("/api/portal/login", json=body).status_code


def _reset(token: str, password: str = "outra-senha-boa") -> Any:
    return TestClient(app).post(
        "/api/portal/password/reset", json={"token": token, "new_password": password}
    )


def test_a_forgotten_password_is_replaced_by_a_link_that_works_once(
    portal: Portal, sent
) -> None:
    person = portal.enter()
    # A mesma resposta para quem existe e quem não existe; pedir de novo não enche a caixa.
    assert [_forgot(item) for item in ("ana@portal.test", "ninguem@portal.test")] == [204, 204]
    assert _forgot("ANA@portal.test") == 204
    assert len(_messages(portal)) == 1
    # Sai mesmo sem avisos ligados: foi a própria pessoa quem pediu.
    assert _dispatch(portal) == {"sent": 1}
    link = re.search(r"/portal/demo/senha#(\S{43}) ", sent.recent[0].text)
    assert link, sent.recent[0].text
    everything = " ".join(
        str(item.details) for item in portal.db.scalars(select(AuditEventModel))
    )
    assert link[1] not in everything

    assert _reset(link[1], "curta").status_code == 422
    assert _reset(link[1]).status_code == 204
    assert _reset(link[1]).json()["detail"]["code"] == "reset_invalid"
    assert person.get("/api/portal/me").status_code == 401
    assert (_login(PASSWORD), _login("outra-senha-boa")) == (401, 204)
    assert all(
        item.revoked_at for item in portal.db.scalars(select(PortalSessionModel)).all()[:1]
    )


def test_a_newer_link_and_time_close_the_older_one(portal: Portal) -> None:
    from app.database.message_models import PortalPasswordResetModel

    person = portal.enter()
    link = portal.db.scalar(select(PortalLinkModel)).id
    path = f"/api/portal-admin/links/{link}/password"

    def at_the_desk(who: str = "reception"):
        return portal.clinic.client.post(path, headers=portal.clinic.headers[who])

    assert at_the_desk("doctor").status_code == 403
    first, second = at_the_desk().json()["token"], at_the_desk().json()["token"]
    assert _reset(first).status_code == 404
    pending = portal.db.scalar(
        select(PortalPasswordResetModel).where(PortalPasswordResetModel.used_at.is_(None))
    )
    pending.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    portal.db.commit()
    assert _reset(second).status_code == 404
    assert _reset("a" * 43).status_code == 404
    assert _reset(at_the_desk().json()["token"]).status_code == 204

    # Quem entra depois sabe que a troca saiu do balcão.
    body = {"institution_id": "demo", "email": "ana@portal.test", "password": "outra-senha-boa"}
    assert person.post("/api/portal/login", json=body).status_code == 204
    me = person.get("/api/portal/me").json()
    assert me["password_reset_by_clinic_at"] and me["password_changed_at"]
    changed = {"password": "outra-senha-boa", "new_password": "minha-propria-senha"}
    assert person.post("/api/portal/account/password", json=changed).status_code == 204
    # Trocar de novo não apaga o aviso: poderia ser quem usou o endereço no lugar da pessoa.
    kept = person.get("/api/portal/me").json()["password_reset_by_clinic_at"]
    assert kept == me["password_reset_by_clinic_at"]


def test_changing_the_password_closes_every_link_made_before(portal: Portal, sent) -> None:
    person = portal.enter()
    link = portal.db.scalar(select(PortalLinkModel))
    path = f"/api/portal-admin/links/{link.id}/password"
    headers = portal.clinic.headers["reception"]
    token = portal.clinic.client.post(path, headers=headers).json()["token"]
    assert _forgot("ana@portal.test") == 204
    changed = {"password": PASSWORD, "new_password": "minha-propria-senha"}
    assert person.post("/api/portal/account/password", json=changed).status_code == 204
    assert _reset(token).status_code == 404
    assert _dispatch(portal) == {} and not sent.recent
    # Acesso vencido não ganha senha nova.
    portal.db.refresh(link)
    link.relation, link.basis = "authorized", "Autorização conferida"
    link.valid_until = datetime.now(UTC) - timedelta(days=1)
    portal.db.commit()
    assert portal.clinic.client.post(path, headers=headers).status_code == 404


# Agenda do telefone ------------------------------------------------------------------------------


def test_the_calendar_file_is_neutral_and_well_formed(portal: Portal) -> None:
    person = portal.enter()
    record = portal.clinic.book(9).json()
    answer = person.get(f"/api/portal/appointments/{record['id']}/calendar")
    assert answer.headers["content-type"].startswith("text/calendar")
    lines = answer.text.split("\r\n")
    assert (lines[0], lines[-2]) == ("BEGIN:VCALENDAR", "END:VCALENDAR")
    start = datetime.combine(portal.clinic.day, datetime.min.time(), SP).replace(hour=9)
    assert f"DTSTART:{start.astimezone(UTC):%Y%m%dT%H%M%SZ}" in lines
    assert "SUMMARY:Compromisso" in lines and "Consulta" not in answer.text

    headers = portal.clinic.headers["admin"]
    changed = {"cancel_notice_hours": 24, "sender_name": "Casa; Azul, 2\nX:1"}
    path = "/api/portal-admin/settings"
    assert portal.clinic.client.put(path, headers=headers, json=changed).status_code == 200
    text = person.get(f"/api/portal/appointments/{record['id']}/calendar").text
    assert "SUMMARY:Casa\\; Azul\\, 2 X:1\r\n" in text
    other = portal.clinic.book(10, patient_id=portal.clinic.ids["second_patient"]).json()
    assert person.get(f"/api/portal/appointments/{other['id']}/calendar").status_code == 404
