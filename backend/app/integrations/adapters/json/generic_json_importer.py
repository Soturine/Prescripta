from __future__ import annotations

import json

from app.integrations.adapters.errors import ImportFormatError, check_count, check_size
from app.integrations.mapping.internal_mapper import InternalMapper

# Campos em que um item do grupo pode trazer o nome.
_NAMES = {
    "allergies": ("name", "substance"),
    "conditions": ("name", "condition"),
    "current_medications": ("name", "medication"),
}


class GenericJsonImporter:
    source_type = "generic_json"

    def __init__(self) -> None:
        self.mapper = InternalMapper()

    def import_payload(self, payload: dict) -> list[dict]:
        self._check(payload)
        records: list[dict] = []
        patient = payload.get("patient")
        if isinstance(patient, dict):
            mapped_patient = self.mapper.patient(patient)
            mapped_patient["identifiers"] = self.mapper.identifiers(patient)
            records.append(
                {
                    "record_type": "patient",
                    "source_payload": patient,
                    "mapped_payload": mapped_patient,
                    "confidence": 0.75,
                }
            )
        for record_type, key, mapper in [
            ("allergy", "allergies", self.mapper.allergies),
            ("condition", "conditions", self.mapper.conditions),
            ("current_medication", "current_medications", self.mapper.medications),
        ]:
            for mapped in mapper(payload.get(key) or []):
                records.append(
                    {
                        "record_type": record_type,
                        "source_payload": {"value": mapped["original_value"]},
                        "mapped_payload": mapped,
                        "confidence": mapped["confidence"],
                    }
                )
        for key in ("observations", "documents"):
            for item in payload.get(key) or []:
                records.append(
                    {
                        "record_type": key[:-1],
                        "source_payload": item if isinstance(item, dict) else {"value": item},
                        "mapped_payload": item if isinstance(item, dict) else {"value": item},
                        "confidence": 0.55,
                    }
                )
        medication_request = payload.get("medication_request")
        if isinstance(medication_request, dict):
            name = medication_request.get("name") or medication_request.get("medication")
            if name is not None and not isinstance(name, str):
                raise ImportFormatError("O nome em medication_request deve ser um texto.")
            mapped = self.mapper.medications([name])[0] if name else medication_request
            records.append(
                {
                    "record_type": "medication_request",
                    "source_payload": medication_request,
                    "mapped_payload": mapped,
                    "confidence": mapped.get("confidence", 0.55)
                    if isinstance(mapped, dict)
                    else 0.55,
                }
            )
        return records

    def _check(self, payload: dict) -> None:
        check_size(json.dumps(payload, ensure_ascii=False))
        total = 0
        for key in (*_NAMES, "observations", "documents"):
            items = payload.get(key)
            if items is None:
                continue
            if not isinstance(items, list):
                raise ImportFormatError(f"O campo {key} deve ser uma lista.")
            total += len(items)
            for position, item in enumerate(items, start=1):
                named = isinstance(item, dict) and any(
                    isinstance(item.get(name), str) and item[name].strip()
                    for name in _NAMES.get(key, ())
                )
                if key in _NAMES and not (isinstance(item, str) or named):
                    raise ImportFormatError(
                        f"O item {position} de {key} deve ser um texto ou ter um nome."
                    )
        check_count(total)
        patient = payload.get("patient")
        if patient is not None and not isinstance(patient, dict):
            raise ImportFormatError("O campo patient deve ser um objeto.")
        identifiers = (patient or {}).get("identifiers") or (patient or {}).get("identifier") or []
        for item in identifiers if isinstance(identifiers, list) else [identifiers]:
            if not isinstance(item, dict):
                raise ImportFormatError("Cada identificador do paciente deve ser um objeto.")
