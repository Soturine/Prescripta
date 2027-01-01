from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from threading import Barrier, BrokenBarrierError

import pytest
from pydantic import ValidationError

from app.database.models import (
    DecisionOverrideModel,
    PatientAccessGrantModel,
    PatientModel,
    PrescriptionAuditModel,
)
from app.domain.user import UserRole
from app.schemas.clinical_protocol_schema import InstitutionalClinicalProtocolVersionCreate
from app.schemas.medication_schema import MedicationCreate, MedicationUpdate
from app.services.decision_override_service import (
    PENDING,
    DecisionOverrideError,
    DecisionOverrideService,
)


def _audit(
    db_session, *, user_id: int, severity: str = "moderado", role: str = "medico", patient_id=None
):
    audit = PrescriptionAuditModel(
        patient_id=patient_id,
        user_id=user_id,
        patient_name="Paciente pseudonimizado",
        medication_name="Medicamento demo",
        route="oral",
        status="revisao_necessaria",
        risk_level=severity,
        clinical_decision={
            "highest_severity": severity,
            "findings": [],
            "override_policy": {
                "allowed": True,
                "reason_required": True,
                "second_reviewer_role": role,
            },
        },
    )
    db_session.add(audit)
    db_session.commit()
    return audit


def test_override_requires_independent_second_review(
    db_session, create_test_user
) -> None:
    requester = create_test_user(
        email="requester@override.local", role=UserRole.MEDICO
    )
    reviewer = create_test_user(email="reviewer@override.local", role=UserRole.MEDICO)
    audit = _audit(db_session, user_id=requester.id)
    service = DecisionOverrideService(db_session)

    override = service.request(
        audit=audit,
        requester=requester,
        reason="Justificativa clínica documentada para segunda revisão.",
    )
    with pytest.raises(DecisionOverrideError, match="segundo revisor"):
        service.review(
            override=override,
            reviewer=requester,
            decision="approved",
            note="Revisão independente documentada.",
            required_role="medico",
        )
    reviewed = service.review(
        override=override,
        reviewer=reviewer,
        decision="approved",
        note="Revisão independente documentada.",
        required_role="medico",
    )
    db_session.commit()

    assert reviewed.status == "approved"
    assert reviewed.reviewed_by_user_id == reviewer.id
    assert audit.clinical_decision["highest_severity"] == "moderado"


def test_critical_decision_cannot_be_overridden(db_session, create_test_user) -> None:
    requester = create_test_user(
        email="critical@override.local", role=UserRole.MEDICO
    )
    audit = _audit(db_session, user_id=requester.id, severity="critico")

    with pytest.raises(DecisionOverrideError, match="não admite override"):
        DecisionOverrideService(db_session).request(
            audit=audit,
            requester=requester,
            reason="Justificativa que nunca deve reduzir severidade crítica.",
        )


def test_the_list_shows_what_waits_and_never_the_own_request_as_reviewable(
    client, db_session, create_test_user, auth_headers
) -> None:
    patient = PatientModel(name="Paciente fictício", age=40, weight_kg=70)
    db_session.add(patient)
    people = {
        "requester": create_test_user(email="requester@test.local", role=UserRole.MEDICO),
        "reviewer": create_test_user(email="reviewer@test.local", role=UserRole.MEDICO),
        "no_bond": create_test_user(email="no-bond@test.local", role=UserRole.MEDICO),
        "pharmacist": create_test_user(email="pharmacist@test.local", role=UserRole.FARMACEUTICO),
    }
    # Tem a permissão por ajuste da organização, mas não é o perfil que a regra pede para revisar.
    pharmacist = people["pharmacist"]
    pharmacist.capabilities = [*pharmacist.capabilities, "prescription.override"]
    db_session.flush()
    for name in ("requester", "reviewer", "pharmacist"):
        db_session.add(
            PatientAccessGrantModel(
                patient_id=patient.id,
                user_id=people[name].id,
                institution_id=patient.institution_id,
                capability="prescription.override",
                purpose="treatment",
                reason="Vínculo fictício para a revisão.",
                granted_by_user_id=people["requester"].id,
            )
        )
    audit = _audit(db_session, user_id=people["requester"].id)
    audit.patient_id = patient.id
    reason = "Justificativa clínica documentada para segunda revisão."
    DecisionOverrideService(db_session).request(
        audit=audit, requester=people["requester"], reason=reason
    )
    db_session.commit()

    def seen(name: str) -> list[dict]:
        headers = auth_headers(people[name].email, "Admin@12345")
        reply = client.get("/api/prescriptions/overrides", headers=headers)
        return reply.json() if reply.status_code == 200 else [{"status": reply.status_code}]

    assert [(item["mine"], item["reason"]) for item in seen("reviewer")] == [(False, reason)]
    assert [(item["mine"], item["status"]) for item in seen("requester")] == [
        (True, "pending_second_review")
    ]
    assert seen("no_bond") == []
    assert seen("pharmacist") == []
    headers = auth_headers("reviewer@test.local", "Admin@12345")
    answer = client.post(
        f"/api/prescriptions/overrides/{seen('reviewer')[0]['id']}/review",
        headers=headers,
        json={"decision": "rejected", "note": "Faltou informar a função renal."},
    )
    assert answer.status_code == 200, answer.text
    assert seen("reviewer") == []
    assert seen("requester")[0]["review_note"] == "Faltou informar a função renal."


def _waiting(db_session, requester_id: int, **audited) -> DecisionOverrideModel:
    audit = _audit(db_session, user_id=requester_id, **audited)
    item = DecisionOverrideModel(
        prescription_audit_id=audit.id, requested_by_user_id=requester_id, status=PENDING,
        reason="Justificativa fictícia com detalhe.",
    )  # fmt: skip
    db_session.add(item)
    return item


def test_a_long_queue_hides_neither_what_i_can_answer_nor_what_i_asked(
    db_session, create_test_user, monkeypatch
) -> None:
    monkeypatch.setattr("app.services.decision_override_service.LIST_LIMIT", 3)
    patient = PatientModel(name="Paciente fictício", age=40, weight_kg=70)
    db_session.add(patient)
    me, other = (
        create_test_user(email=f"{name}@test.local", role=UserRole.MEDICO)
        for name in ("me", "other")
    )
    db_session.flush()
    for person in (me, other):
        db_session.add(
            PatientAccessGrantModel(
                patient_id=patient.id, user_id=person.id, reason="Vínculo fictício.",
                institution_id=patient.institution_id, capability="prescription.override",
                purpose="treatment",
            )
        )  # fmt: skip
    of = {"patient_id": patient.id}
    for _ in range(4):
        _waiting(db_session, other.id, role="farmaceutico", **of)
    for_me = [_waiting(db_session, other.id, **of) for _ in range(4)]
    mine = _waiting(db_session, me.id, **of)
    db_session.commit()

    listed = DecisionOverrideService(db_session).listing(me)
    assert [item["id"] for item in listed] == [*(item.id for item in for_me[:3]), mine.id]


def test_two_reviewers_at_once_leave_one_answer(
    concurrent_database, client, db_session, create_test_user, auth_headers, monkeypatch
) -> None:
    people = [
        create_test_user(email=f"{name}@test.local", role=UserRole.MEDICO)
        for name in ("requester", "first", "second")
    ]
    item = _waiting(db_session, people[0].id)
    db_session.commit()
    override_id = item.id
    headers = [auth_headers(f"{name}@test.local", "Admin@12345") for name in ("first", "second")]
    together, review = Barrier(2), DecisionOverrideService.review

    def after_both_read(self, **values):
        # Sem trava, os dois chegam aqui com a solicitação ainda pendente.
        with suppress(BrokenBarrierError):
            together.wait(timeout=5)
        return review(self, **values)

    monkeypatch.setattr(DecisionOverrideService, "review", after_both_read)

    def answer(number: int) -> int:
        return client.post(
            f"/api/prescriptions/overrides/{override_id}/review",
            headers=headers[number],
            json={
                "decision": ("rejected", "approved")[number],
                "note": "Avaliação fictícia completa.",
            },
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(answer, range(2))) == [200, 409]


@pytest.mark.parametrize(
    "schema", [MedicationCreate, MedicationUpdate, InstitutionalClinicalProtocolVersionCreate]
)
def test_the_second_reviewer_must_be_a_role_that_exists(schema) -> None:
    # Um perfil escrito errado deixaria o pedido sem ninguém que pudesse responder.
    with pytest.raises(ValidationError) as refused:
        schema.model_validate({"second_reviewer_role": "cirurgiao", "brand_name": ""})
    assert "second_reviewer_role" in {error["loc"][0] for error in refused.value.errors()}
