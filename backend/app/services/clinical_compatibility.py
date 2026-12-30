"""Resumo de compatibilidade, derivado da decisão final e nunca calculado ao lado dela.

Até a 1.2.1 o nível vinha do motor de regras, antes de dose, psicotrópicos e política: uma decisão
bloqueada ou sem dados podia aparecer como compatibilidade alta.
"""

from __future__ import annotations

from app.domain.alert import RiskLevel
from app.domain.clinical_decision import ClinicalDecisionEnvelope, DecisionStatus
from app.domain.medication import Medication
from app.domain.patient import Patient


def describe_compatibility(
    patient: Patient, medication: Medication, decision: ClinicalDecisionEnvelope
) -> dict:
    severities = [finding.severity for finding in decision.findings]
    if decision.decision_status == DecisionStatus.BLOCKED:
        level, score = "baixa", 20
    elif RiskLevel.HIGH in severities or severities.count(RiskLevel.MODERATE) >= 2:
        level, score = "moderada", 55
    elif decision.decision_status == DecisionStatus.EVALUATED_NO_ISSUE:
        level, score = "alta", 85
    else:
        level, score = "moderada", 65
    return {
        "level": level,
        "score": score,
        "patient_factors_considered": _patient_factors(patient),
        "medication_factors_considered": _medication_factors(medication),
        "reasons": [finding.title for finding in decision.findings[:5]],
        "review_required": decision.human_review_required,
        "coverage_status": decision.coverage.status.value,
        "educational_notice": "Compatibilidade demonstrativa; requer revisão profissional.",
    }


def _patient_factors(patient: Patient) -> list[str]:
    factors = [
        patient.renal_condition,
        patient.hepatic_condition,
        patient.cardiac_condition,
        patient.gastrointestinal_history,
        "hipertensão" if patient.hypertension else None,
        "diabetes" if patient.diabetes else None,
        *(patient.mental_health_factors or []),
        *(patient.reproductive_gynecologic_factors or []),
        *(patient.adverse_reactions or []),
    ]
    return [factor for factor in factors if factor]


def _medication_factors(medication: Medication) -> list[str]:
    factors = [
        "cautela renal" if medication.renal_caution else None,
        "cautela hepática" if medication.hepatic_caution else None,
        "cautela cardíaca" if medication.cardiac_caution else None,
        "cautela gastrointestinal" if medication.gastrointestinal_caution else None,
        "cautela em idosos" if medication.elderly_caution else None,
        f"princípio ativo: {medication.active_ingredient}",
        f"jurisdição da fonte: {medication.source_jurisdiction}",
        f"fonte: {medication.evidence_source_type}",
        f"validação: {medication.validation_status}",
        "uso contínuo" if medication.continuous_use else None,
        "monitoramento necessário" if medication.monitoring_required else None,
        medication.mechanism_of_action,
        f"eliminação renal: {medication.renal_elimination_level}",
        f"metabolização hepática: {medication.hepatic_metabolism_level}",
        *(medication.cyp_interactions or []),
        *(medication.neuropsychiatric_cautions or []),
        *(medication.reproductive_cautions or []),
        *(medication.organs_involved or []),
    ]
    return [factor for factor in factors if factor]
