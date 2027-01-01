from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import (
    DecisionOverrideModel,
    PatientModel,
    PrescriptionAuditModel,
    UserModel,
)
from app.services.object_authorization import ObjectAuthorizationService

PENDING = "pending_second_review"
LIST_LIMIT = 50
DEFAULT_REVIEWER = "medico"


class DecisionOverrideError(ValueError):
    pass


def reviewer_role(audit: PrescriptionAuditModel) -> str:
    policy = (audit.clinical_decision or {}).get("override_policy") or {}
    return str(policy.get("second_reviewer_role") or DEFAULT_REVIEWER)


class DecisionOverrideService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def listing(self, user: UserModel) -> list[dict]:
        """O que espera por esta pessoa, do mais antigo, e depois o que ela mesma pediu."""

        scope = ObjectAuthorizationService(self.db).patient_scope(
            user, capability="prescription.override"
        )
        asked = (
            select(DecisionOverrideModel, PrescriptionAuditModel, PatientModel, UserModel.name)
            .join(
                PrescriptionAuditModel,
                PrescriptionAuditModel.id == DecisionOverrideModel.prescription_audit_id,
            )
            .join(PatientModel, PatientModel.id == PrescriptionAuditModel.patient_id)
            .join(UserModel, UserModel.id == DecisionOverrideModel.requested_by_user_id)
            .where(scope)
            .limit(LIST_LIMIT)
        )
        mine = DecisionOverrideModel.requested_by_user_id == user.id
        policy = PrescriptionAuditModel.clinical_decision["override_policy"]
        role = func.coalesce(
            func.nullif(policy["second_reviewer_role"].as_string(), ""), DEFAULT_REVIEWER
        )
        # Cada lista com o seu limite: uma fila longa não esconde a resposta que a pessoa espera,
        # nem o pedido de outro perfil ocupa o lugar do que ela pode responder.
        rows = [
            *self.db.execute(
                asked.where(
                    ~mine, DecisionOverrideModel.status == PENDING, role == user.role
                ).order_by(DecisionOverrideModel.id)
            ),
            *self.db.execute(asked.where(mine).order_by(DecisionOverrideModel.id.desc())),
        ]
        return [
            {
                "id": item.id,
                "status": item.status,
                "mine": item.requested_by_user_id == user.id,
                "requested_by": requester,
                "requested_at": item.requested_at,
                "reason": item.reason,
                "patient_id": patient.id,
                "patient_name": patient.name,
                "medication_name": audit.medication_name,
                "risk_level": audit.risk_level,
                "findings": [
                    str(finding.get("title") or finding.get("code"))
                    for finding in audit.clinical_decision.get("findings") or []
                ],
                "review_note": item.review_note,
            }
            for item, audit, patient, requester in rows
        ]

    def request(
        self,
        *,
        audit: PrescriptionAuditModel,
        requester: UserModel,
        reason: str,
    ) -> DecisionOverrideModel:
        decision = dict(audit.clinical_decision or {})
        policy = dict(decision.get("override_policy") or {})
        findings = list(decision.get("findings") or [])
        if audit.user_id != requester.id:
            raise DecisionOverrideError("Somente o autor da decisão pode solicitar override.")
        if not policy.get("allowed"):
            raise DecisionOverrideError("A policy desta decisão não permite override.")
        if decision.get("highest_severity") == "critico" or any(
            finding.get("hard_block") for finding in findings
        ):
            raise DecisionOverrideError("Achado crítico ou hard block não admite override.")
        normalized_reason = reason.strip()
        if policy.get("reason_required", True) and len(normalized_reason) < 10:
            raise DecisionOverrideError("Justificativa clínica detalhada é obrigatória.")
        existing = self.db.scalar(
            select(DecisionOverrideModel).where(
                DecisionOverrideModel.prescription_audit_id == audit.id
            )
        )
        if existing is not None:
            raise DecisionOverrideError("Já existe solicitação de override para esta decisão.")
        row = DecisionOverrideModel(
            prescription_audit_id=audit.id,
            requested_by_user_id=requester.id,
            reason=normalized_reason,
            status=PENDING,
        )
        self.db.add(row)
        self.db.flush()
        return row

    def review(
        self,
        *,
        override: DecisionOverrideModel,
        reviewer: UserModel,
        decision: str,
        note: str,
        required_role: str | None,
    ) -> DecisionOverrideModel:
        if override.status != PENDING:
            raise DecisionOverrideError("A solicitação já foi revisada.")
        if override.requested_by_user_id == reviewer.id:
            raise DecisionOverrideError("O solicitante não pode atuar como segundo revisor.")
        if required_role and reviewer.role != required_role:
            raise DecisionOverrideError("O perfil do segundo revisor não atende à policy.")
        normalized_decision = decision.strip().lower()
        if normalized_decision not in {"approved", "rejected"}:
            raise DecisionOverrideError("Decisão de revisão inválida.")
        if len(note.strip()) < 10:
            raise DecisionOverrideError("Nota do segundo revisor é obrigatória.")
        override.reviewed_by_user_id = reviewer.id
        override.review_decision = normalized_decision
        override.review_note = note.strip()
        override.reviewed_at = datetime.now(UTC)
        override.status = normalized_decision
        self.db.flush()
        return override
