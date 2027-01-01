"""Avisos a outros sistemas: quem configura, o que entra na fila, a assinatura e a entrega."""

from __future__ import annotations

import base64
import hashlib
import hmac
import importlib.util
import json
import threading
from collections.abc import Iterator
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
    CareTeamMembershipModel,
    ClinicalImportBatchModel,
    PatientAccessGrantModel,
    PatientModel,
)
from app.database.webhook_models import WebhookDeliveryModel, WebhookModel
from app.domain.webhook import BACKOFF, retry_after, sign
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
    assert notices.save().status_code == 404
    assert notices.call("GET", "/deliveries").status_code == 404
    assert notices.call("DELETE").status_code == 404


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


def test_the_signature_matches_the_published_example() -> None:
    """Exemplo da própria especificação do Standard Webhooks, para não conferir a conta com ela."""

    assert sign(
        "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw",
        "msg_p5jXN8AQM9LWM0D4loKWxJek",
        1614265330,
        b'{"test": 2432232314}',
    ) == "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE="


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
    assert notices.send() == {"sent": 1}
    actions = set(notices.outside.db.scalars(select(AuditEventModel.action)))
    assert {"webhook.saved", "webhook.paused", "webhook.resumed"} <= actions


def test_gone_means_stop_at_once(notices: Notices) -> None:
    notices.receiver.answer = 410
    notices.change_patient(allergies=["Dipirona"])
    assert notices.send() == {"failed": 1}


def test_waiting_grows_and_ends() -> None:
    now = datetime(2026, 12, 31, tzinfo=UTC)
    waits = [retry_after(attempt, now) - now for attempt in range(1, len(BACKOFF) + 1)]
    assert waits == sorted(waits) == list(BACKOFF)
    assert retry_after(len(BACKOFF) + 1, now) is None


@pytest.mark.parametrize(
    ("ends", "problem"),
    [
        ("connection", "connection_ended"),
        ("approval", "connection_ended"),
        ("person", "connection_ended"),
        ("capability", "no_access"),
        ("patient", "no_access"),
        ("scope", "no_access"),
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
    elif ends == "person":
        connection.user.is_active = False
    elif ends == "capability":
        connection.user.capabilities = ["prescription.check"]
    elif ends == "scope":
        connection.scopes = ["cds/order-sign"]
    elif ends == "age":
        notices.queue()[0].created_at = now - timedelta(days=8)
    else:
        for model in (CareTeamMembershipModel, PatientAccessGrantModel):
            for record in db.scalars(
                select(model).where(model.patient_id == notices.outside.patient)
            ):
                record.revoked_at = now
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
