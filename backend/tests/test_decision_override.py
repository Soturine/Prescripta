import pytest

from app.database.models import PatientAccessGrantModel, PatientModel, PrescriptionAuditModel
from app.domain.user import UserRole
from app.services.decision_override_service import (
    DecisionOverrideError,
    DecisionOverrideService,
)


def _audit(db_session, *, user_id: int, severity: str = "moderado"):
    audit = PrescriptionAuditModel(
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
                "second_reviewer_role": "medico",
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
