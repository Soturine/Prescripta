from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from app.domain.clinical_state import (
    ABSENT_CODES,
    clinical_states,
    present_condition,
)


def age_in_years(birth_date: date | None, age: int | None, on: date | None = None) -> int | None:
    """A data de nascimento prevalece; quem só tem data de nascimento tem `age` vazio."""

    if birth_date is None:
        return age
    reference = on or date.today()
    before_birthday = (reference.month, reference.day) < (birth_date.month, birth_date.day)
    return reference.year - birth_date.year - before_birthday


class MissingWeightError(ValueError):
    """Sem peso não há como conferir dose por quilo, e supor um valor esconderia a lacuna."""


@dataclass(frozen=True)
class Patient:
    id: int | None
    name: str
    birth_date: date | None
    age: int | None
    weight_kg: float
    height_cm: float | None
    sex_for_dosing_calculation: str | None = None
    phone: str | None = None
    email: str | None = None
    mother_name: str | None = None
    allergies: list[str] = field(default_factory=list)
    comorbidities: list[str] = field(default_factory=list)
    current_medications: list[str] = field(default_factory=list)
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
    clinical_notes: str | None = None
    clinical_profile_reviewed_at: datetime | None = None
    clinical_profile_completeness_score: float = 0
    # Campos que alguém confirmou estarem vazios. Vazio sem confirmação é desconhecido.
    confirmed_absent: frozenset[str] = frozenset()
    # Preenchido por `ClinicalTermResolver`; os textos originais nunca são reescritos.
    term_aliases: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # O vocabulário tem códigos para "sem doença conhecida" e "sem informação". As regras
        # perguntam se há um achado, então aqui sobra só o achado; o estado fica em `states`.
        confirmed = set(self.confirmed_absent)
        for field_name, absent_code in ABSENT_CODES.items():
            value = getattr(self, field_name)
            if value == absent_code:
                confirmed.add(field_name)
            object.__setattr__(self, field_name, present_condition(field_name, value))
        object.__setattr__(self, "confirmed_absent", frozenset(confirmed))

    @property
    def states(self) -> dict[str, str]:
        return clinical_states(self)

    def _with_aliases(self, terms: list[str] | None) -> list[str]:
        known = [alias for term in terms or [] for alias in self.term_aliases.get(term, ())]
        return [*(terms or []), *known]

    @property
    def allergy_terms(self) -> list[str]:
        return self._with_aliases(self.allergies)

    @property
    def medication_terms(self) -> list[str]:
        return self._with_aliases(self.current_medications)

    @property
    def adverse_reaction_terms(self) -> list[str]:
        return self._with_aliases(self.adverse_reactions)

    @property
    def computed_age(self) -> int | None:
        return age_in_years(self.birth_date, self.age)

    @classmethod
    def from_record(cls, record: Any) -> "Patient":
        if record.weight_kg is None:
            raise MissingWeightError("Informe o peso do paciente antes de checar a prescrição.")
        return cls(
            id=record.id,
            name=record.name,
            birth_date=record.birth_date,
            age=record.age,
            weight_kg=record.weight_kg,
            height_cm=record.height_cm,
            sex_for_dosing_calculation=getattr(record, "sex_for_dosing_calculation", None),
            phone=getattr(record, "phone", None),
            email=getattr(record, "email", None),
            mother_name=getattr(record, "mother_name", None),
            allergies=list(record.allergies or []),
            comorbidities=list(record.comorbidities or []),
            current_medications=list(record.current_medications or []),
            renal_condition=record.renal_condition,
            hepatic_condition=record.hepatic_condition,
            cardiac_condition=record.cardiac_condition,
            gastrointestinal_history=record.gastrointestinal_history,
            hypertension=record.hypertension,
            diabetes=record.diabetes,
            pregnancy_or_lactation=record.pregnancy_or_lactation,
            mental_health_factors=list(getattr(record, "mental_health_factors", []) or []),
            reproductive_gynecologic_factors=list(
                getattr(record, "reproductive_gynecologic_factors", []) or []
            ),
            adverse_reactions=list(record.adverse_reactions or []),
            clinical_notes=record.clinical_notes,
            clinical_profile_reviewed_at=record.clinical_profile_reviewed_at,
            clinical_profile_completeness_score=record.clinical_profile_completeness_score or 0,
            confirmed_absent=frozenset(getattr(record, "confirmed_absent", None) or ()),
        )
