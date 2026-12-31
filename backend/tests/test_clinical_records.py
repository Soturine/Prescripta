"""Prontuário por profissão: quem escreve, quem lê, o que congela e o que fica restrito."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.clinic_models import (
    ClinicAppointmentModel,
    ClinicEncounterModel,
    ClinicLocationModel,
    ClinicServiceModel,
)
from app.database.models import (
    AuditEventModel,
    InstitutionModel,
    PatientAccessGrantModel,
    PatientClinicalDocumentModel,
    PatientModel,
    UserModel,
)
from app.database.record_models import ClinicalRecordModel
from app.domain.user import UserRole

FORM = {
    "sections": [
        {
            "key": "evolucao",
            "title": "Evolução",
            "fields": [
                {"key": "relato", "label": "Relato", "type": "long_text", "required": True},
                {"key": "dor", "label": "Sente dor?", "type": "yes_no", "required": True},
                {
                    "key": "sigilo",
                    "label": "Observação reservada",
                    "type": "text",
                    "visible_to": ["physiotherapy"],
                },
            ],
        }
    ]
}
ANSWERS = {"relato": "Subiu escada sem apoio", "dor": False, "sigilo": "Pediu discrição"}


@dataclass
class World:
    client: TestClient
    db: Session
    headers: dict[str, dict[str, str]] = field(default_factory=dict)
    users: dict[str, UserModel] = field(default_factory=dict)
    patient_id: int = 0

    def call(self, who: str, method: str, path: str, payload: Any = None, *, expect: int = 200):
        response = self.client.request(
            method, f"/api{path}", json=payload, headers=self.headers[who]
        )
        assert response.status_code == expect, response.text
        return response.json() if response.content else None

    def template(self, **changes: Any) -> int:
        values = {"title": "Evolução", "profession": "physiotherapy", "form": FORM} | changes
        created = self.call("admin", "POST", "/record-templates", values, expect=201)
        self.call("admin", "POST", f"/record-templates/{created['id']}/publish")
        return created["id"]

    def edit(self, template: int, form: dict, expect: int = 200) -> dict:
        found = self.call("admin", "GET", "/record-templates")
        opened = next(item for item in found if item["id"] == template)
        base = (opened["draft"] or opened["published"])["form_sha256"]
        path = f"/record-templates/{template}/draft"
        return self.call("admin", "PUT", path, {"form": form, "based_on": base}, expect=expect)

    def draft(self, who: str = "physio", template: int | None = None, **extra: Any) -> dict:
        body = {"template_id": template or self.template()} | extra
        return self.call(
            who, "POST", f"/patients/{self.patient_id}/records", body, expect=201
        )

    def fill(self, record: dict, who: str = "physio", expect: int = 200, **changes: Any) -> dict:
        body = {"answers": ANSWERS, "expected_version": record["version"]} | changes
        return self.call(who, "PUT", f"/records/{record['id']}", body, expect=expect)

    def sign(self, record: dict, who: str = "physio", expect: int = 200) -> dict:
        body = {"expected_version": record["version"]}
        return self.call(who, "POST", f"/records/{record['id']}/sign", body, expect=expect)

    def signed(self, **extra: Any) -> dict:
        return self.sign(self.fill(self.draft(**extra)))

    def relate(self, who: str, capability: str = "patient.read") -> None:
        user = self.users[who]
        self.db.add(
            PatientAccessGrantModel(
                patient_id=self.patient_id,
                user_id=user.id,
                institution_id=user.institution_id,
                permission=capability,
                capability=capability,
                purpose="treatment",
                reason="teste",
            )
        )
        self.db.commit()


@pytest.fixture
def world(client: TestClient, db_session: Session, create_test_user, auth_headers) -> World:
    world = World(client, db_session)
    for name, role in (
        ("admin", UserRole.ADMIN),
        ("physio", UserRole.FISIOTERAPEUTA),
        ("doctor", UserRole.MEDICO),
        ("stranger", UserRole.MEDICO),
        ("psychologist", UserRole.PSICOLOGO),
        ("colleague", UserRole.PSICOLOGO),
        ("reception", UserRole.RECEPCAO),
    ):
        email = f"{name}@test.local"
        world.users[name] = create_test_user(email=email, role=role, name=name.title())
        world.headers[name] = auth_headers(email, "Admin@12345")
    patient = PatientModel(name="Pessoa Fictícia", age=40, institution_id="demo")
    db_session.add(patient)
    db_session.commit()
    world.patient_id = patient.id
    for who in ("physio", "doctor", "psychologist", "colleague"):
        world.relate(who)
    return world


def _encounter(world: World, who: str, patient_id: int | None = None) -> int:
    db, user = world.db, world.users[who]
    location = ClinicLocationModel(
        institution_id="demo", name=f"Unidade {who}", timezone="America/Sao_Paulo"
    )
    service = ClinicServiceModel(
        institution_id="demo", name=f"Sessão {who}", duration_minutes=50, buffer_minutes=0
    )
    db.add_all([location, service])
    db.flush()
    start = datetime.now(UTC)
    common = {
        "institution_id": "demo",
        "patient_id": patient_id or world.patient_id,
        "practitioner_id": user.id,
    }
    appointment = ClinicAppointmentModel(
        **common,
        location_id=location.id,
        service_id=service.id,
        starts_at=start,
        ends_at=start + timedelta(minutes=50),
        occupied_until=start + timedelta(minutes=50),
        status="completed",
    )
    db.add(appointment)
    db.flush()
    encounter = ClinicEncounterModel(
        **common, appointment_id=appointment.id, started_at=start, finished_at=start
    )
    db.add(encounter)
    db.commit()
    return encounter.id


# Modelos --------------------------------------------------------------------------------------


def test_publishing_a_new_version_does_not_touch_a_signed_record(world: World) -> None:
    template = world.template()
    record = world.signed(template=template)
    changed = {"sections": [FORM["sections"][0] | {"title": "Outro título"}]}
    draft = world.edit(template, changed)
    assert (draft["published"]["number"], draft["draft"]["number"]) == (1, 2)
    world.call("admin", "POST", f"/record-templates/{template}/publish")

    again = world.call("physio", "GET", f"/records/{record['id']}")
    assert again["form"]["sections"][0]["title"] == "Evolução"
    assert (again["template_version"], again["integrity"]) == (1, "intact")
    fresh = world.draft(template=template)
    assert (fresh["template_version"], fresh["form"]["sections"][0]["title"]) == (2, "Outro título")


def test_saving_a_draft_template_twice_keeps_one_draft(world: World) -> None:
    template = world.template()
    (opened,) = world.call("admin", "GET", "/record-templates")
    base = opened["published"]["form_sha256"]
    for title in ("Um", "Dois"):
        form = {"sections": [FORM["sections"][0] | {"title": title}]}
        body = {"form": form, "based_on": base}
        result = world.call("admin", "PUT", f"/record-templates/{template}/draft", body)
        base = result["draft"]["form_sha256"]
    assert result["draft"]["number"] == 2
    assert result["draft"]["form"]["sections"][0]["title"] == "Dois"


def test_an_editor_opened_before_does_not_erase_newer_work(world: World) -> None:
    template = world.template()
    (opened,) = world.call("admin", "GET", "/record-templates")
    world.edit(template, {"sections": [FORM["sections"][0] | {"title": "De outra pessoa"}]})
    late = {"form": FORM, "based_on": opened["published"]["form_sha256"]}
    path = f"/record-templates/{template}/draft"
    refused = world.call("admin", "PUT", path, late, expect=409)
    assert refused["detail"]["code"] == "template_changed"
    (kept,) = world.call("admin", "GET", "/record-templates")
    assert kept["draft"]["form"]["sections"][0]["title"] == "De outra pessoa"


def test_a_template_without_a_published_version_cannot_be_used(world: World) -> None:
    created = world.call(
        "admin",
        "POST",
        "/record-templates",
        {"title": "Rascunho", "profession": None, "form": FORM},
        expect=201,
    )
    path = f"/patients/{world.patient_id}/records"
    world.call("physio", "POST", path, {"template_id": created["id"]}, expect=409)
    listed = world.call("physio", "GET", "/record-templates")
    assert created["id"] not in [item["id"] for item in listed]


def test_an_archived_template_opens_nothing_new_and_still_shows_what_was_written(world) -> None:
    template = world.template()
    record = world.signed(template=template)
    world.call("admin", "POST", f"/record-templates/{template}/archive")
    path = f"/patients/{world.patient_id}/records"
    world.call("physio", "POST", path, {"template_id": template}, expect=409)
    assert world.call("physio", "GET", f"/records/{record['id']}")["answers"] == ANSWERS


def test_only_who_manages_templates_changes_them(world: World) -> None:
    template = world.template()
    for who in ("physio", "reception"):
        world.call(
            who, "POST", "/record-templates", {"title": "X", "form": FORM}, expect=403
        )
        world.call(who, "POST", f"/record-templates/{template}/archive", expect=403)
    world.call(
        "admin", "POST", "/record-templates", {"title": "evolução", "form": FORM}, expect=409
    )


def test_every_starter_becomes_a_working_template(world: World) -> None:
    starters = world.call("admin", "GET", "/record-templates/starters")
    assert {item["profession"] for item in starters} >= {
        "medicine", "nursing", "pharmacy", "psychology", "physiotherapy", "speech_therapy",
        "nutrition", "dentistry", None,
    }  # fmt: skip
    for item in starters:
        made = world.call(
            "admin", "POST", "/record-templates/from-starter", {"starter": item["key"]}, expect=201
        )
        assert made["published"]["form"] == item["form"]
        # Prazo de guarda é decisão da organização; o modelo pronto não a toma.
        assert made["retention_years"] is None
    world.call(
        "admin", "POST", "/record-templates/from-starter", {"starter": "nada"}, expect=404
    )


# Escrever e assinar ---------------------------------------------------------------------------


def test_a_signed_record_is_frozen(world: World) -> None:
    record = world.signed()
    assert (record["status"], record["integrity"]) == ("signed", "intact")
    assert world.fill(record, expect=409)["detail"]["code"] == "record_signed"
    world.sign(record, expect=409)
    world.call("physio", "DELETE", f"/records/{record['id']}", expect=409)


def test_signing_requires_every_required_answer_or_a_stated_absence(world: World) -> None:
    record = world.fill(world.draft(), answers={"relato": "Início"})
    refused = world.sign(record, expect=422)["detail"]
    assert (refused["code"], refused["fields"]) == ("form_incomplete", {"dor": "required"})
    record = world.fill(record, answers={"relato": "Início"}, absences={"dor": "not_asked"})
    assert world.sign(record)["absences"] == {"dor": "not_asked"}


def test_two_windows_do_not_overwrite_each_other(world: World) -> None:
    record = world.draft()
    world.fill(record)
    assert world.fill(record, expect=409)["detail"]["code"] == "record_changed"


def test_only_the_author_writes_the_draft_and_nobody_else_sees_it(world: World) -> None:
    record = world.draft()
    for who in ("doctor", "stranger"):
        world.call(who, "GET", f"/records/{record['id']}", expect=404)
        world.fill(record, who, expect=404)
        world.sign(record, who, expect=404)
    assert world.call("doctor", "GET", f"/patients/{world.patient_id}/records") == []


def test_a_changed_row_is_reported_instead_of_trusted(world: World) -> None:
    record = world.signed()
    row = world.db.get(ClinicalRecordModel, record["id"])
    row.answers = row.answers | {"relato": "Outra história"}
    world.db.commit()
    assert world.call("physio", "GET", f"/records/{record['id']}")["integrity"] == "broken"


def test_a_discarded_draft_leaves_the_list_and_stays_in_the_audit(world: World) -> None:
    record = world.draft()
    world.call("physio", "DELETE", f"/records/{record['id']}", expect=204)
    assert world.call("physio", "GET", f"/patients/{world.patient_id}/records") == []
    actions = set(world.db.scalars(select(AuditEventModel.action)))
    assert {"clinical_record.created", "clinical_record.discarded"} <= actions


def test_the_audit_never_carries_what_was_written(world: World) -> None:
    record = world.signed()
    world.call(
        "physio",
        "POST",
        f"/records/{record['id']}/addenda",
        {"kind": "correction", "field_key": "relato", "text": "Foi com apoio", "reason": "Engano"},
        expect=201,
    )
    trail = " ".join(str(row.details) for row in world.db.scalars(select(AuditEventModel)))
    for text in (*(v for v in ANSWERS.values() if isinstance(v, str)), "Foi com apoio", "Engano"):
        assert text not in trail


# Atendimento ----------------------------------------------------------------------------------


def test_the_person_who_attended_writes_even_after_the_encounter_ended(world: World) -> None:
    world.db.query(PatientAccessGrantModel).delete()
    world.db.commit()
    encounter = _encounter(world, "physio")
    template = world.template()
    path = f"/patients/{world.patient_id}/records"
    world.call("physio", "POST", path, {"template_id": template}, expect=404)
    first = world.draft(template=template, encounter_id=encounter)
    # Dois cliques abrem o mesmo rascunho.
    assert world.draft(template=template, encounter_id=encounter)["id"] == first["id"]
    record = world.sign(world.fill(first))
    # O vínculo temporário acabou; a autoria não.
    assert world.call("physio", "GET", f"/records/{record['id']}")["answers"] == ANSWERS
    world.call("doctor", "GET", f"/records/{record['id']}", expect=404)


def test_an_encounter_of_someone_else_or_of_another_patient_is_refused(world: World) -> None:
    template = world.template()
    other = PatientModel(name="Outra Pessoa", age=30, institution_id="demo")
    world.db.add(other)
    world.db.commit()
    path = f"/patients/{world.patient_id}/records"
    for encounter in (_encounter(world, "doctor"), _encounter(world, "physio", other.id), 999):
        body = {"template_id": template, "encounter_id": encounter}
        world.call("physio", "POST", path, body, expect=404)


def test_a_document_of_another_patient_cannot_be_attached(world: World) -> None:
    other = PatientModel(name="Outra Pessoa", age=30, institution_id="demo")
    world.db.add(other)
    world.db.flush()
    documents = [
        PatientClinicalDocumentModel(patient_id=patient, title="Laudo")
        for patient in (world.patient_id, other.id)
    ]
    world.db.add_all(documents)
    world.db.commit()
    own, foreign = (item.id for item in documents)
    record = world.draft()
    world.fill(record, document_ids=[own, foreign], expect=422)
    record = world.fill(record, document_ids=[own])
    assert world.sign(record)["document_ids"] == [own]


def test_each_person_finds_their_own_open_drafts(world: World) -> None:
    template = world.template()
    signed = world.signed(template=template)
    draft = world.draft(template=template)
    (found,) = world.call("physio", "GET", "/records?status=draft")
    assert (found["id"], found["patient_name"]) == (draft["id"], "Pessoa Fictícia")
    # Quem escreve precisa ver de quem é a ficha que está aberta.
    opened = world.call("physio", "GET", f"/records/{draft['id']}")
    assert opened["patient_name"] == "Pessoa Fictícia"
    (found,) = world.call("physio", "GET", "/records?status=signed")
    assert found["id"] == signed["id"]
    for status in ("draft", "signed"):
        assert world.call("doctor", "GET", f"/records?status={status}") == []
    restricted = _restricted(world)
    (found,) = world.call("psychologist", "GET", "/records?status=signed")
    assert found["id"] == restricted["id"]


# Ler ------------------------------------------------------------------------------------------


def test_the_team_reads_and_does_not_see_the_reserved_field(world: World) -> None:
    record = world.signed()
    seen = world.call("doctor", "GET", f"/records/{record['id']}")
    assert seen["hidden_fields"] == ["sigilo"]
    assert seen["answers"] == {"relato": ANSWERS["relato"], "dor": False}
    assert "sigilo" not in str(seen["form"])
    # A conferência é feita no servidor sobre o conteúdo inteiro.
    assert seen["integrity"] == "intact"


def test_a_record_made_only_of_reserved_fields_still_opens(world: World) -> None:
    form = {
        "sections": [
            {
                "key": "s",
                "title": "Só da fisioterapia",
                "fields": [
                    {
                        "key": "relato",
                        "label": "Relato",
                        "type": "long_text",
                        "visible_to": ["physiotherapy"],
                    }
                ],
            }
        ]
    }
    record = world.sign(
        world.fill(world.draft(template=world.template(form=form)), answers={"relato": "x"})
    )
    seen = world.call("doctor", "GET", f"/records/{record['id']}")
    assert (seen["form"], seen["answers"], seen["hidden_fields"]) == (
        {"sections": []}, {}, ["relato"],
    )  # fmt: skip


@pytest.mark.parametrize("value", [10**400, -(10**400)])
def test_a_number_beyond_any_scale_is_refused(world: World, value: int) -> None:
    form = {
        "sections": [
            {
                "key": "s",
                "title": "S",
                "fields": [{"key": "n", "label": "N", "type": "number"}],
            }
        ]
    }
    record = world.draft(template=world.template(form=form))
    refused = world.fill(record, answers={"n": value}, expect=422)
    assert refused["detail"]["fields"] == {"n": "wrong_type"}


def test_pasted_text_loses_only_the_invisible_null(world: World) -> None:
    """O PostgreSQL recusa U+0000, que aparece em texto copiado de alguns PDFs."""

    answers = ANSWERS | {"relato": "colado\x00 do laudo"}
    record = world.sign(world.fill(world.draft(), answers=answers))
    assert record["answers"]["relato"] == "colado do laudo"
    body = {"kind": "addendum", "text": "outro\x00 trecho"}
    after = world.call("physio", "POST", f"/records/{record['id']}/addenda", body, expect=201)
    assert after["addenda_list"][0]["text"] == "outro trecho"


def test_an_addendum_on_a_reserved_field_is_hidden_with_it(world: World) -> None:
    record = world.signed()
    path = f"/records/{record['id']}/addenda"
    note = {"kind": "addendum", "field_key": "sigilo", "text": "Detalhe reservado"}
    world.call("physio", "POST", path, note, expect=201)
    seen = world.call("doctor", "GET", f"/records/{record['id']}")
    assert (seen["addenda"], seen["addenda_list"]) == (0, [])
    world.call("doctor", "POST", path, note, expect=422)


def test_who_has_no_relation_or_no_capability_reads_nothing(world: World) -> None:
    record = world.signed()
    world.call("stranger", "GET", f"/records/{record['id']}", expect=404)
    world.call("stranger", "GET", f"/patients/{world.patient_id}/records", expect=404)
    for who in ("reception", "admin"):
        world.call(who, "GET", f"/records/{record['id']}", expect=403)
        world.call(who, "GET", f"/patients/{world.patient_id}/records", expect=403)
    denied = select(AuditEventModel).where(AuditEventModel.action == "authorization.denied")
    assert world.db.scalars(denied).first() is not None


def test_reading_a_record_is_audited(world: World) -> None:
    record = world.signed()
    world.call("doctor", "GET", f"/records/{record['id']}")
    event = world.db.scalars(
        select(AuditEventModel).where(
            AuditEventModel.action == "clinical_record.read",
            AuditEventModel.user_id == world.users["doctor"].id,
        )
    ).one()
    assert event.resource_id == str(record["id"])


def test_another_organization_cannot_reach_a_record(
    world: World, create_test_user, auth_headers
) -> None:
    record = world.signed()
    template = record["id"]
    create_test_user(
        email="fora@test.local", role=UserRole.FISIOTERAPEUTA, institution_id="outra"
    )
    world.headers["outsider"] = auth_headers("fora@test.local", "Admin@12345")
    world.call("outsider", "GET", f"/records/{record['id']}", expect=404)
    world.fill(record, "outsider", expect=404)
    world.call("outsider", "GET", f"/patients/{world.patient_id}/records", expect=404)
    assert world.call("outsider", "GET", "/record-templates") == []
    own = PatientModel(name="Paciente da outra", age=20, institution_id="outra")
    world.db.add(own)
    world.db.flush()
    world.db.add(
        PatientAccessGrantModel(
            patient_id=own.id,
            user_id=world.db.scalar(
                select(UserModel.id).where(UserModel.email == "fora@test.local")
            ),
            institution_id="outra",
            permission="patient.read",
            capability="patient.read",
            purpose="treatment",
            reason="teste",
        )
    )
    world.db.commit()
    body = {"template_id": template}
    world.call("outsider", "POST", f"/patients/{own.id}/records", body, expect=404)


# Correção e adendo ----------------------------------------------------------------------------


def test_a_correction_keeps_the_original(world: World) -> None:
    record = world.signed()
    path = f"/records/{record['id']}/addenda"
    note = {"kind": "correction", "field_key": "relato", "text": "Usou apoio", "reason": "Engano"}
    world.call("physio", "POST", path, note | {"reason": None}, expect=422)
    world.call("physio", "POST", path, note, expect=201)
    again = world.call("physio", "GET", f"/records/{record['id']}")
    assert again["answers"]["relato"] == ANSWERS["relato"]
    assert [item["text"] for item in again["addenda_list"]] == ["Usou apoio"]
    assert again["integrity"] == "intact"


def test_the_team_adds_but_only_the_author_corrects(world: World) -> None:
    record = world.signed()
    path = f"/records/{record['id']}/addenda"
    world.call("doctor", "POST", path, {"kind": "addendum", "text": "Vi junto"}, expect=201)
    refused = {"kind": "correction", "text": "Mudo eu", "reason": "Porque sim"}
    world.call("doctor", "POST", path, refused, expect=403)
    world.call("stranger", "POST", path, {"kind": "addendum", "text": "Oi"}, expect=404)
    draft = world.draft(template=record["template_id"])
    world.call(
        "physio", "POST", f"/records/{draft['id']}/addenda",
        {"kind": "addendum", "text": "Cedo demais"}, expect=409,
    )  # fmt: skip


# Registro restrito da psicologia --------------------------------------------------------------


def _restricted(world: World) -> dict:
    template = world.template(
        title="Registro documental", profession="psychology", record_class="restricted"
    )
    record = world.draft("psychologist", template)
    return world.sign(world.fill(record, "psychologist"), "psychologist")


def test_a_restricted_record_is_read_only_by_who_keeps_it(world: World) -> None:
    record = _restricted(world)
    for who in ("doctor", "colleague"):
        world.call(who, "GET", f"/records/{record['id']}", expect=404)
        assert world.call(who, "GET", f"/patients/{world.patient_id}/records") == []
        world.call(
            who, "POST", f"/records/{record['id']}/addenda",
            {"kind": "addendum", "text": "Eu também"}, expect=404,
        )  # fmt: skip
    assert world.call("psychologist", "GET", f"/records/{record['id']}")["answers"] == ANSWERS


def test_a_restricted_template_belongs_to_psychology(world: World) -> None:
    body = {"title": "Restrito", "record_class": "restricted", "form": FORM}
    for profession in (None, "medicine"):
        world.call(
            "admin", "POST", "/record-templates", body | {"profession": profession}, expect=422
        )


def test_the_administration_counts_restricted_records_without_reading_them(world: World) -> None:
    _restricted(world)
    (row,) = world.call("admin", "GET", "/records/custody")
    assert (row["name"], row["records"], row["active"]) == ("Psychologist", 1, True)
    world.call("doctor", "GET", "/records/custody", expect=403)


def test_custody_moves_only_by_its_keeper_or_when_the_keeper_left(world: World) -> None:
    record = _restricted(world)
    origin, target = world.users["psychologist"], world.users["colleague"]
    move = {"from_user_id": origin.id, "to_user_id": target.id, "reason": "Saída da clínica"}
    path = "/records/custody/transfer"
    # A administração não tira a guarda de quem está em atividade, e ninguém pega para si.
    world.call("admin", "POST", path, move, expect=409)
    world.call("colleague", "POST", path, move, expect=403)
    wrong = move | {"to_user_id": world.users["doctor"].id}
    world.call("psychologist", "POST", path, wrong, expect=422)

    origin.is_active = False
    world.db.commit()
    assert world.call("admin", "POST", path, move) == {"moved": 1}
    seen = world.call("colleague", "GET", f"/records/{record['id']}")
    assert (seen["answers"], seen["author_name"]) == (ANSWERS, "Psychologist")
    assert seen["author_is_me"] is False
    # Continua fechado para quem transferiu.
    world.call("admin", "GET", f"/records/{record['id']}", expect=403)
    actions = set(world.db.scalars(select(AuditEventModel.action)))
    assert "clinical_record.custody_transferred" in actions


def test_custody_moves_when_the_keeper_can_no_longer_read(world: World) -> None:
    record = _restricted(world)
    origin, target = world.users["psychologist"], world.users["colleague"]
    origin.capabilities = [item for item in origin.capabilities if item != "record.restricted"]
    world.db.commit()
    # Continua com a guarda no papel, mas já não abre o que guarda.
    world.call("psychologist", "GET", f"/records/{record['id']}", expect=404)
    assert world.call("admin", "GET", "/records/custody")[0]["active"] is False
    move = {"from_user_id": origin.id, "to_user_id": target.id, "reason": "Mudou de função"}
    assert world.call("admin", "POST", "/records/custody/transfer", move) == {"moved": 1}
    world.call("colleague", "GET", f"/records/{record['id']}")


def test_the_audit_does_not_say_who_has_a_restricted_record(world: World) -> None:
    _restricted(world)
    world.signed()
    events = world.db.scalars(
        select(AuditEventModel).where(AuditEventModel.resource_type == "clinical_record")
    )
    named = {event.details["record_class"]: event.details.get("patient_id") for event in events}
    assert named == {"restricted": None, "chart": world.patient_id}


def test_older_records_stay_within_reach(world: World) -> None:
    """Depois que o acesso ao paciente termina, esta lista é o caminho até o que se escreveu."""

    first = _restricted(world)
    row = world.db.get(ClinicalRecordModel, first["id"])
    me, colleague = world.users["psychologist"].id, world.users["colleague"].id
    for number in range(150):
        world.db.add(
            ClinicalRecordModel(
                institution_id="demo",
                patient_id=world.patient_id,
                template_id=row.template_id,
                template_version_id=row.template_version_id,
                record_class="restricted",
                author_user_id=me,
                # Os cem mais recentes já foram para a colega.
                custodian_user_id=me if number < 50 else colleague,
                author_name="Psychologist",
                author_profession="psychology",
                status="signed",
                answers={},
                absences={},
                signed_at=datetime.now(UTC),
                updated_at=datetime.now(UTC) + timedelta(minutes=number),
                content_sha256="0" * 64,
            )
        )
    world.db.commit()
    mine = world.call("psychologist", "GET", "/records?status=signed")
    assert (len(mine), mine[-1]["id"]) == (51, first["id"])
    page = world.call("colleague", "GET", "/records?status=signed&offset=60")
    assert len(page) == 40


def test_the_organization_export_withholds_restricted_content(world: World) -> None:
    from app.services.organization_archive import export_bytes

    record = _restricted(world)
    path = f"/records/{record['id']}/addenda"
    world.call(
        "psychologist", "POST", path, {"kind": "addendum", "text": "Hipótese em aberto"}, expect=201
    )
    chart = world.signed()
    import io
    import json
    import zipfile

    content, manifest = export_bytes(world.db, "demo")
    archive = zipfile.ZipFile(io.BytesIO(content))
    rows = {
        row["id"]: row
        for row in map(json.loads, archive.read("data/clinical_records.jsonl").splitlines())
    }
    assert rows[chart["id"]]["answers"] == ANSWERS
    assert rows[record["id"]]["answers"] is None
    assert b"em aberto" not in archive.read("data/clinical_record_addenda.jsonl")
    assert manifest["withheld"] == {"restricted_records": 1}


# Cadastro sem dado clínico --------------------------------------------------------------------


def test_reception_registers_a_person_without_clinical_data(world: World) -> None:
    body = {"name": "Nova Pessoa", "birth_date": "1990-05-04", "phone": "(11) 90000-0000"}
    made = world.call("reception", "POST", "/clinic/patients", body, expect=201)
    assert set(made) == {"id", "name", "birth_date"}
    world.call("reception", "POST", "/clinic/patients", body, expect=409)
    world.call("reception", "POST", "/clinic/patients", body | {"allergies": []}, expect=422)
    world.call("reception", "GET", f"/patients/{made['id']}", expect=403)
    world.call("physio", "GET", f"/patients/{made['id']}", expect=404)


def test_a_psychology_practice_registers_its_own_patients(world: World) -> None:
    body = {"name": "Pessoa Atendida", "birth_date": "1988-02-03"}
    made = world.call("psychologist", "POST", "/patients", body, expect=201)
    assert made["weight_kg"] is None


def test_a_prescription_check_without_weight_is_refused(world: World) -> None:
    from app.database.models import MedicationModel

    medication = MedicationModel(
        brand_name="Demo",
        active_ingredient="Demo",
        therapeutic_class="Demo",
        max_daily_dose_mg=100,
    )
    world.db.add(medication)
    for capability in ("prescription.check", "patient.read"):
        world.db.add(
            PatientAccessGrantModel(
                patient_id=world.patient_id,
                user_id=world.users["doctor"].id,
                institution_id="demo",
                permission=f"{capability}#teste",
                capability=capability,
                purpose="treatment",
                reason="teste",
            )
        )
    world.db.commit()
    body = {
        "patient_id": world.patient_id,
        "medication_id": medication.id,
        "dose_mg": 10,
        "frequency_per_day": 1,
        "route": "oral",
    }
    refused = world.call("doctor", "POST", "/prescriptions/check", body, expect=422)
    assert refused["detail"]["code"] == "weight_required"


def test_the_module_can_be_switched_off(world: World) -> None:
    world.db.get(InstitutionModel, "demo").module_overrides = {"records": False}
    world.db.commit()
    world.call("physio", "GET", "/record-templates", expect=403)
