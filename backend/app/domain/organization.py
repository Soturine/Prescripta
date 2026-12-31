"""Organização, plano e módulos.

O plano responde "esta organização contratou isto?". A capacidade responde "esta pessoa pode fazer
isto?". As duas precisam valer; nenhuma substitui a outra. Os planos são exemplos configuráveis, sem
preço.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class OrganizationStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"
    DELETION_REQUESTED = "deletion_requested"
    PURGED = "purged"


class OrganizationKind(StrEnum):
    PSYCHOLOGY = "psychology"
    PHYSIOTHERAPY = "physiotherapy"
    SPEECH_THERAPY = "speech_therapy"
    NUTRITION = "nutrition"
    DENTISTRY = "dentistry"
    MEDICAL = "medical"
    MULTIPROFESSIONAL = "multiprofessional"
    PHARMACY = "pharmacy"
    RESEARCH = "research"
    EDUCATION = "education"


class Module(StrEnum):
    SCHEDULING = "scheduling"
    RECORDS = "records"
    PORTAL = "portal"
    FINANCE = "finance"
    STOCK = "stock"
    MEDICATION_SAFETY = "medication_safety"
    PHARMACY = "pharmacy"
    EVIDENCE = "evidence"
    RESEARCH = "research"
    AI = "ai"


class Limit(StrEnum):
    USERS = "users"
    PATIENTS = "patients"
    DOCUMENT_STORAGE_MB = "document_storage_mb"


MODULE_REQUIRES: dict[Module, tuple[Module, ...]] = {
    Module.PORTAL: (Module.SCHEDULING,),
    Module.FINANCE: (Module.SCHEDULING,),
    Module.MEDICATION_SAFETY: (Module.RECORDS,),
    Module.PHARMACY: (Module.RECORDS, Module.MEDICATION_SAFETY),
    Module.RESEARCH: (Module.EVIDENCE,),
}


@dataclass(frozen=True)
class Plan:
    modules: frozenset[Module]
    # Limite ausente significa sem limite.
    limits: dict[Limit, int]


PLANS: dict[str, Plan] = {
    "practice": Plan(
        frozenset({Module.SCHEDULING, Module.RECORDS, Module.PORTAL, Module.FINANCE}),
        {Limit.USERS: 5, Limit.PATIENTS: 500, Limit.DOCUMENT_STORAGE_MB: 500},
    ),
    "clinic": Plan(
        frozenset(
            {
                Module.SCHEDULING,
                Module.RECORDS,
                Module.MEDICATION_SAFETY,
                Module.PHARMACY,
                Module.EVIDENCE,
                Module.PORTAL,
                Module.FINANCE,
                Module.STOCK,
            }
        ),
        {Limit.USERS: 40, Limit.PATIENTS: 10_000, Limit.DOCUMENT_STORAGE_MB: 10_000},
    ),
    "complete": Plan(frozenset(Module), {}),
}


class OrganizationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def effective_modules(plan: str, overrides: dict[str, bool] | None) -> frozenset[Module]:
    """Plano desconhecido não libera nada. Módulo sem o que ele exige também não vale."""

    chosen = set(PLANS[plan].modules) if plan in PLANS else set()
    for name, enabled in (overrides or {}).items():
        if name in Module:
            (chosen.add if enabled else chosen.discard)(Module(name))
    changed = True
    while changed:
        orphans = {
            module for module in chosen if not set(MODULE_REQUIRES.get(module, ())) <= chosen
        }
        chosen -= orphans
        changed = bool(orphans)
    return frozenset(chosen)


def effective_limits(plan: str, overrides: dict[str, int | None] | None) -> dict[str, int]:
    limits: dict[str, int | None] = {
        key.value: value for key, value in (PLANS[plan].limits if plan in PLANS else {}).items()
    }
    limits.update({key: value for key, value in (overrides or {}).items() if key in Limit})
    return {key: value for key, value in limits.items() if value is not None}


class Access(StrEnum):
    FULL = "full"
    READ_ONLY = "read_only"
    CLOSED = "closed"


def access_for(status: str, today: date, *limits: date | None) -> Access:
    """Suspender nunca esconde o prontuário de quem já podia lê-lo; só arquivar fecha a entrada.

    `limits` são os últimos dias com gravação: o fim do período de avaliação e o da assinatura.
    """

    if status == OrganizationStatus.ACTIVE:
        ended = any(limit is not None and today > limit for limit in limits)
        return Access.READ_ONLY if ended else Access.FULL
    if status in {OrganizationStatus.SUSPENDED, OrganizationStatus.DELETION_REQUESTED}:
        return Access.READ_ONLY
    return Access.CLOSED


# O que quem opera a plataforma, ou a própria administração, pode mudar a partir de cada estado.
TRANSITIONS: dict[OrganizationStatus, frozenset[OrganizationStatus]] = {
    OrganizationStatus.ACTIVE: frozenset(
        {
            OrganizationStatus.SUSPENDED,
            OrganizationStatus.ARCHIVED,
            OrganizationStatus.DELETION_REQUESTED,
        }
    ),
    OrganizationStatus.SUSPENDED: frozenset(
        {
            OrganizationStatus.ACTIVE,
            OrganizationStatus.ARCHIVED,
            OrganizationStatus.DELETION_REQUESTED,
        }
    ),
    OrganizationStatus.ARCHIVED: frozenset(
        {OrganizationStatus.ACTIVE, OrganizationStatus.DELETION_REQUESTED}
    ),
    OrganizationStatus.DELETION_REQUESTED: frozenset(
        {
            OrganizationStatus.ACTIVE,
            OrganizationStatus.SUSPENDED,
            OrganizationStatus.ARCHIVED,
        }
    ),
    OrganizationStatus.PURGED: frozenset(),
}
