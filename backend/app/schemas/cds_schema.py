from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.prescription_schema import (
    AlertRead,
    ClinicalDecisionEnvelopeRead,
    MedicationDoseInputSchema,
)


class CDSPatientContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    age: int | None = Field(default=None, ge=0, le=130)
    weight_kg: float = Field(gt=0, le=400)
    height_cm: float | None = Field(default=None, gt=0, le=260)
    sex_for_dosing_calculation: str | None = None
    renal_condition: str | None = None
    hepatic_condition: str | None = None
    cardiac_condition: str | None = None
    gastrointestinal_history: str | None = None
    hypertension: bool | None = None
    diabetes: bool | None = None
    pregnancy_or_lactation: bool | None = None
    mental_health_factors: list[str] | None = None
    reproductive_gynecologic_factors: list[str] | None = None
    adverse_reactions: list[str] | None = None


class CDSMedicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    medication_id: int | None = Field(default=None, gt=0)
    active_ingredient: str | None = Field(default=None, min_length=2, max_length=160)
    dose_mg: float | None = Field(default=None, gt=0)
    frequency_per_day: int | None = Field(default=None, gt=0, le=24)
    route: str | None = Field(default=None, min_length=2, max_length=80)
    dose: MedicationDoseInputSchema | None = None
    duration_days: int | None = Field(default=None, gt=0, le=365)
    indication: str | None = Field(default=None, max_length=180)
    professional_notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_identity_and_dose(self) -> CDSMedicationRequest:
        if self.medication_id is None and not self.active_ingredient:
            raise ValueError("informe medication_id ou princípio ativo canônico")
        legacy = self.dose_mg is not None and self.frequency_per_day is not None and self.route
        if self.dose is None and not legacy:
            raise ValueError("informe dose estruturada ou todos os campos legados")
        if self.dose is not None and any(
            value is not None for value in (self.dose_mg, self.frequency_per_day)
        ):
            raise ValueError("não misture dose estruturada e dose legada")
        return self


class CDSPrescriptionCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient: CDSPatientContext
    medication_request: CDSMedicationRequest
    allergies: list[str] | None = None
    conditions: list[str] | None = None
    current_medications: list[str] | None = None
    # Aceitas por compatibilidade, mas nunca interpretadas pelo motor (PRE-03): a resposta declara
    # `observations_evaluation.status = not_evaluated` e emite card de aviso.
    observations: list[dict] = Field(default_factory=list, max_length=100)
    persist: bool = False

    def medications_in_play(self) -> list[str]:
        return list(self.current_medications or [])


class CDSPrescriptionCheckAmongOrders(CDSPrescriptionCheckRequest):
    """Pedido assinado junto com outros. Eles contam na interação e não preenchem a lista de uso."""

    other_orders: list[str] = Field(default_factory=list)

    def medications_in_play(self) -> list[str]:
        return [*super().medications_in_play(), *self.other_orders]


class CDSObservationsEvaluation(BaseModel):
    status: Literal["none_received", "not_evaluated"]
    received_count: int = Field(ge=0)
    evaluated_count: int = Field(default=0, ge=0)
    reason: str | None = None


class CDSCard(BaseModel):
    summary: str
    indicator: str
    detail: str
    source: dict = Field(default_factory=dict)


class CDSPrescriptionCheckResponse(BaseModel):
    decision: ClinicalDecisionEnvelopeRead
    coverage_status: str
    status: str
    risk_level: str
    alerts: list[AlertRead]
    cards: list[CDSCard]
    audit_id: str
    idempotency_key: str
    educational_notice: str
    observations_evaluation: CDSObservationsEvaluation = Field(
        default_factory=lambda: CDSObservationsEvaluation(status="none_received", received_count=0)
    )
