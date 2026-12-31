"""Conexão de outro sistema. Age em nome de quem a pediu e nunca enxerga mais do que essa pessoa."""

from __future__ import annotations

from enum import StrEnum

from app.domain.user import Capability

MAX_DAYS = 365


class ConnectionProblem(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class ConnectionScope(StrEnum):
    """Escrita dos escopos de recurso do SMART App Launch 2; os dois últimos são do Prescripta."""

    PATIENT = "user/Patient.rs"
    ALLERGY = "user/AllergyIntolerance.rs"
    CONDITION = "user/Condition.rs"
    MEDICATION = "user/MedicationStatement.rs"
    IMPORT = "import/Bundle.c"
    ORDER_SIGN = "cds/order-sign"


# O escopo é um teto. Quem perde a capacidade perde a conexão junto.
NEEDS: dict[ConnectionScope, Capability] = {
    ConnectionScope.PATIENT: Capability.PATIENT_READ,
    ConnectionScope.ALLERGY: Capability.PATIENT_READ,
    ConnectionScope.CONDITION: Capability.PATIENT_READ,
    ConnectionScope.MEDICATION: Capability.PATIENT_READ,
    ConnectionScope.IMPORT: Capability.RECONCILIATION_REVIEW,
    ConnectionScope.ORDER_SIGN: Capability.PRESCRIPTION_CHECK,
}


class ConnectionStatus(StrEnum):
    WAITING = "waiting"
    ACTIVE = "active"
    EXPIRED = "expired"
    REVOKED = "revoked"
