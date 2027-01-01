from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.domain.alert import PrescriptionStatus, RiskLevel
from app.domain.clinical_decision import (
    ClinicalCoverage,
    ClinicalDecisionEnvelope,
    ClinicalFinding,
    CoverageStatus,
    DecisionStatus,
)
from app.domain.medication import Medication
from app.domain.patient import Patient
from app.domain.prescription import PrescriptionInput
from app.services.clinical_decision_orchestrator import (
    DOSE_BLOCKING_STATUSES,
    ClinicalDecisionOrchestrator,
)
from tests.doses import mg_dose


def patient(*, current_medications: list[str] | None = None) -> Patient:
    return Patient(
        id=1,
        name="Paciente fictício",
        birth_date=None,
        age=35,
        weight_kg=70,
        height_cm=170,
        allergies=[],
        comorbidities=[],
        current_medications=current_medications or [],
    )


def medication(**overrides: object) -> Medication:
    values: dict[str, object] = {
        "id": 1,
        "brand_name": "Medicamento fictício",
        "active_ingredient": "substancia teste",
        "therapeutic_class": "classe teste",
        "max_daily_dose_mg": 1000,
        "allowed_routes": ["oral"],
        "contraindications": [],
        "validation_status": "validated",
        "knowledge_source": "Fonte validada de teste",
        "dose_rule_validation_status": "validated",
        "dose_source_refs": ["dose:test:v1"],
        "policy_validation_status": "validated",
        "policy_source_refs": ["policy:test:v1"],
        "policy_version": "policy:test:v1",
    }
    values.update(overrides)
    return Medication(**values)


def user(*, role: str = "medico") -> SimpleNamespace:
    return SimpleNamespace(
        role=role,
        specialty_code="medicina_geral",
        credential_verification_status="verified",
    )


def prescription(*, dose_mg: float = 100) -> PrescriptionInput:
    return PrescriptionInput(
        dose=mg_dose(dose_mg, 1, days=1),
    )


def evaluate(**kwargs: object):
    return ClinicalDecisionOrchestrator().evaluate(
        patient=kwargs.get("patient", patient()),
        medication=kwargs.get("medication", medication()),
        prescription=kwargs.get("prescription", prescription()),
        user=kwargs.get("user", user()),
        missing_context=kwargs.get("missing_context", []),
        rag_evidence=kwargs.get("rag_evidence", []),
    )


def test_evaluated_no_issue_requires_covered_sources_and_validated_rules() -> None:
    result = evaluate()

    assert result.envelope.decision_status == DecisionStatus.EVALUATED_NO_ISSUE
    assert result.envelope.coverage.status == CoverageStatus.COVERED
    assert result.envelope.prescription_status == PrescriptionStatus.RELEASED
    assert result.envelope.human_review_required is False
    assert "dentro da cobertura disponível" in result.envelope.recommendation


def test_pending_rule_never_produces_favorable_decision() -> None:
    result = evaluate(
        medication=medication(
            validation_status="demo",
            dose_rule_validation_status="pending_review",
            policy_validation_status="pending_review",
        )
    )

    assert result.envelope.coverage.status == CoverageStatus.RULE_PENDING_REVIEW
    assert result.envelope.decision_status == DecisionStatus.REVIEW_REQUIRED
    assert result.envelope.prescription_status == PrescriptionStatus.ATTENTION
    assert result.envelope.human_review_required is True


def test_missing_context_returns_abstention_instead_of_false_green() -> None:
    result = evaluate(missing_context=["alergias", "condição renal"])

    assert result.envelope.decision_status == DecisionStatus.INSUFFICIENT_DATA
    assert result.envelope.coverage.status == CoverageStatus.REQUIRED_CONTEXT_MISSING
    assert result.envelope.missing_data == ["alergias", "condição renal"]
    assert "Dados insuficientes" in result.envelope.recommendation


def test_expired_retrieved_source_prevents_favorable_decision() -> None:
    result = evaluate(
        rag_evidence=[
            {
                "source_id": "kb:expired:1",
                "validation_status": "expired",
                "version": "1",
            }
        ]
    )

    assert result.envelope.coverage.status == CoverageStatus.SOURCE_EXPIRED
    assert result.envelope.decision_status == DecisionStatus.INSUFFICIENT_COVERAGE


def test_critical_psychotropic_signal_blocks_aggregate_decision() -> None:
    result = evaluate(
        patient=patient(current_medications=["tranilcipromina"]),
        medication=medication(active_ingredient="sertralina"),
    )

    assert result.envelope.highest_severity == RiskLevel.CRITICAL
    assert result.envelope.decision_status == DecisionStatus.BLOCKED
    assert result.envelope.prescription_status == PrescriptionStatus.BLOCKED
    assert any(
        finding.code == "SEROTONERGIC_MAOI_COMBINATION"
        for finding in result.envelope.findings
    )


def test_policy_block_changes_aggregate_decision() -> None:
    result = evaluate(user=user(role="enfermagem"))

    assert result.prescribing_policy["status"] == "blocked_by_policy"
    assert result.envelope.decision_status == DecisionStatus.BLOCKED
    assert any(finding.module == "prescribing_policy" for finding in result.envelope.findings)


def test_admin_role_is_not_treated_as_a_clinical_prescriber() -> None:
    result = evaluate(user=user(role="admin"))

    assert result.prescribing_policy["status"] == "blocked_by_policy"
    assert result.envelope.decision_status == DecisionStatus.BLOCKED


def test_dose_above_maximum_blocks_aggregate_decision() -> None:
    result = evaluate(prescription=prescription(dose_mg=1001))

    assert result.envelope.decision_status == DecisionStatus.BLOCKED
    assert any(finding.code == "MAX_DAILY_DOSE_EXCEEDED" for finding in result.envelope.findings)


def test_non_blocking_finding_under_full_coverage_still_requires_review() -> None:
    """Dogfood (mutação manual, 2026-11): retirar `findings` da condição de revisão sobrevivia à
    suíte inteira; nenhum teste tinha achado não crítico com cobertura completa. Idoso com dose
    normal: só o fator de idade (não bloqueante) deve impedir a decisão favorável."""
    result = evaluate(patient=replace(patient(), age=70))

    assert result.envelope.coverage.status == CoverageStatus.COVERED
    assert [f.code for f in result.envelope.findings if f.hard_block] == []
    assert result.envelope.highest_severity != RiskLevel.CRITICAL
    assert result.envelope.decision_status == DecisionStatus.REVIEW_REQUIRED
    assert result.envelope.prescription_status == PrescriptionStatus.ATTENTION
    assert result.envelope.human_review_required is True


def test_envelope_rejects_favorable_decision_with_findings() -> None:
    moderate = ClinicalFinding(
        code="MODERATE_TEST",
        title="Moderado",
        description="Teste",
        severity=RiskLevel.MODERATE,
        module="test",
        recommendation="Revisar",
    )

    with pytest.raises(ValueError, match="achados clínicos"):
        ClinicalDecisionEnvelope(
            decision_status=DecisionStatus.EVALUATED_NO_ISSUE,
            prescription_status=PrescriptionStatus.RELEASED,
            highest_severity=RiskLevel.MODERATE,
            coverage=ClinicalCoverage(status=CoverageStatus.COVERED, evaluated=["test"]),
            findings=[moderate],
            required_actions=[],
            missing_data=[],
            rule_versions=[],
            source_snapshot=[],
            override_policy={},
            human_review_required=False,
            correlation_id="test",
            recommendation="Nenhum problema",
        )


@pytest.mark.parametrize("dose_status", sorted(DOSE_BLOCKING_STATUSES))
def test_dose_intelligence_block_alone_blocks_aggregate_decision(dose_status: str) -> None:
    """Dogfood (mutação manual, 2026-11): o teste acima também é bloqueado pelo RiskEngine
    (MAX_DAILY_DOSE_EXCEEDED), então remover todo caminho de bloqueio da Dose Intelligence
    sobrevivia à suíte inteira. Aqui a dose é normal para o RiskEngine (100 mg < 1000 mg) e só a
    Dose Intelligence acusa o máximo (por procedimento, cumulativo ou diário)."""
    orchestrator = ClinicalDecisionOrchestrator()
    real_dose_service = orchestrator.dose_service

    class ExceededDose:
        def evaluate(self, *args: object) -> SimpleNamespace:
            payload = real_dose_service.evaluate(*args).to_dict()
            payload["status"] = dose_status
            payload["alerts"] = [{"code": dose_status.upper(), "severity": "alto"}]
            return SimpleNamespace(to_dict=lambda: payload)

    orchestrator.dose_service = ExceededDose()
    result = orchestrator.evaluate(
        patient=patient(),
        medication=medication(),
        prescription=prescription(),
        user=user(),
        missing_context=[],
        rag_evidence=[],
    )

    assert not any(f.module == "risk_engine" for f in result.envelope.findings)
    assert result.envelope.decision_status == DecisionStatus.BLOCKED
    assert result.envelope.prescription_status == PrescriptionStatus.BLOCKED
    blocking = [f for f in result.envelope.findings if f.module == "dose_intelligence"]
    assert [(f.code, f.hard_block) for f in blocking] == [(dose_status.upper(), True)]


def test_envelope_rejects_favorable_critical_contradiction() -> None:
    critical = ClinicalFinding(
        code="CRITICAL_TEST",
        title="Crítico",
        description="Teste",
        severity=RiskLevel.CRITICAL,
        module="test",
        recommendation="Revisar",
        hard_block=True,
    )

    with pytest.raises(ValueError, match="severidade crítica"):
        ClinicalDecisionEnvelope(
            decision_status=DecisionStatus.EVALUATED_NO_ISSUE,
            prescription_status=PrescriptionStatus.RELEASED,
            highest_severity=RiskLevel.CRITICAL,
            coverage=ClinicalCoverage(status=CoverageStatus.COVERED, evaluated=["test"]),
            findings=[critical],
            required_actions=[],
            missing_data=[],
            rule_versions=[],
            source_snapshot=[],
            override_policy={},
            human_review_required=False,
            correlation_id="test",
            recommendation="favorável",
        )
