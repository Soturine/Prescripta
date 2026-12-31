"""O que atravessa entre a clínica e o paciente: liberar, enviar, pedir, ler o aviso e copiar."""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from test_clinical_document_ingestion import TABLE, _b64, make_pdf
from test_clinical_records import World, world  # noqa: F401  (fixture)

from app.database.models import (
    AuditEventModel,
    InstitutionModel,
    PatientAccessGrantModel,
    PatientClinicalDocumentModel,
    PatientModel,
)
from app.database.portal_models import (
    PortalLinkModel,
    PortalSessionModel,
    PortalShareModel,
    PortalUploadModel,
)
from app.main import app
from app.services import portal_content

PDF = make_pdf([{"text": TABLE}])
PASSWORD = "senha-de-paciente"
NOTICE = {
    "kind": "notice",
    "title": "Aviso de privacidade",
    "purpose": "Explicar como a clínica usa os seus dados",
    "body": "Usamos os seus dados para marcar consultas e prestar o atendimento.",
}


@dataclass
class Desk:
    world: World
    people: dict[str, TestClient] = field(default_factory=dict)

    def staff(self, who: str, method: str, path: str, payload: Any = None, *, expect: int = 200):
        return self.world.call(who, method, f"/portal-admin{path}", payload, expect=expect)

    def enter(self, name: str = "ana", **extra: Any) -> TestClient:
        patient = self.world.db.get_one(PatientModel, self.world.patient_id)
        invitation = {
            "patient_id": patient.id,
            "name": f"{name.title()} Fictícia",
            "email": f"{name}@portal.test",
            "relation": "self",
        } | extra
        token = self.staff("reception", "POST", "/invitations", invitation, expect=201)["token"]
        person = TestClient(app)
        answer = person.post(
            "/api/portal/invitations/accept",
            json={"token": token, "birth_date": str(patient.birth_date), "password": PASSWORD},
        )
        assert answer.status_code == 204, answer.text
        self.people[name] = person
        return person

    def representative(self, name: str = "rui", **extra: Any) -> TestClient:
        limits = {
            "relation": "legal_representative",
            "basis": "Termo conferido na recepção",
            "valid_until": str(date.today() + timedelta(days=30)),
        }
        return self.enter(name, **limits | extra)

    def document(self, **extra: Any) -> int:
        body = {"title": "Laudo sintético", "content_base64": _b64(PDF)} | extra
        path = f"/patients/{self.world.patient_id}/documents/upload"
        return self.world.call("doctor", "POST", path, body, expect=201)["id"]

    def share(self, who: str = "doctor", expect: int = 201, **what: Any):
        body = {"patient_id": self.world.patient_id} | what
        return self.staff(who, "POST", "/shares", body, expect=expect)

    def guidance(self, **extra: Any) -> dict:
        return self.share(text="Traga o cartão de vacina.", title="Para a consulta", **extra)

    def listed(self, person: TestClient) -> list[dict]:
        answer = person.get(f"/api/portal/patients/{self.world.patient_id}/shares")
        assert answer.status_code == 200, answer.text
        return answer.json()

    def send(self, person: TestClient, content: bytes = PDF, **extra: Any):
        return person.post(
            f"/api/portal/patients/{self.world.patient_id}/uploads",
            json={"title": "Exame de casa", "content_base64": _b64(content)} | extra,
        )

    def ask(self, person: TestClient, **extra: Any):
        return person.post(
            f"/api/portal/patients/{self.world.patient_id}/requests",
            json={"kind": "correction", "text": "Meu telefone mudou."} | extra,
        )


@pytest.fixture
def desk(world: World) -> Desk:  # noqa: F811
    patient = world.db.get_one(PatientModel, world.patient_id)
    patient.birth_date = date(datetime.now(UTC).year - 40, 1, 1)
    patient.clinical_notes = "segredo do prontuário"
    world.db.commit()
    world.relate("doctor", "patient.write")
    return Desk(world)


# Liberar -----------------------------------------------------------------------------------------


def test_nothing_appears_until_someone_releases_it(desk: Desk) -> None:
    person = desk.enter()
    document = desk.document()
    desk.world.signed()
    assert desk.listed(person) == []

    share = desk.share(document_id=document)
    assert share["viewers"] == ["Ana Fictícia"]
    (item,) = desk.listed(person)
    assert (item["title"], item["shared_by_name"], item["opened"]) == (
        "Laudo sintético", "Doctor", False,
    )  # fmt: skip
    content = person.get(f"/api/portal/shares/{share['id']}").json()
    assert content["text"] is None and content["record"] is None
    file = person.get(
        f"/api/portal/shares/{share['id']}/file", params={"code": content["download_code"]}
    )
    assert (file.status_code, file.content) == (200, PDF)
    assert file.headers["cache-control"] == "no-store"
    assert "Laudo" not in file.headers["content-disposition"]

    # A equipe sabe que foi aberto; a trilha diz quem abriu, sem repetir o título.
    path = f"/patients/{desk.world.patient_id}/shares"
    assert desk.staff("doctor", "GET", path)[0]["first_opened_at"] is not None
    events = desk.world.db.scalars(
        select(AuditEventModel)
        .where(AuditEventModel.action.like("portal.share.%"))
        .order_by(AuditEventModel.id)
    ).all()
    assert [event.action for event in events] == [
        "portal.share.created", "portal.share.opened", "portal.share.downloaded",
    ]  # fmt: skip
    assert all("Laudo" not in str(event.details) for event in events)
    assert events[1].details["portal_account_id"]


def test_a_released_record_leaves_the_reserved_field_behind(desk: Desk) -> None:
    person = desk.enter()
    record = desk.world.signed()
    share = desk.share("physio", record_id=record["id"])
    assert share["withheld_fields"] == ["Observação reservada"]

    answer = person.get(f"/api/portal/shares/{share['id']}")
    released = answer.json()["record"]
    assert released["answers"] == {"relato": "Subiu escada sem apoio", "dor": False}
    assert "discrição" not in answer.text and "reservada" not in answer.text
    assert "visible_to" not in answer.text and "segredo" not in answer.text
    assert released["author_name"] == "Physio"


def test_what_is_written_later_is_not_released_along(desk: Desk) -> None:
    person = desk.enter()
    record = desk.world.signed()
    share = desk.share("physio", record_id=record["id"])
    note = {"kind": "addendum", "text": "Conversa com a família"}
    desk.world.call("doctor", "POST", f"/records/{record['id']}/addenda", note, expect=201)

    content = person.get(f"/api/portal/shares/{share['id']}")
    assert "Conversa com a família" not in content.text
    assert content.json()["outdated"] is True
    path = f"/patients/{desk.world.patient_id}/shares"
    assert desk.staff("physio", "GET", path)[0]["newer_addenda"] == 1

    # Liberar de novo é uma decisão, e aí o complemento vai.
    desk.staff("physio", "DELETE", f"/shares/{share['id']}", expect=204)
    again = desk.share("physio", record_id=record["id"])
    content = person.get(f"/api/portal/shares/{again['id']}")
    assert "Conversa com a família" in content.text and content.json()["outdated"] is False


def test_drafts_restricted_and_changed_records_never_leave(desk: Desk) -> None:
    world = desk.world  # noqa: F811
    draft = world.draft()
    assert desk.share("physio", 409, record_id=draft["id"])["detail"]["code"] == "record_not_signed"

    template = world.template(
        title="Sessão", profession="psychology", record_class="restricted",
        form={"sections": [{"key": "s", "title": "S", "fields": [
            {"key": "relato", "label": "Relato", "type": "long_text"}]}]},
    )  # fmt: skip
    session = world.draft("psychologist", template)
    session = world.fill(session, "psychologist", answers={"relato": "conteúdo da sessão"})
    session = world.sign(session, "psychologist")
    refused = desk.share("psychologist", 403, record_id=session["id"])
    assert refused["detail"]["code"] == "restricted_never_leaves"
    # Para o resto da equipe, o registro restrito nem existe.
    hidden = desk.share("doctor", 404, record_id=session["id"])
    assert hidden["detail"]["code"] == "record_not_found"

    signed = world.signed(template=world.template(title="Outra"))
    from app.database.record_models import ClinicalRecordModel

    row = world.db.get_one(ClinicalRecordModel, signed["id"])
    row.answers = {**row.answers, "relato": "trocado por fora"}
    world.db.commit()
    assert desk.share("physio", 409, record_id=signed["id"])["detail"]["code"] == "record_broken"
    assert world.db.scalars(select(PortalShareModel)).all() == []


def test_only_who_attends_releases_and_only_from_that_patient(desk: Desk) -> None:
    document = desk.document()
    desk.share("stranger", 404, document_id=document)
    # A recepção convida, mas não lê nem libera conteúdo; a administração também não.
    desk.share("reception", 403, document_id=document)
    desk.share("admin", 403, document_id=document)
    other = PatientModel(name="Outra Pessoa", age=30, institution_id="demo")
    desk.world.db.add(other)
    desk.world.db.commit()
    foreign = PatientClinicalDocumentModel(patient_id=other.id, title="De outra", raw_text="x")
    desk.world.db.add(foreign)
    desk.world.db.commit()
    desk.share("doctor", 404, document_id=foreign.id)
    desk.share("doctor", 422, document_id=document, text="duas coisas", title="Ambos")
    desk.share("doctor", 422, text="sem título")
    assert desk.share(document_id=document)["id"]
    assert desk.share("doctor", 409, document_id=document)["detail"]["code"] == "already_shared"


def test_a_representative_sees_only_what_was_released_to_representatives(desk: Desk) -> None:
    own, other = desk.enter(), desk.representative()
    private = desk.guidance()
    shared = desk.guidance(with_representatives=True)
    assert private["viewers"] == ["Ana Fictícia"]
    assert shared["viewers"] == ["Ana Fictícia", "Rui Fictícia"]
    assert len(desk.listed(own)) == 2
    assert [item["id"] for item in desk.listed(other)] == [shared["id"]]
    assert other.get(f"/api/portal/shares/{private['id']}").status_code == 404

    only_schedule = desk.representative("bia", scopes=["appointments"])
    for path in ("shares", "uploads", "requests", "profile"):
        target = f"/api/portal/patients/{desk.world.patient_id}/{path}"
        assert only_schedule.get(target).status_code == 404, path
    assert only_schedule.get(f"/api/portal/shares/{shared['id']}").status_code == 404


def test_ending_or_expiring_a_release_closes_it_at_once(desk: Desk) -> None:
    person = desk.enter()
    first, second = desk.guidance(), desk.guidance(valid_until=str(date.today()))
    assert len(desk.listed(person)) == 2
    desk.staff("physio", "DELETE", f"/shares/{first['id']}", expect=204)
    row = desk.world.db.get_one(PortalShareModel, second["id"])
    row.valid_until = datetime.now(UTC) - timedelta(minutes=1)
    desk.world.db.commit()
    assert desk.listed(person) == []
    for share in (first, second):
        assert person.get(f"/api/portal/shares/{share['id']}").status_code == 404
    yesterday = str(date.today() - timedelta(days=2))
    refused = desk.share("doctor", 422, text="x", title="Tarde", valid_until=yesterday)
    assert refused["detail"]["code"] == "end_in_the_past"


def test_a_copied_file_address_does_not_open_elsewhere(desk: Desk, monkeypatch) -> None:
    person = desk.enter()
    share = desk.share(document_id=desk.document(), with_representatives=True)
    target = f"/api/portal/shares/{share['id']}"
    code = person.get(target).json()["download_code"]

    def download(who: TestClient, value: str) -> int:
        return who.get(f"{target}/file", params={"code": value}).status_code

    assert download(TestClient(app), code) == 401
    # Outra pessoa com direito ao documento precisa abrir por conta própria.
    assert download(desk.representative(), code) == 410
    expires, _, signature = code.partition(".")
    for forged in (f"{int(expires) + 600}.{signature}", expires, f"{expires}.", "x", "²²."):
        assert download(person, forged) == 410, forged
    assert download(person, code) == 200
    monkeypatch.setattr(portal_content, "DOWNLOAD_VALID_FOR", timedelta(seconds=-1))
    assert download(person, person.get(target).json()["download_code"]) == 410

    desk.staff("doctor", "DELETE", f"/shares/{share['id']}", expect=204)
    assert download(person, code) == 404


# Enviar ------------------------------------------------------------------------------------------


def test_an_upload_becomes_a_document_only_when_accepted(desk: Desk) -> None:
    world, person = desk.world, desk.enter()  # noqa: F811
    sent = desk.send(person, note="Feito ontem")
    assert sent.status_code == 201, sent.text
    documents = f"/patients/{world.patient_id}/documents"
    assert world.call("doctor", "GET", documents) == []

    (waiting,) = desk.staff("doctor", "GET", "/uploads")
    assert (waiting["sent_by"], waiting["note"]) == ("Ana Fictícia", "Feito ontem")
    # Quem não atende a pessoa não sabe que há um envio; a recepção não lê conteúdo.
    assert desk.staff("stranger", "GET", "/uploads") == []
    desk.staff("reception", "GET", "/uploads", expect=403)
    target = f"/uploads/{waiting['id']}"
    accepted = {"title": "Exame laboratorial"}
    desk.staff("stranger", "POST", f"{target}/accept", accepted, expect=404)

    done = desk.staff("doctor", "POST", f"{target}/accept", accepted)
    assert done["status"] == "accepted"
    (document,) = world.call("doctor", "GET", documents)
    assert document["source_system"] == "Portal do paciente"
    # Aceitar o arquivo não aceita o que está escrito nele.
    assert document["review_status"] == "pending_review"
    assert "Creatinina" in document["raw_text"]
    world.db.expire_all()
    upload = world.db.get_one(PortalUploadModel, waiting["id"])
    assert upload.content is None and upload.document_id == document["id"]
    desk.staff("doctor", "POST", f"{target}/accept", accepted, expect=404)
    mine = person.get(f"/api/portal/patients/{world.patient_id}/uploads").json()
    assert [item["status"] for item in mine] == ["accepted"]


def test_a_refused_upload_leaves_the_reason_and_not_the_file(desk: Desk) -> None:
    person = desk.enter()
    upload = desk.send(person).json()["id"]
    file = desk.world.client.get(
        f"/api/portal-admin/uploads/{upload}/file", headers=desk.world.headers["doctor"]
    )
    assert file.content == PDF
    desk.staff("doctor", "POST", f"/uploads/{upload}/reject", {"reason": "Página cortada"})
    desk.world.db.expire_all()
    assert desk.world.db.get_one(PortalUploadModel, upload).content is None
    (mine,) = person.get(f"/api/portal/patients/{desk.world.patient_id}/uploads").json()
    assert (mine["status"], mine["reason"]) == ("rejected", "Página cortada")


def test_uploads_are_checked_and_limited(desk: Desk) -> None:
    person = desk.enter()
    page = b"<html><script>alert(1)</script></html>"
    assert desk.send(person, page).json()["detail"]["code"] == "file_type"
    active = make_pdf([{"text": TABLE}], "/OpenAction << /S /JavaScript /JS (x) >>")
    assert desk.send(person, active).json()["detail"]["code"] == "file_active_content"
    assert desk.send(person).status_code == 201
    assert desk.send(person).json()["detail"]["code"] == "already_sent"
    for number in range(4):
        other = make_pdf([{"text": [(50, 700, f"Exame {number}")]}])
        assert desk.send(person, other).status_code == 201
    last = make_pdf([{"text": [(50, 700, "Mais um")]}])
    assert desk.send(person, last).json()["detail"]["code"] == "too_many_uploads"
    # Outra conta do mesmo paciente não vê o que esta enviou.
    listed = desk.representative().get(f"/api/portal/patients/{desk.world.patient_id}/uploads")
    assert listed.json() == []


def test_a_file_already_in_the_chart_is_refused_with_a_reason(desk: Desk) -> None:
    person = desk.enter()
    first = desk.send(person).json()["id"]
    desk.staff("doctor", "POST", f"/uploads/{first}/accept", {"title": "Exame"})
    second = desk.send(person).json()["id"]
    refused = desk.staff(
        "doctor", "POST", f"/uploads/{second}/accept", {"title": "Exame"}, expect=409
    )
    assert refused["detail"]["code"] == "already_in_chart"
    desk.world.db.expire_all()
    assert desk.world.db.get_one(PortalUploadModel, second).status == "waiting"


# Pedir -------------------------------------------------------------------------------------------


def test_a_person_answers_each_request_and_nothing_changes_alone(desk: Desk) -> None:
    world, person = desk.world, desk.enter()  # noqa: F811
    asked = desk.ask(person)
    assert asked.status_code == 201, asked.text
    assert asked.json()["responsible"] is None
    (waiting,) = desk.staff("reception", "GET", "/requests")
    target = f"/requests/{waiting['id']}"
    # Sem receber o pedido, quem atende não o vê nem responde.
    assert desk.staff("doctor", "GET", "/requests") == []
    answer = {"outcome": "done", "answer": "Atualizamos o telefone."}
    desk.staff("doctor", "POST", f"{target}/answer", answer, expect=404)

    assign = {"user_id": world.users["doctor"].id}
    desk.staff("doctor", "POST", f"{target}/assign", assign, expect=403)
    assert desk.staff("reception", "POST", f"{target}/assign", assign)["responsible"] == "Doctor"
    path = f"/api/portal/patients/{world.patient_id}/requests"
    assert person.get(path).json()[0]["responsible"] == "Doctor"
    desk.staff("doctor", "POST", f"{target}/answer", answer)
    again = desk.staff("reception", "POST", f"{target}/answer", answer, expect=409)
    assert again["detail"]["code"] == "already_answered"
    (mine,) = person.get(path).json()
    assert (mine["outcome"], mine["answered_by"]) == ("done", "Doctor")
    assert [item["id"] for item in desk.staff("doctor", "GET", "/requests?answered=true")] == [
        waiting["id"]
    ]
    world.db.expire_all()
    assert world.db.get_one(PatientModel, world.patient_id).phone is None
    details = " ".join(str(item.details) for item in world.db.scalars(select(AuditEventModel)))
    assert "telefone" not in details


def test_requests_have_a_ceiling_and_go_only_to_the_team(desk: Desk) -> None:
    person = desk.enter()
    for _ in range(5):
        assert desk.ask(person, kind="other").status_code == 201
    assert desk.ask(person).json()["detail"]["code"] == "too_many_questions"
    request = desk.staff("reception", "GET", "/requests")[0]["id"]
    for target in (999_999, desk.world.users["stranger"].id):
        if target != 999_999:
            desk.world.users["stranger"].is_active = False
            desk.world.db.commit()
        refused = desk.staff(
            "reception", "POST", f"/requests/{request}/assign", {"user_id": target}, expect=422
        )
        assert refused["detail"]["code"] == "unknown_person"


def test_before_releasing_staff_see_who_will_read_and_what_stays_out(desk: Desk) -> None:
    path = f"/patients/{desk.world.patient_id}/audience"
    nobody = desk.staff("doctor", "GET", path)
    assert nobody == {"patient": [], "others": [], "withheld_fields": []}
    desk.enter()
    desk.representative()
    desk.representative("lia", scopes=["appointments"])
    seen = desk.staff("doctor", "GET", path)
    assert (seen["patient"], seen["others"]) == (["Ana Fictícia"], ["Rui Fictícia"])
    desk.staff("reception", "GET", path, expect=403)


def test_a_newer_release_takes_the_place_of_the_old_one(desk: Desk) -> None:
    person = desk.enter()
    old = desk.guidance()
    new = desk.guidance(replaces=old["id"])
    assert [item["id"] for item in desk.listed(person)] == [new["id"]]
    desk.guidance(replaces=old["id"], expect=404)
    assert person.get(f"/api/portal/shares/{new['id']}").json()["patient_id"] == (
        desk.world.patient_id
    )


def test_a_wrong_release_can_be_withdrawn_after_the_care_ends(desk: Desk) -> None:
    person = desk.enter()
    mine, theirs = desk.guidance()["id"], desk.guidance()["id"]
    desk.world.db.execute(delete(PatientAccessGrantModel))
    desk.world.db.commit()
    desk.staff("doctor", "GET", f"/patients/{desk.world.patient_id}/shares", expect=404)
    desk.staff("doctor", "DELETE", f"/shares/{mine}", expect=204)
    # Outro profissional, sem relação com a pessoa, não alcança o que é de um colega.
    desk.staff("physio", "DELETE", f"/shares/{theirs}", expect=404)
    assert [item["id"] for item in desk.listed(person)] == [theirs]
    # Quem cuida dos acessos acha e retira sem ler: o título pode dizer demais.
    (left,) = desk.staff("reception", "GET", f"/patients/{desk.world.patient_id}/released")
    assert (left["id"], left["viewers"]) == (theirs, ["Ana Fictícia"])
    assert "title" not in left
    desk.staff("reception", "DELETE", f"/shares/{theirs}", expect=204)
    assert desk.listed(person) == []


def test_a_waiting_file_leaves_with_the_organization_copy(desk: Desk) -> None:
    from app.services.organization_archive import export_bytes

    assert desk.send(desk.enter()).status_code == 201
    content, _manifest = export_bytes(desk.world.db, "demo")
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        assert archive.read("files/portal-upload-1.pdf") == PDF
        assert "content" not in archive.read("data/portal_uploads.jsonl").decode()


# Termos ------------------------------------------------------------------------------------------


def test_the_notice_comes_before_the_data_and_a_new_text_asks_again(desk: Desk) -> None:
    person = desk.enter()
    desk.guidance()
    assert len(desk.listed(person)) == 1
    desk.staff("reception", "POST", "/terms", NOTICE, expect=403)
    desk.staff("admin", "POST", "/terms", NOTICE, expect=201)

    patient = f"/api/portal/patients/{desk.world.patient_id}"
    assert person.get("/api/portal/me").json()["pending_notices"] == 1
    for path in ("shares", "appointments", "uploads", "requests", "profile"):
        answer = person.get(f"{patient}/{path}")
        assert (answer.status_code, answer.json()["detail"]["code"]) == (403, "terms_pending")
    # A própria conta continua ao alcance: sair, trocar a senha, ler o termo.
    assert person.get("/api/portal/account/sessions").status_code == 200
    (term,) = person.get("/api/portal/account/terms").json()
    decide = f"/api/portal/account/terms/{term['id']}"
    refused = person.post(decide, json={"accepted": False}).json()
    assert refused["detail"]["code"] == "notice_is_required"
    assert person.post(decide, json={"accepted": True}).json()[0]["accepted"] is True
    assert len(desk.listed(person)) == 1

    newer = NOTICE | {"body": NOTICE["body"] * 2, "replaces": term["id"]}
    desk.staff("admin", "POST", "/terms", newer, expect=201)
    # Quem publica a partir de um texto já trocado não apaga o que não leu.
    behind = desk.staff("admin", "POST", "/terms", newer, expect=409)
    assert behind["detail"]["code"] == "term_changed"
    assert person.get(f"{patient}/shares").status_code == 403
    assert person.post(decide, json={"accepted": True}).json()["detail"]["code"] == "term_changed"
    listed = desk.staff("admin", "GET", "/terms")
    assert [(item["version"], item["accepted"], item["retired_at"] is None) for item in listed] == [
        (2, 0, True), (1, 1, False),
    ]  # fmt: skip


def test_consent_can_be_refused_and_taken_back(desk: Desk) -> None:
    person = desk.enter()
    consent = NOTICE | {"kind": "consent", "title": "Uso de imagem"}
    (term,) = desk.staff("admin", "POST", "/terms", consent, expect=201)
    assert person.get("/api/portal/me").json()["pending_notices"] == 0
    decide = f"/api/portal/account/terms/{term['id']}"
    for choice, counted in ((True, (1, 0)), (False, (0, 1))):
        assert person.post(decide, json={"accepted": choice}).json()[0]["accepted"] is choice
        (now,) = desk.staff("admin", "GET", "/terms")
        assert (now["accepted"], now["declined"]) == counted
        (answer,) = desk.staff("reception", "GET", f"/terms/{term['id']}/decisions")
        assert (answer["name"], answer["accepted"]) == ("Ana Fictícia", choice)
    assert desk.listed(person) == []
    other = consent | {"kind": "notice", "replaces": term["id"]}
    changed = desk.staff("admin", "POST", "/terms", other, expect=409)
    assert changed["detail"]["code"] == "kind_is_fixed"
    desk.staff("admin", "DELETE", f"/terms/{term['id']}", expect=204)
    assert person.get("/api/portal/account/terms").json() == []


def test_a_text_with_the_same_title_never_replaces_another_by_accident(desk: Desk) -> None:
    title = "Termo de consentimento para uso de imagem"
    for _ in range(2):
        desk.staff("admin", "POST", "/terms", NOTICE | {"title": title}, expect=201)
    listed = desk.staff("admin", "GET", "/terms")
    assert [(item["version"], item["retired_at"]) for item in listed] == [(1, None), (1, None)]


# Cópia dos dados ---------------------------------------------------------------------------------


def test_the_copy_has_only_what_the_account_already_sees(desk: Desk) -> None:
    own, other = desk.enter(), desk.representative(scopes=["requests"])
    desk.share(document_id=desk.document())
    desk.share("physio", record_id=desk.world.signed()["id"])
    desk.ask(own)
    path = f"/api/portal/account/export/{desk.world.patient_id}"
    assert own.post(path, json={"password": "errada-mesmo"}).status_code == 403

    def content(person: TestClient) -> tuple[dict, zipfile.ZipFile]:
        answer = person.post(path, json={"password": PASSWORD})
        assert answer.status_code == 200, answer.text
        archive = zipfile.ZipFile(io.BytesIO(answer.content))
        return json.loads(archive.read("dados.json")), archive

    mine, archive = content(own)
    assert [item["kind"] for item in mine["released"]] == ["record", "document"]
    assert archive.read(mine["released"][1]["file"]) == PDF
    assert mine["requests"][0]["text"] == "Meu telefone mudou."
    everything = json.dumps(mine, ensure_ascii=False)
    assert "segredo" not in everything and "discrição" not in everything
    theirs, archive = content(other)
    assert {"released", "uploads", "appointments"}.isdisjoint(theirs)
    assert theirs["requests"] == [] and archive.namelist() == ["dados.json"]


def test_the_copy_is_still_possible_when_the_clinic_is_read_only(desk: Desk) -> None:
    person = desk.enter()
    desk.world.db.get_one(InstitutionModel, "demo").status = "suspended"
    desk.world.db.commit()
    assert person.get("/api/portal/me").json()["read_only"] is True
    path = f"/api/portal/account/export/{desk.world.patient_id}"
    assert person.post(path, json={"password": PASSWORD}).status_code == 200
    assert desk.ask(person).status_code == 403


def test_guessing_the_password_inside_a_session_is_limited(desk: Desk) -> None:
    person = desk.enter()
    path = f"/api/portal/account/export/{desk.world.patient_id}"
    answers = [person.post(path, json={"password": f"errada-{n}"}).status_code for n in range(8)]
    assert answers[0] == 403 and answers[-1] == 429
    assert person.post(path, json={"password": PASSWORD}).status_code == 429


def test_losing_the_access_closes_every_door(desk: Desk) -> None:
    person = desk.enter()
    share = desk.share(document_id=desk.document())
    code = person.get(f"/api/portal/shares/{share['id']}").json()["download_code"]
    link = desk.world.db.scalar(select(PortalLinkModel))
    desk.staff("reception", "DELETE", f"/links/{link.id}", expect=204)
    patient = f"/api/portal/patients/{desk.world.patient_id}"
    for path in ("shares", "uploads", "requests", "profile", "appointments"):
        assert person.get(f"{patient}/{path}").status_code == 404, path
    assert desk.send(person).status_code == desk.ask(person).status_code == 404
    download = person.get(f"/api/portal/shares/{share['id']}/file", params={"code": code})
    assert download.status_code == 404
    export = f"/api/portal/account/export/{desk.world.patient_id}"
    assert person.post(export, json={"password": PASSWORD}).status_code == 404
    assert desk.world.db.scalars(select(PortalSessionModel)).all()


def test_the_organization_copy_carries_no_portal_password(desk: Desk) -> None:
    from app.services.organization_archive import export_bytes

    desk.enter()
    content, _manifest = export_bytes(desk.world.db, "demo")
    archive = zipfile.ZipFile(io.BytesIO(content))
    (account,) = archive.read("data/portal_accounts.jsonl").decode().splitlines()
    assert "ana@portal.test" in account
    assert {"hashed_password", "login_sha256"}.isdisjoint(json.loads(account))


def test_the_demonstration_opens_with_the_published_account(
    db_session, monkeypatch
) -> None:
    from app.api.routes import portal as routes
    from app.database.seed import seed_demo_data

    seed_demo_data(db_session)
    monkeypatch.setattr(routes, "settings", replace(routes.settings, auto_seed=True))
    person = TestClient(app)
    account = person.get("/api/portal/demo-accounts").json()
    entered = {key: value for key, value in account[0].items() if key != "name"}
    assert person.post("/api/portal/login", json=entered).status_code == 204
    me = person.get("/api/portal/me").json()
    assert [item["relation"] for item in me["people"]] == ["self", "authorized"]
    assert me["pending_notices"] == 1
    (term,) = person.get("/api/portal/account/terms").json()
    person.post(f"/api/portal/account/terms/{term['id']}", json={"accepted": True})
    shares = person.get(f"/api/portal/patients/{me['people'][0]['patient_id']}/shares").json()
    assert {item["kind"] for item in shares} == {"guidance", "record"}
    monkeypatch.setattr(routes, "settings", replace(routes.settings, auto_seed=False))
    assert person.get("/api/portal/demo-accounts").json() == []
