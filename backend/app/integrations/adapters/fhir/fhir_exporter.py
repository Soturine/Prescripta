"""Do cadastro do Prescripta para recursos FHIR R4. Só leitura e só o que a equipe já registrou.

O que não foi informado não vira "não tem": sai como aviso no pacote, nunca como lista vazia muda.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from typing import Any
from uuid import uuid4

from app.core.version import APP_VERSION
from app.database.models import PatientModel

FHIR_VERSION = "4.0.1"
FHIR_JSON = "application/fhir+json"
Resource = dict[str, Any]

_CLINICAL = "http://terminology.hl7.org/CodeSystem"
# Tipo do recurso: campo do cadastro e sistema do estado clínico, quando o recurso tem um.
LISTS: dict[str, tuple[str, str | None]] = {
    "AllergyIntolerance": ("allergies", f"{_CLINICAL}/allergyintolerance-clinical"),
    "Condition": ("comorbidities", f"{_CLINICAL}/condition-clinical"),
    "MedicationStatement": ("current_medications", None),
}
_SUBJECT = {"AllergyIntolerance": "patient"}


def patient_resource(patient: PatientModel) -> Resource:
    """Telefone, e-mail, nome da mãe e documentos ficam de fora: quem recebe não precisa deles."""

    resource: Resource = {
        "resourceType": "Patient",
        "id": str(patient.id),
        "name": [{"text": patient.name}],
    }
    if patient.birth_date:
        resource["birthDate"] = patient.birth_date.isoformat()
    return resource


def list_resources(kind: str, patient: PatientModel) -> list[Resource]:
    field, status_system = LISTS[kind]
    reference = {"reference": f"Patient/{patient.id}"}
    found = []
    for text in dict.fromkeys(getattr(patient, field) or []):
        # Estável enquanto o texto não muda: quem recebe reconhece o mesmo item na próxima leitura.
        name = hashlib.sha256(f"{kind}|{text}".encode()).hexdigest()[:16]
        resource: Resource = {
            "resourceType": kind,
            "id": f"{patient.id}-{name}",
            _SUBJECT.get(kind, "subject"): reference,
        }
        if status_system:
            resource["clinicalStatus"] = {"coding": [{"system": status_system, "code": "active"}]}
            resource["code"] = {"text": text}
        else:
            resource["status"] = "active"
            resource["medicationCodeableConcept"] = {"text": text}
        found.append(resource)
    return found


def list_notice(kind: str, patient: PatientModel) -> Resource | None:
    """Lista vazia tem dois sentidos. Este aviso diz qual é."""

    field, _ = LISTS[kind]
    if getattr(patient, field):
        return None
    if field in (patient.confirmed_absent or []):
        return outcome("information", "informational", "Confirmado: nenhum registro.")
    return outcome("warning", "incomplete", "Não informado. Vazio não quer dizer nenhum.")


def outcome(severity: str, code: str, text: str) -> Resource:
    return {
        "resourceType": "OperationOutcome",
        "issue": [{"severity": severity, "code": code, "diagnostics": text}],
    }


def searchset(
    base: str,
    resources: Iterable[Resource],
    *,
    links: dict[str, str],
    total: int | None = None,
    notice: Resource | None = None,
) -> Resource:
    entries = [
        {
            "fullUrl": f"{base}/{item['resourceType']}/{item['id']}",
            "resource": item,
            "search": {"mode": "match"},
        }
        for item in resources
    ]
    if notice:
        entries.append(
            {"fullUrl": uuid4().urn, "resource": notice, "search": {"mode": "outcome"}}
        )
    bundle: Resource = {
        "resourceType": "Bundle",
        "type": "searchset",
        "link": [{"relation": name, "url": url} for name, url in links.items()],
    }
    if total is not None:
        bundle["total"] = total
    if entries:
        bundle["entry"] = entries
    return bundle


def capability_statement(base: str) -> Resource:
    def searchable(kind: str, parameter: str, target: str) -> Resource:
        return {
            "type": kind,
            "interaction": [{"code": "search-type"}],
            "searchParam": [{"name": parameter, "type": target}],
        }

    return {
        "resourceType": "CapabilityStatement",
        "status": "draft",
        "experimental": True,
        "date": "2026-12-31",
        "kind": "instance",
        "software": {"name": "Prescripta", "version": APP_VERSION},
        "implementation": {
            "description": "Subconjunto de leitura para demonstração, sem conformidade declarada.",
            "url": base,
        },
        "fhirVersion": FHIR_VERSION,
        "format": ["json"],
        "rest": [
            {
                "mode": "server",
                "security": {
                    "description": "Código de conexão no cabeçalho Authorization, com escopos."
                },
                "resource": [
                    {
                        "type": "Patient",
                        "interaction": [{"code": "read"}, {"code": "search-type"}],
                        "searchParam": [{"name": "_id", "type": "token"}],
                    },
                    *(searchable(kind, "patient", "reference") for kind in LISTS),
                ],
            }
        ],
    }
