from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.dose_units import convert_value
from app.schemas.counseling_schema import MedicationCounselingSummaryRead

# Limite técnico contra erro de digitação, não regra clínica.
MAX_DURATION_DAYS = 3650


class MedicationDoseInputSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal = Field(gt=0)
    amount_unit: str = Field(min_length=1, max_length=40)
    administration_kind: Literal["bolus", "intermittent", "continuous", "prn"] = (
        "intermittent"
    )
    concentration_value: Decimal | None = Field(default=None, gt=0)
    concentration_unit: str | None = Field(default=None, max_length=40)
    volume: Decimal | None = Field(default=None, gt=0)
    volume_unit: str | None = Field(default=None, max_length=40)
    rate_value: Decimal | None = Field(default=None, gt=0)
    rate_unit: str | None = Field(default=None, max_length=40)
    frequency_per_day: int | None = Field(default=None, gt=0, le=96)
    interval_value: Decimal | None = Field(default=None, gt=0)
    interval_unit: str | None = Field(default=None, max_length=20)
    duration_value: Decimal | None = Field(default=None, gt=0)
    duration_unit: str | None = Field(default=None, max_length=20)
    route: str | None = Field(default=None, max_length=80)
    site: str | None = Field(default=None, max_length=120)
    procedure_context: str | None = Field(default=None, max_length=160)
    prn: bool = False
    max_administrations_per_day: int | None = Field(default=None, gt=0, le=96)
    source_id: str | None = Field(default=None, max_length=160)
    source_version: str | None = Field(default=None, max_length=80)
    precision: str = Field(default="0.0001", max_length=20)
    rounding_policy: str = Field(default="prescripta-half-even-v1", max_length=80)

    @model_validator(mode="after")
    def validate_dimension(self) -> "MedicationDoseInputSchema":
        for value, unit, label in (
            (self.concentration_value, self.concentration_unit, "concentração"),
            (self.volume, self.volume_unit, "volume"),
            (self.rate_value, self.rate_unit, "taxa"),
            (self.interval_value, self.interval_unit, "intervalo"),
            (self.duration_value, self.duration_unit, "duração"),
        ):
            if (value is None) != (unit is None):
                raise ValueError(f"{label} exige valor e unidade")
        if self.duration_value is not None:
            days = convert_value(self.duration_value, self.duration_unit, "day")
            if days is not None and days > MAX_DURATION_DAYS:
                raise ValueError("duração acima de dez anos: confira o valor e a unidade")
        if self.administration_kind == "continuous" and self.rate_value is None:
            raise ValueError("infusão contínua exige taxa explícita")
        if self.prn and self.administration_kind != "prn":
            raise ValueError("marcação PRN exige administration_kind=prn")
        if self.administration_kind == "prn" and self.frequency_per_day is not None:
            raise ValueError("PRN não aceita frequência programada")
        if (
            self.administration_kind == "intermittent"
            and self.frequency_per_day is None
            and self.interval_value is None
        ):
            raise ValueError("administração intermitente exige frequência ou intervalo")
        return self


class PrescriptionCheckRequest(BaseModel):
    # Campo desconhecido é recusado: ignorar uma dose ou duração mal escrita mudaria a conferência.
    model_config = ConfigDict(extra="forbid")

    patient_id: int = Field(gt=0)
    medication_id: int = Field(gt=0)
    dose: MedicationDoseInputSchema
    indication: str | None = Field(default=None, max_length=180)
    professional_notes: str | None = None
    contextual_activity_answer: str | None = Field(default=None, max_length=40)
    protocol_version_id: int | None = Field(default=None, gt=0)
    condition_codes: list[str] = Field(default_factory=list, max_length=20)
    second_review_id: int | None = Field(default=None, gt=0)


class AlertRead(BaseModel):
    code: str
    title: str
    description: str
    severity: str
    recommendation: str


class MissingDataMode(BaseModel):
    incomplete_history: bool
    message: str
    limitation_summary: str
    missing_data: list[str] = Field(default_factory=list)
    does_not_block_flow: bool = True


class ContextualQuestion(BaseModel):
    should_ask: bool
    question: str | None = None
    options: list[str] = Field(default_factory=lambda: ["Sim", "Não", "Não informado"])
    reason: str | None = None


class FunctionalContextSummary(BaseModel):
    profile_known: bool
    unknown_fields: list[str] = Field(default_factory=list)
    personalized_warnings: list[str] = Field(default_factory=list)
    generic_warnings: list[str] = Field(default_factory=list)
    question: ContextualQuestion


class PatientCounselingResponse(BaseModel):
    summary: MedicationCounselingSummaryRead | None = None
    orientation_points: list[str] = Field(default_factory=list)
    red_flags: list[str] = Field(default_factory=list)
    source_label: str | None = None
    review_status: str | None = None
    generated_by_ai: bool = False
    requires_review: bool = True
    functional_context: FunctionalContextSummary
    missing_data_mode: MissingDataMode
    educational_notice: str = (
        "Resumo prático demonstrativo; não substitui bula completa nem decisão profissional."
    )


class ClinicalCoverageRead(BaseModel):
    status: str
    sufficient: bool
    evaluated: list[str] = Field(default_factory=list)
    not_evaluated: list[dict[str, str]] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)


class ClinicalFindingRead(BaseModel):
    code: str
    title: str
    description: str
    severity: str
    module: str
    recommendation: str
    source_ids: list[str] = Field(default_factory=list)
    rule_version: str | None = None
    validation_status: str
    hard_block: bool = False


class ClinicalDecisionEnvelopeRead(BaseModel):
    schema_version: str
    decision_status: str
    prescription_status: str
    highest_severity: str
    coverage: ClinicalCoverageRead
    findings: list[ClinicalFindingRead] = Field(default_factory=list)
    required_actions: list[str] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)
    rule_versions: list[str] = Field(default_factory=list)
    source_snapshot: list[dict] = Field(default_factory=list)
    override_policy: dict = Field(default_factory=dict)
    human_review_required: bool
    evaluated_at: str
    correlation_id: str
    recommendation: str


class PrescriptionCheckResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    decision: ClinicalDecisionEnvelopeRead
    coverage_status: str
    alerts: list[AlertRead]
    audit_id: int
    dose_summary: dict
    compatibility: dict
    patient_factors_considered: list[str]
    medication_factors_considered: list[str]
    rag_evidence: list[dict] = Field(default_factory=list)
    clinical_context_graph: dict
    alternatives: list[dict] = Field(default_factory=list)
    patient_counseling: PatientCounselingResponse | None = None
    missing_data_mode: MissingDataMode | None = None
    contextual_question: ContextualQuestion | None = None
    patient_knowledge_bundle: dict = Field(default_factory=dict)
    clinical_view: dict = Field(default_factory=dict)
    technical_details: dict = Field(default_factory=dict)
    dose_intelligence: dict = Field(default_factory=dict)
    psychotropic_safety: list[dict] = Field(default_factory=list)
    prescribing_policy: dict = Field(default_factory=dict)


class DecisionOverrideRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=2000)


class DecisionOverrideReviewRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str = Field(min_length=10, max_length=2000)


class DecisionOverrideRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    prescription_audit_id: int
    requested_by_user_id: int
    reason: str
    status: str
    reviewed_by_user_id: int | None = None
    review_decision: str | None = None
    review_note: str | None = None
    requested_at: datetime
    reviewed_at: datetime | None = None


class DecisionOverrideItem(BaseModel):
    """O que o segundo revisor precisa para decidir, ou a resposta que o solicitante espera."""

    id: int
    status: str
    mine: bool
    requested_by: str
    requested_at: datetime
    reason: str
    patient_id: int
    patient_name: str
    medication_name: str
    risk_level: str
    findings: list[str]
    review_note: str | None


class PrescriptionExplainResponse(BaseModel):
    provider: str
    model: str | None
    used_fallback: bool
    simple_explanation: str
    technical_summary: str
    review_questions: list[str]
    educational_notice: str
    prescription_status: str
    risk_level: str
    critical_alert_codes: list[str]
    missing_patient_data: list[str] = Field(default_factory=list)
    rag_sources: list[str] = Field(default_factory=list)
    how_to_explain_to_patient: str | None = None


class PrescriptionExplainByAuditRequest(BaseModel):
    audit_id: int = Field(gt=0)
