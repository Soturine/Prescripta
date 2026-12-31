from __future__ import annotations

from app.domain.clinical_state import ABSENT_CODES, denies
from app.integrations.mapping.assertion import assertion_from_text
from app.integrations.services.clinical_deduplication_service import ClinicalDeduplicationService
from app.services.controlled_vocabulary import (
    category_for_patient_field,
    normalize_clinical_code,
    normalize_clinical_terms,
)
from app.services.normalizer import normalize_text


class TerminologyMapper:
    def __init__(self) -> None:
        self.deduplication = ClinicalDeduplicationService()

    def medication(self, value: str) -> dict:
        return self.deduplication.deduplicate_medication(value).to_dict() | {
            "assertion": assertion_from_text("current_medications", value)
        }

    def condition(self, value: str) -> dict:
        mapped = self.deduplication.deduplicate_condition(value).to_dict()
        for field, absent in ABSENT_CODES.items():
            category = category_for_patient_field(field)
            denied = normalize_clinical_code(category, value) == absent or denies(field, value)
            if mapped["mapped_code"] is None and denied:
                mapped |= {"mapped_code": absent, "clinical_category": category}
        return mapped | {
            "assertion": assertion_from_text(
                "comorbidities", value, mapped_code=mapped["mapped_code"]
            )
        }

    def allergy(self, value: str) -> dict:
        normalized = normalize_text(value)
        medication = self.deduplication.deduplicate_medication(value)
        return {
            "original_value": value,
            "normalized_value": (
                medication.normalized_value if medication.confidence >= 0.85 else normalized
            ),
            "mapped_code": medication.mapped_code,
            "confidence": medication.confidence if medication.confidence >= 0.85 else 0.55,
            "requires_review": True,
            "assertion": assertion_from_text("allergies", value),
        }

    def mental_health(self, values: list[str]) -> list[str]:
        return normalize_clinical_terms("mental_health", values)

    def reproductive_gynecologic(self, values: list[str]) -> list[str]:
        return normalize_clinical_terms("reproductive_gynecologic", values)

    def clinical_code(self, category: str, value: str | None) -> str | None:
        return normalize_clinical_code(category, value)
