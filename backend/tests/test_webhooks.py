"""Avisos a outros sistemas: quem configura, o que entra na fila, a assinatura e a entrega."""

from __future__ import annotations

import base64
import hashlib
import hmac
import importlib.util
import json
import os
import socket
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_clinic_operations import clinic  # noqa: F401  (fixture)
from test_connections import Outside, outside  # noqa: F401  (fixture)

from app.api.routes import connections as connection_routes
from app.cli.webhooks import send_all
from app.database.connection_models import ApiConnectionModel
from app.database.models import (
    AuditEventModel,
    BreakGlassAccessModel,
    CareTeamMembershipModel,
    ClinicalImportBatchModel,
    PatientAccessGrantModel,
    PatientModel,
    UserModel,
)
from app.database.webhook_models import WebhookDeliveryModel, WebhookModel
from app.domain.webhook import BACKOFF, sign
from app.services import webhook_service

EVENTS = ["patient.changed", "import.reviewed"]


@dataclass
class Receiver:
    """O outro lado: guarda o que chegou e responde o que o teste mandar."""

    url: str = ""
    answer: int = 204
    received: list[tuple[dict[str, str], bytes]] = field(default_factory=list)

    def bodies(self) -> list[dict[str, Any]]:
        return [json.loads(body) for _, body in self.received]


@pytest.fixture
def receiver() -> Iterator[Receiver]:
    found = Receiver()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            found.received.append(({k.lower(): v for k, v in self.headers.items()}, body))
            self.send_response(found.answer)
            if found.answer == 302:
                self.send_header("Location", found.url + "/outro")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_: Any) -> None:
            """Sem barulho na saída dos testes."""

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    found.url = f"http://127.0.0.1:{server.server_port}/avisos"
    yield found
    server.shutdown()
    server.server_close()


@pytest.fixture(autouse=True)
def allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    changed = replace(
        webhook_service.settings, webhook_hosts=frozenset({"127.0.0.1", "ehr.example.org"})
    )
    for module in (webhook_service, connection_routes):
        monkeypatch.setattr(module, "settings", changed)
    monkeypatch.setattr("app.cli.webhooks.settings", changed)


@dataclass
class Notices:
    outside: Outside
    receiver: Receiver
    secret: str = ""

    def call(self, method: str, path: str = "", who: str = "admin", **extra: Any):
        clinic_ = self.outside.clinic
        return clinic_.client.request(
            method,
            f"/api/connections/{self.outside.id}/webhook{path}",
            headers=clinic_.headers[who],
            **extra,
        )

    def save(self, who: str = "admin", **extra: Any):
        return self.call(
            "PUT", who=who, json={"url": self.receiver.url, "events": ["patient.changed"]} | extra
        )

    def change_patient(self, patient_id: int = 0, **values: Any) -> None:
        clinic_, patient_id = self.outside.clinic, patient_id or self.outside.patient
        url = f"/api/patients/{patient_id}"
        now = clinic_.client.get(url, headers=clinic_.headers["doctor"]).json()
        answer = clinic_.client.put(url, headers=clinic_.headers["doctor"], json=now | values)
        assert answer.status_code == 200, answer.text

    def send(self) -> dict[str, int]:
        self.outside.db.expire_all()
        return send_all(self.outside.db).get("demo", {})

    def queue(self) -> list[WebhookDeliveryModel]:
        self.outside.db.expire_all()
        return list(
            self.outside.db.scalars(select(WebhookDeliveryModel).order_by(WebhookDeliveryModel.id))
        )

    def hurry(self) -> None:
        """Faz chegar a hora da próxima tentativa."""

        for item in self.queue():
            item.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        self.outside.db.commit()


@pytest.fixture
def notices(outside: Outside, receiver: Receiver) -> Notices:  # noqa: F811
    outside.open()
    found = Notices(outside, receiver)
    saved = found.save()
    assert saved.status_code == 200, saved.text
    found.secret = saved.json()["secret"]
    return found


# Configurar -------------------------------------------------------------------------------


def test_only_the_administration_chooses_where_notices_go(
    outside: Outside,  # noqa: F811
    receiver: Receiver,
) -> None:
    outside.open()
    found = Notices(outside, receiver)
    assert found.save(who="doctor").status_code == 403
    assert found.save().status_code == 200
    for method, path in [
        ("DELETE", ""), ("POST", "/resume"), ("POST", "/test"), ("GET", "/deliveries"),
    ]:  # fmt: skip
        assert found.call(method, path, who="doctor").status_code == 403, path
    listed = outside.clinic.client.get(
        "/api/connections/webhooks", headers=outside.clinic.headers["doctor"]
    )
    assert listed.status_code == 403


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("https://outro.example.org/avisos", "address_not_allowed"),
        ("https://ehr.example.org.evil.test/avisos", "address_not_allowed"),
        ("http://ehr.example.org/avisos", "address_invalid"),
        ("https://ehr.example.org:8443/avisos", "address_invalid"),
        ("https://user:senha@ehr.example.org/avisos", "address_invalid"),
        ("https://ehr.example.org/avisos?token=1", "address_invalid"),
        ("https://ehr.example.org/avisos#x", "address_invalid"),
        ("https://[ehr.example.org/avisos", "address_invalid"),
        ("ftp://ehr.example.org/avisos", "address_invalid"),
        ("https://ehr.example.org/notificações", "address_invalid"),
        ("https://ehr.example.org/meus avisos", "address_invalid"),
    ],
)
def test_the_address_must_be_one_the_operator_allowed(
    notices: Notices, url: str, code: str
) -> None:
    refused = notices.save(url=url)
    assert (refused.status_code, refused.json()["detail"]["code"]) == (422, code)
    assert notices.save(url="https://EHR.example.org/avisos").status_code == 200


def test_a_connection_is_only_told_about_what_it_can_read(
    outside: Outside,  # noqa: F811
    receiver: Receiver,
) -> None:
    outside.open(scopes=["cds/order-sign"])
    refused = Notices(outside, receiver).save()
    assert (refused.status_code, refused.json()["detail"]["code"]) == (
        409, "event_above_connection",
    )  # fmt: skip


def test_the_secret_is_shown_once_and_kept_sealed(notices: Notices) -> None:
    kept = notices.outside.db.scalars(select(WebhookModel)).one()
    assert notices.secret not in kept.secret_encrypted
    listed = notices.outside.clinic.client.get(
        "/api/connections/webhooks", headers=notices.outside.clinic.headers["admin"]
    )
    assert listed.json()["hosts"] == ["127.0.0.1", "ehr.example.org"]
    assert notices.secret not in listed.text
    trail = notices.outside.db.scalars(select(AuditEventModel)).all()
    assert all(notices.secret not in str(event.details) for event in trail)
    again = notices.save()
    assert again.headers["cache-control"] == "no-store"
    assert again.json()["secret"] != notices.secret


def test_an_ended_connection_gets_no_address(notices: Notices) -> None:
    db = notices.outside.db
    db.get(ApiConnectionModel, notices.outside.id).revoked_at = datetime.now(UTC)
    db.commit()
    refused = notices.save()
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "not_active")


def test_another_organization_does_not_reach_this_one(notices: Notices) -> None:
    db = notices.outside.db
    db.get(WebhookModel, 1).institution_id = "outra"
    db.get(ApiConnectionModel, notices.outside.id).institution_id = "outra"
    db.commit()
    assert notices.save(url=notices.receiver.url + "/outro").status_code == 404
    assert notices.call("GET", "/deliveries").status_code == 404
    assert notices.call("DELETE").status_code == 404
    clinic_ = notices.outside.clinic
    listed = clinic_.client.get("/api/connections/webhooks", headers=clinic_.headers["admin"])
    assert listed.json()["webhooks"] == []
    db.expire_all()
    assert db.get(WebhookModel, 1).url == notices.receiver.url


# Fila -------------------------------------------------------------------------------------


def test_what_the_connection_can_read_enters_the_queue(notices: Notices) -> None:
    notices.change_patient(allergies=["Penicilina", "Dipirona"])
    (item,) = notices.queue()
    assert (item.event, item.subject) == ("patient.changed", f"Patient/{notices.outside.patient}")
    # Quem recebe não lê telefone. Não há o que reler.
    notices.change_patient(phone="+34600000000")
    assert len(notices.queue()) == 1
    created = notices.outside.new_patient(name="Outra Pessoa")
    assert notices.queue()[-1].subject == f"Patient/{created}"


def test_a_change_that_did_not_happen_leaves_no_notice(notices: Notices) -> None:
    db = notices.outside.db
    db.get(PatientModel, notices.outside.patient).name = "Nome Que Nao Ficou"
    db.flush()
    assert len(db.scalars(select(WebhookDeliveryModel)).all()) == 1
    db.rollback()
    assert notices.queue() == []


def test_the_sender_of_a_batch_learns_it_was_reviewed(notices: Notices) -> None:
    db = notices.outside.db
    connection = db.get(ApiConnectionModel, notices.outside.id)
    connection.scopes = [*connection.scopes, "import/Bundle.c"]
    db.commit()
    assert notices.save(events=EVENTS).status_code == 200
    mine, other, by_hand = (
        ClinicalImportBatchModel(
            institution_id="demo", source_system="x", source_type="fhir_bundle",
            status="pending_review", idempotency_key=key,
        )
        for key in (f"connection:{connection.id}:envio-1", "connection:999:envio-1", None)
    )  # fmt: skip
    db.add_all([mine, other, by_hand])
    db.commit()
    assert notices.queue() == []
    for batch in (mine, other, by_hand):
        batch.status = "accepted"
    db.commit()
    assert [item.subject for item in notices.queue()] == [f"import/{mine.id}"]
    # Quem pediu a conexão já não revisa envios.
    connection.user.capabilities = ["patient.read"]
    db.commit()
    assert notices.send() == {"dropped": 1}
    assert notices.queue()[0].problem == "no_access"


def test_what_nobody_asked_for_does_not_enter_the_queue(notices: Notices) -> None:
    db = notices.outside.db
    db.scalar(select(WebhookModel)).events = ["import.reviewed"]
    db.commit()
    notices.change_patient(allergies=["Dipirona"])
    assert notices.queue() == []


# Entrega ----------------------------------------------------------------------------------


def test_the_notice_is_signed_and_carries_no_patient_data(notices: Notices) -> None:
    notices.change_patient(allergies=["Penicilina", "Dipirona"])
    assert notices.send() == {"sent": 1}
    ((headers, body),) = notices.receiver.received
    key = base64.b64decode(notices.secret.removeprefix("whsec_"))
    signed = f"{headers['webhook-id']}.{headers['webhook-timestamp']}.".encode() + body
    expected = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    assert headers["webhook-signature"] == f"v1,{expected}"
    assert abs(int(headers["webhook-timestamp"]) - datetime.now(UTC).timestamp()) < 30
    assert headers["content-type"] == "application/json"
    sent = json.loads(body)
    assert sent.pop("timestamp")
    assert sent == {
        "type": "patient.changed", "data": {"reference": f"Patient/{notices.outside.patient}"},
    }  # fmt: skip
    # O caminho completo: com a referência na mão, o outro sistema lê pela conexão.
    assert notices.outside.get(sent["data"]["reference"]).status_code == 200
    assert notices.send() == {}


def test_many_changes_become_one_notice(notices: Notices) -> None:
    for allergy in ("Dipirona", "Latex", "Iodo"):
        notices.change_patient(allergies=[allergy])
    assert notices.send() == {"dropped": 2, "sent": 1}
    assert [item.problem for item in notices.queue()] == ["repeated", "repeated", None]


def test_the_same_notice_keeps_its_number_when_repeated(notices: Notices) -> None:
    notices.change_patient(allergies=["Dipirona"])
    notices.receiver.answer = 503
    assert notices.send() == {"pending": 1}
    # Ainda não é hora: não insiste.
    assert notices.send() == {}
    (item,) = notices.queue()
    assert (item.attempts, item.response_code, item.problem) == (1, 503, "refused")
    notices.hurry()
    notices.receiver.answer = 200
    assert notices.send() == {"sent": 1}
    first, second = (headers for headers, _ in notices.receiver.received)
    assert first["webhook-id"] == second["webhook-id"]
    assert notices.queue()[0].problem is None


@pytest.mark.parametrize("answer", [302, 400, 500])
def test_only_success_counts_as_delivered(notices: Notices, answer: int) -> None:
    notices.receiver.answer = answer
    notices.change_patient(allergies=["Dipirona"])
    assert notices.send() == {"pending": 1}
    assert len(notices.receiver.received) == 1


def test_giving_up_pauses_and_keeps_the_rest_waiting(notices: Notices) -> None:
    notices.receiver.answer = 500
    notices.change_patient(allergies=["Dipirona"])
    for _ in BACKOFF:
        assert notices.send() == {"pending": 1}
        notices.hurry()
    assert notices.send() == {"failed": 1}
    notices.change_patient(allergies=["Latex"])
    assert notices.send() == {}
    listed = notices.outside.clinic.client.get(
        "/api/connections/webhooks", headers=notices.outside.clinic.headers["admin"]
    ).json()["webhooks"]
    assert listed[0]["paused_at"]
    notices.receiver.answer = 204
    assert notices.call("POST", "/resume").json()["paused_at"] is None
    # O que falhou volta, e o aviso mais novo sobre o mesmo paciente ocupa o lugar dele.
    assert notices.send() == {"dropped": 1, "sent": 1}
    actions = set(notices.outside.db.scalars(select(AuditEventModel.action)))
    assert {"webhook.saved", "webhook.paused", "webhook.resumed"} <= actions


def test_gone_means_stop_at_once(notices: Notices) -> None:
    notices.receiver.answer = 410
    notices.change_patient(allergies=["Dipirona"])
    assert notices.send() == {"failed": 1}


@pytest.mark.parametrize(
    ("ends", "problem"),
    [
        ("connection", "connection_ended"),
        ("approval", "not_approved"),
        ("person", "connection_ended"),
        ("choice", "not_chosen"),
        ("capability", "no_access"),
        ("patient", "no_access"),
        ("scope", "no_access"),
        ("module", "no_access"),
        ("emergency", "no_access"),
        ("age", "too_old"),
    ],
)
def test_losing_access_ends_the_notice_too(notices: Notices, ends: str, problem: str) -> None:
    notices.change_patient(allergies=["Dipirona"])
    db, now = notices.outside.db, datetime.now(UTC)
    connection = db.get(ApiConnectionModel, notices.outside.id)
    if ends == "connection":
        connection.revoked_at = now
    elif ends == "approval":
        connection.approved_at = None
    elif ends == "choice":
        db.scalar(select(WebhookModel)).events = ["import.reviewed"]
    elif ends == "person":
        connection.user.is_active = False
    elif ends == "capability":
        connection.user.capabilities = ["prescription.check"]
    elif ends == "scope":
        connection.scopes = ["cds/order-sign"]
    elif ends == "module":
        connection.user.institution.module_overrides = {"records": False}
    elif ends == "age":
        notices.queue()[0].created_at = now - timedelta(days=8)
    else:
        for model in (CareTeamMembershipModel, PatientAccessGrantModel):
            for record in db.scalars(
                select(model).where(model.patient_id == notices.outside.patient)
            ):
                record.revoked_at = now
        if ends == "emergency":
            # A pessoa ainda vê o paciente por alguns minutos. O outro sistema, não.
            db.add(
                BreakGlassAccessModel(
                    institution_id="demo", user_id=connection.user_id,
                    patient_id=notices.outside.patient, capability="patient.read",
                    purpose="treatment", reason="Urgência fictícia", status="active",
                    started_at=now - timedelta(minutes=1), expires_at=now + timedelta(minutes=15),
                    idempotency_key="urgencia-ficticia",
                )
            )  # fmt: skip
    db.commit()
    assert notices.send() == {"dropped": 1}
    assert (notices.queue()[0].problem, notices.receiver.received) == (problem, [])


def test_the_operator_closes_the_way_out(
    notices: Notices, monkeypatch: pytest.MonkeyPatch
) -> None:
    notices.change_patient(allergies=["Dipirona"])
    only_other = replace(webhook_service.settings, webhook_hosts=frozenset({"ehr.example.org"}))
    monkeypatch.setattr(webhook_service, "settings", only_other)
    assert notices.send() == {"pending": 1}
    assert notices.queue()[0].problem == "address_not_allowed"
    nobody = replace(only_other, webhook_hosts=frozenset())
    monkeypatch.setattr("app.cli.webhooks.settings", nobody)
    notices.hurry()
    assert notices.send() == {}
    assert notices.receiver.received == []


def test_a_new_address_does_not_get_what_was_for_the_old_one(
    notices: Notices, receiver: Receiver
) -> None:
    notices.change_patient(allergies=["Dipirona"])
    assert notices.save(url=receiver.url + "/novo").status_code == 200
    assert notices.queue()[0].problem == "address_changed"
    assert notices.send() == {}


def test_a_try_goes_through_the_same_path(notices: Notices) -> None:
    assert notices.call("POST", "/test").json()["status"] == "pending"
    assert notices.send() == {"sent": 1}
    assert notices.receiver.bodies()[0]["type"] == "connection.test"
    (shown,) = notices.call("GET", "/deliveries").json()
    assert (shown["status"], shown["response_code"]) == ("sent", 204)
    assert shown["next_attempt_at"] is None


# Quem recebe pode responder qualquer coisa -----------------------------------------------


@pytest.fixture
def raw() -> Iterator[Callable[[bytes | Callable[[socket.socket], None]], tuple[str, list[bytes]]]]:
    """Um outro lado que responde bytes crus, para o que um servidor comum não deixa escrever."""

    opened: list[socket.socket] = []

    def start(reply: bytes | Callable[[socket.socket], None]) -> tuple[str, list[bytes]]:
        listener = socket.create_server(("127.0.0.1", 0))
        opened.append(listener)
        seen: list[bytes] = []

        def serve() -> None:
            while True:
                try:
                    caller, _ = listener.accept()
                except OSError:
                    return
                with caller:
                    asked = b""
                    while not asked.endswith(b"}}"):
                        asked += caller.recv(65536)
                    seen.append(asked)
                    try:
                        caller.sendall(reply) if isinstance(reply, bytes) else reply(caller)
                    except OSError:
                        pass

        threading.Thread(target=serve, daemon=True).start()
        return f"http://127.0.0.1:{listener.getsockname()[1]}", seen

    yield start
    for listener in opened:
        listener.close()


@pytest.mark.parametrize(
    ("reply", "result", "problem"),
    [
        ("HTTP/1.1 200 OK\r\nX-Aviso: Não lido\r\nContent-Length: 0\r\n\r\n", "sent", None),
        ("HTTP/1.1 200 OK\r\nContent-Length: abc\r\n\r\n", "sent", None),
        ("HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nContent-Length: 2\r\n\r\nok", "sent", None),
        ("bom dia\r\n\r\n", "pending", "unreachable"),
    ],
)
def test_a_strange_answer_never_stops_the_queue(
    notices: Notices, raw: Any, reply: str, result: str, problem: str | None
) -> None:
    address, seen = raw(reply.encode("latin-1"))
    assert notices.save(url=address + "/avisos").status_code == 200
    notices.call("POST", "/test")
    assert notices.send() == {result: 1}
    assert notices.send() == {}
    (item,) = notices.queue()
    assert (item.attempts, item.problem, len(seen)) == (1, problem, 1)


def test_what_nobody_foresaw_counts_as_a_failure(
    notices: Notices, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_: object) -> None:
        raise RuntimeError("imprevisto")

    monkeypatch.setattr("app.cli.webhooks.post", broken)
    notices.call("POST", "/test")
    assert notices.send() == {"pending": 1}
    assert (notices.queue()[0].attempts, notices.send()) == (1, {})


def test_a_slow_answer_is_cut_and_the_others_do_not_wait(
    notices: Notices, raw: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Um byte de cada vez reiniciaria o prazo do socket para sempre."""

    def drip(caller: socket.socket) -> None:
        for letter in b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n":
            caller.sendall(bytes([letter]))
            time.sleep(0.3)

    monkeypatch.setattr(webhook_service, "TIMEOUT_SECONDS", 1)
    address, seen = raw(drip)
    notices.save(url=address + "/avisos")
    first = notices.outside.id
    notices.outside.open()
    assert notices.save().status_code == 200
    for connection in (first, first, notices.outside.id):
        notices.outside.id = connection
        notices.call("POST", "/test")
    started = time.monotonic()
    assert notices.send() == {"pending": 1, "sent": 1}
    assert time.monotonic() - started < 5
    # O segundo aviso ao mesmo destino espera a próxima rodada.
    assert len(seen) == 1
    assert [item.problem for item in notices.queue()] == ["timeout", None, None]


def test_no_transaction_stays_open_while_the_other_side_thinks(
    notices: Notices, raw: Any
) -> None:
    states: list[bool] = []

    def watch(caller: socket.socket) -> None:
        states.append(notices.outside.db.in_transaction())
        caller.sendall(b"HTTP/1.1 204 No Content\r\n\r\n")

    notices.save(url=raw(watch)[0] + "/avisos")
    notices.call("POST", "/test")
    notices.outside.db.commit()
    assert notices.send() == {"sent": 1}
    assert states == [False]


def test_the_address_is_used_as_written(notices: Notices, raw: Any) -> None:
    address, seen = raw(b"HTTP/1.1 204 No Content\r\n\r\n")
    notices.save(url=address + "/avisos/")
    notices.call("POST", "/test")
    assert notices.send() == {"sent": 1}
    assert seen[0].startswith(b"POST /avisos/ HTTP/1.1\r\n")


def test_a_name_that_does_not_answer_is_not_a_forbidden_address(
    notices: Notices, monkeypatch: pytest.MonkeyPatch
) -> None:
    def nobody(*_: Any, **__: Any) -> None:
        raise socket.gaierror("temporary failure in name resolution")

    assert notices.save(url="https://ehr.example.org/avisos").status_code == 200
    notices.call("POST", "/test")
    monkeypatch.setattr("app.services.safe_url.socket.getaddrinfo", nobody)
    assert notices.send() == {"pending": 1}
    assert notices.queue()[0].problem == "unreachable"


def test_resuming_sends_again_what_had_failed(notices: Notices) -> None:
    notices.receiver.answer = 410
    notices.change_patient(allergies=["Dipirona"])
    assert notices.send() == {"failed": 1}
    notices.receiver.answer = 204
    notices.call("POST", "/resume")
    assert notices.send() == {"sent": 1}
    assert notices.queue()[0].finished_at is not None


def test_the_same_address_keeps_the_same_secret(
    notices: Notices, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = notices.outside.db.scalar(select(WebhookModel.secret_encrypted))
    assert notices.save().json()["secret"] is None
    notices.outside.db.expire_all()
    assert notices.outside.db.scalar(select(WebhookModel.secret_encrypted)) == kept
    assert notices.save(url=notices.receiver.url + "/novo").json()["secret"].startswith("whsec_")
    # Com a chave da instalação trocada, o guardado não se lê mais, e salvar resolve.
    notices.outside.db.scalar(select(WebhookModel)).secret_encrypted = "ilegível"
    notices.outside.db.commit()
    assert notices.save(url=notices.receiver.url + "/novo").json()["secret"].startswith("whsec_")


def test_history_ends_and_an_ended_connection_stops_adding_to_it(notices: Notices) -> None:
    notices.change_patient(allergies=["Dipirona"])
    notices.queue()[0].created_at = datetime.now(UTC) - timedelta(days=31)
    notices.outside.db.commit()
    assert notices.send() == {}
    assert notices.queue() == []
    notices.outside.db.get(ApiConnectionModel, notices.outside.id).revoked_at = datetime.now(UTC)
    notices.outside.db.commit()
    notices.change_patient(allergies=["Latex"])
    assert notices.queue() == []


def test_a_key_that_looks_like_a_connection_is_refused_and_never_breaks_a_review(
    notices: Notices,
) -> None:
    clinic_, db = notices.outside.clinic, notices.outside.db
    doctor = db.get(UserModel, clinic_.ids["doctor"])
    doctor.capabilities = [*doctor.capabilities, "reconciliation.review"]
    db.commit()
    answer = clinic_.client.post(
        "/api/integrations/fhir/import-bundle",
        headers=clinic_.headers["doctor"],
        json={
            "source_system": "manual", "consent_confirmed": True, "authorized_by": "Ana Exemplo",
            "purpose": "Teste com dados fictícios", "idempotency_key": "connection:1:12345",
            "bundle": {"resourceType": "Bundle", "type": "collection", "entry": []},
        },
    )  # fmt: skip
    assert answer.status_code == 422
    assert "idempotency_key" in answer.text
    # Um lote antigo pode ter uma chave assim.
    batch = ClinicalImportBatchModel(
        institution_id="demo", source_system="x", source_type="fhir_bundle",
        status="pending_review", idempotency_key="connection:abc:12345",
    )  # fmt: skip
    db.add(batch)
    db.commit()
    batch.status = "rejected"
    db.commit()
    assert notices.queue() == []


@pytest.mark.skipif(
    not os.getenv("PRESCRIPTA_TEST_DATABASE_URL", "").startswith("postgresql"),
    reason="O SQLite deixa gravar um de cada vez.",
)
@pytest.mark.parametrize("first", ["remove", "patient"])
def test_removing_notices_never_costs_a_patient_change(notices: Notices, first: str) -> None:
    """Os dois ao mesmo tempo: o segundo espera o primeiro, e nenhum falha."""

    failures: list[Exception] = []

    def patient(db: Session) -> None:
        db.get(PatientModel, notices.outside.patient).allergies = ["Dipirona"]
        db.flush()

    def remove(db: Session) -> None:
        admin = db.get(UserModel, notices.outside.clinic.ids["admin"])
        webhook_service.WebhookService(db, admin).remove(notices.outside.id)

    def second(db: Session) -> None:
        try:
            (patient if first == "remove" else remove)(db)
            db.commit()
        except Exception as error:
            failures.append(error)

    bind = notices.outside.db.get_bind()
    with Session(bind) as one, Session(bind) as other:
        for db in (one, other):
            db.info.update(notices.outside.db.info)
        (remove if first == "remove" else patient)(one)
        waiting = threading.Thread(target=second, args=(other,))
        waiting.start()
        waiting.join(0.5)
        one.commit()
        waiting.join(10)
        assert not waiting.is_alive()
    assert failures == []
    assert notices.queue() == []
    assert notices.outside.db.get(PatientModel, notices.outside.patient).allergies == ["Dipirona"]


def test_removing_takes_the_queue_along(notices: Notices, db_session: Session) -> None:
    notices.change_patient(allergies=["Dipirona"])
    assert notices.call("DELETE").status_code == 204
    assert notices.queue() == []
    assert notices.call("GET", "/deliveries").status_code == 404


def _example() -> Any:
    """`scripts/webhook_receiver.py` é documentação que roda: se a assinatura mudar, isto quebra."""

    path = Path(__file__).parents[2] / "scripts" / "webhook_receiver.py"
    spec = importlib.util.spec_from_file_location("webhook_receiver", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_published_receiver_accepts_a_real_notice_once(
    notices: Notices, capsys: pytest.CaptureFixture[str]
) -> None:
    server = _example().serve(notices.secret, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    notices.receiver.url = f"http://127.0.0.1:{server.server_port}/avisos"
    try:
        # O endereço novo troca o segredo, e o exemplo ainda tem o antigo.
        fresh = notices.save().json()["secret"]
        notices.change_patient(name="Ana Ficticia Um")
        assert notices.send() == {"pending": 1}
        server.secret = fresh
        notices.hurry()
        assert notices.send() == {"sent": 1}
        # Uma confirmação perdida faz o mesmo aviso chegar de novo.
        (row,) = notices.queue()
        row.status = "pending"
        notices.outside.db.commit()
        notices.hurry()
        assert notices.send() == {"sent": 1}
    finally:
        server.shutdown()
        server.server_close()
    said = capsys.readouterr().out
    assert said.count(f"Patient/{notices.outside.patient}") == 1
    assert "repetido" in said


@pytest.mark.parametrize(
    ("change", "fits"),
    [
        ({}, True),
        ({"webhook-id": "msg_outro"}, False),
        ({"webhook-timestamp": "1000"}, False),
        ({"webhook-signature": ""}, False),
        # Durante a troca de segredo, quem envia pode mandar duas assinaturas.
        ({"webhook-signature": "v1,AAAA {signature}"}, True),
        ({"webhook-signature": "v2,{signature}"}, False),
        ({"webhook-timestamp": "ontem"}, False),
    ],
)
def test_the_published_receiver_checks_what_it_gets(change: dict[str, str], fits: bool) -> None:
    secret, body, now = webhook_service.new_secret(), b'{"type":"patient.changed"}', 1_800_000_000
    signature = sign(secret, "msg_1", now, body)
    headers = {
        "webhook-id": "msg_1",
        "webhook-timestamp": str(now),
        "webhook-signature": signature,
    } | {name: value.format(signature=signature) for name, value in change.items()}
    verify = _example().verify
    assert verify(secret, headers, body, now + 60) is fits
    assert verify(secret, headers, body + b" ", now + 60) is False
    assert verify(secret, headers, body, now + 301) is False
