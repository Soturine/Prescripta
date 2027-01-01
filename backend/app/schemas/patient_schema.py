from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from app.domain.clinical_state import ClinicalListField, clinical_states
from app.domain.patient import age_in_years


def age_on_date(birth_date: date, clinical_date: date | None = None) -> int:
    return age_in_years(birth_date, None, clinical_date)


def _check_birth(birth_date: date | None, age: int | None) -> None:
    if birth_date is None:
        return
    calculated = age_on_date(birth_date)
    if calculated < 0:
        raise ValueError("A data de nascimento não pode estar no futuro.")
    if age is not None and age != calculated:
        raise ValueError("Idade divergente da data de nascimento na data clínica atual.")


class PatientBase(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    birth_date: date | None = None
    age: int | None = Field(default=None, ge=0, le=130)
    # Quem cadastra na recepção pode não ter o peso. A checagem de prescrição o exige.
    weight_kg: float | None = Field(default=None, gt=0, le=400)
    height_cm: float | None = Field(default=None, gt=0, le=260)
    sex_for_dosing_calculation: Literal["male", "female"] | None = None
    phone: str | None = Field(default=None, max_length=80)
    email: str | None = Field(default=None, max_length=220)
    mother_name: str | None = Field(default=None, max_length=160)
    allergies: list[str] = Field(default_factory=list)
    comorbidities: list[str] = Field(default_factory=list)
    current_medications: list[str] = Field(default_factory=list)
    renal_condition: str | None = Field(default=None, max_length=120)
    hepatic_condition: str | None = Field(default=None, max_length=120)
    cardiac_condition: str | None = Field(default=None, max_length=120)
    gastrointestinal_history: str | None = Field(default=None, max_length=160)
    # `None` é "não informado"; `False` é ausência confirmada.
    hypertension: bool | None = None
    diabetes: bool | None = None
    pregnancy_or_lactation: bool | None = None
    mental_health_factors: list[str] = Field(default_factory=list)
    reproductive_gynecologic_factors: list[str] = Field(default_factory=list)
    adverse_reactions: list[str] = Field(default_factory=list)
    clinical_notes: str | None = None
    # Listas que alguém confirmou estarem vazias ("sem alergias conhecidas").
    confirmed_absent: list[ClinicalListField] = Field(default_factory=list)


class PatientCreate(PatientBase):
    @model_validator(mode="after")
    def ensure_age_or_birth_date(self) -> "PatientCreate":
        if self.age is None and self.birth_date is None:
            raise ValueError("Informe idade ou data de nascimento.")
        _check_birth(self.birth_date, self.age)
        return self


class PatientUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    birth_date: date | None = None
    age: int | None = Field(default=None, ge=0, le=130)
    weight_kg: float | None = Field(default=None, gt=0, le=400)
    height_cm: float | None = Field(default=None, gt=0, le=260)
    sex_for_dosing_calculation: Literal["male", "female"] | None = None
    phone: str | None = Field(default=None, max_length=80)
    email: str | None = Field(default=None, max_length=220)
    mother_name: str | None = Field(default=None, max_length=160)
    allergies: list[str] | None = None
    comorbidities: list[str] | None = None
    current_medications: list[str] | None = None
    renal_condition: str | None = Field(default=None, max_length=120)
    hepatic_condition: str | None = Field(default=None, max_length=120)
    cardiac_condition: str | None = Field(default=None, max_length=120)
    gastrointestinal_history: str | None = Field(default=None, max_length=160)
    hypertension: bool | None = None
    diabetes: bool | None = None
    pregnancy_or_lactation: bool | None = None
    mental_health_factors: list[str] | None = None
    reproductive_gynecologic_factors: list[str] | None = None
    adverse_reactions: list[str] | None = None
    clinical_notes: str | None = None
    confirmed_absent: list[ClinicalListField] | None = None
    expected_revision: str | None = Field(
        default=None,
        max_length=64,
        description="`revision` lida antes de editar. Se o cadastro mudou depois, responde 409.",
    )

    @model_validator(mode="after")
    def reject_divergent_age(self) -> "PatientUpdate":
        _check_birth(self.birth_date, self.age)
        return self


class PatientIdentifierCreate(BaseModel):
    identifier_type: str = Field(min_length=2, max_length=80)
    identifier_value: str = Field(min_length=2, max_length=160)
    issuing_system: str | None = Field(default=None, max_length=160)
    is_primary: bool = False


class PatientIdentifierRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    identifier_type: str
    issuing_system: str | None = None
    display_masked: str
    is_primary: bool


class PatientRead(PatientBase):
    # Mostra o que está gravado. Quem confere é a escrita: recusar aqui derrubaria a lista toda.
    model_config = ConfigDict(from_attributes=True)

    id: int
    revision: str
    clinical_profile_reviewed_at: datetime | None = None
    clinical_profile_completeness_score: float = 0
    clinical_profile_badge: str = "Perfil clínico incompleto"

    identifiers: list[PatientIdentifierRead] = Field(default_factory=list)
    possible_duplicate_matches: list[dict] = Field(default_factory=list)

    @model_validator(mode="after")
    def birth_date_wins(self) -> "PatientRead":
        # A idade gravada envelhece; com a data, ela se calcula na hora.
        if self.birth_date is not None:
            calculated = age_on_date(self.birth_date)
            self.age = calculated if calculated >= 0 else None
        return self

    @computed_field
    @property
    def clinical_states(self) -> dict[str, str]:
        return clinical_states(self)


class QuickTriageRequest(BaseModel):
    renal_condition: bool | str | None = None
    hepatic_condition: bool | str | None = None
    cardiac_condition: bool | str | None = None
    hypertension: bool | None = None
    diabetes: bool | None = None
    pregnancy_or_lactation: bool | None = None
    mental_health_factors: list[str] = Field(default_factory=list)
    reproductive_gynecologic_factors: list[str] = Field(default_factory=list)
    gastrointestinal_history: bool | str | None = None
    adverse_reactions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    current_medications: list[str] = Field(default_factory=list)
    clinical_notes: str | None = None
    condition_to_review: str | None = None
    confirmed_absent: list[ClinicalListField] = Field(default_factory=list)


class PatientPsychologicalContextUpdate(BaseModel):
    purpose: Literal["treatment", "care_coordination"]
    medication_safety_factors: list[str] = Field(default_factory=list, max_length=40)
    confidential_notes: str | None = Field(default=None, max_length=10_000)
    consent_status: Literal["recorded", "waived_by_policy", "policy_required"]
    policy_reference: str | None = Field(default=None, max_length=160)


class PatientPsychologicalContextRead(PatientPsychologicalContextUpdate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    updated_by_user_id: int
    created_at: datetime
    updated_at: datetime


class PatientFunctionalProfileBase(BaseModel):
    drives_regularly: bool | None = None
    professional_driver: bool | None = None
    operates_machinery: bool | None = None
    works_at_height: bool | None = None
    fall_risk_activity: bool | None = None
    night_shift: bool | None = None
    caregiver_responsibility: bool | None = None
    high_attention_activity: bool | None = None
    frequent_alcohol_use: bool | None = None
    history_of_falls: bool | None = None
    low_tolerance_to_sedation_or_dizziness: bool | None = None
    source: str = Field(default="manual", max_length=80)
    notes: str | None = None


class PatientFunctionalProfileUpdate(PatientFunctionalProfileBase):
    last_reviewed_at: datetime | None = None


class PatientFunctionalProfileRead(PatientFunctionalProfileBase):
    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    patient_id: int
    last_reviewed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    unknown_fields: list[str] = Field(default_factory=list)
    educational_notice: str = (
        "Perfil funcional demonstrativo; dados desconhecidos geram alerta geral, não bloqueio."
    )
