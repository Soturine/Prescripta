from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, ClassVar, TypeVar

from sqlalchemy import and_, exists, false, or_, select
from sqlalchemy.orm import Session

from app.database.json_ops import json_array_contains
from app.database.models import (
    AuditEventModel,
    BreakGlassAccessModel,
    CareEpisodeAssignmentModel,
    CareTeamMembershipModel,
    ClinicalImportBatchModel,
    EmergencyProtocolRunModel,
    PatientAccessGrantModel,
    PatientModel,
    PrescriptionAuditModel,
    UserModel,
)
from app.database.session import Base

Protected = TypeVar("Protected", bound=Base)


class ObjectAuthorizationService:
    """Exige capacidade profissional e vínculo assistencial explícito e vigente."""

    VALID_PURPOSES = {"treatment", "care_coordination", "safety_review", "audit"}
    RESOURCE_TYPES: ClassVar[dict[type[Any], str]] = {
        PatientModel: "patient",
        PrescriptionAuditModel: "prescription",
        ClinicalImportBatchModel: "clinical_import",
        EmergencyProtocolRunModel: "protocol_run",
    }

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def has_capability(user: UserModel, capability: str) -> bool:
        return capability in set(user.capabilities or [])

    def can_access_patient(
        self,
        user: UserModel,
        patient: PatientModel | int,
        *,
        capability: str = "patient.read",
        purpose: str = "treatment",
        record_break_glass_object: bool = True,
    ) -> bool:
        if purpose not in self.VALID_PURPOSES or not self.has_capability(user, capability):
            return False
        patient_record = (
            self.db.get(PatientModel, patient) if isinstance(patient, int) else patient
        )
        if (
            patient_record is None
            or not user.institution_id
            or patient_record.institution_id != user.institution_id
        ):
            return False
        now = datetime.now(UTC)
        if self._has_grant(user, patient_record.id, capability, purpose, now):
            return True
        if self._has_team_membership(user, patient_record.id, capability, purpose, now):
            return True
        if self._has_episode_assignment(user, patient_record.id, capability, purpose, now):
            return True
        break_glass = self._active_break_glass(
            user, patient_record.id, capability, purpose, now
        )
        if break_glass is None:
            return False
        if record_break_glass_object:
            self._record_break_glass_object(break_glass, patient_record.id, capability, now)
        return True

    def patient_scope(
        self,
        user: UserModel,
        *,
        capability: str = "patient.read",
        purpose: str = "treatment",
        emergency: bool = True,
    ):
        """`emergency=False` deixa de fora o acesso de emergência, que é da pessoa e daquele
        momento: outro sistema não o herda."""

        if purpose not in self.VALID_PURPOSES or not self.has_capability(user, capability):
            return false()
        now = datetime.now(UTC)
        same_institution = PatientModel.institution_id == user.institution_id
        grants = select(PatientAccessGrantModel.patient_id).where(
            PatientAccessGrantModel.user_id == user.id,
            PatientAccessGrantModel.institution_id == user.institution_id,
            PatientAccessGrantModel.capability == capability,
            PatientAccessGrantModel.purpose == purpose,
            PatientAccessGrantModel.active.is_(True),
            PatientAccessGrantModel.status == "active",
            PatientAccessGrantModel.revoked_at.is_(None),
            PatientAccessGrantModel.starts_at <= now,
            or_(
                PatientAccessGrantModel.expires_at.is_(None),
                PatientAccessGrantModel.expires_at > now,
            ),
        )
        teams = select(CareTeamMembershipModel.patient_id).where(
            CareTeamMembershipModel.user_id == user.id,
            CareTeamMembershipModel.institution_id == user.institution_id,
            CareTeamMembershipModel.purpose == purpose,
            json_array_contains(CareTeamMembershipModel.capabilities, capability),
            CareTeamMembershipModel.revoked_at.is_(None),
            CareTeamMembershipModel.starts_at <= now,
            or_(
                CareTeamMembershipModel.expires_at.is_(None),
                CareTeamMembershipModel.expires_at > now,
            ),
        )
        episodes = select(CareEpisodeAssignmentModel.patient_id).where(
            CareEpisodeAssignmentModel.user_id == user.id,
            CareEpisodeAssignmentModel.institution_id == user.institution_id,
            CareEpisodeAssignmentModel.purpose == purpose,
            json_array_contains(CareEpisodeAssignmentModel.capabilities, capability),
            CareEpisodeAssignmentModel.revoked_at.is_(None),
            CareEpisodeAssignmentModel.starts_at <= now,
            or_(
                CareEpisodeAssignmentModel.expires_at.is_(None),
                CareEpisodeAssignmentModel.expires_at > now,
            ),
        )
        break_glass = select(BreakGlassAccessModel.patient_id).where(
            BreakGlassAccessModel.user_id == user.id,
            BreakGlassAccessModel.institution_id == user.institution_id,
            BreakGlassAccessModel.capability == capability,
            BreakGlassAccessModel.purpose == purpose,
            BreakGlassAccessModel.status == "active",
            BreakGlassAccessModel.ended_at.is_(None),
            BreakGlassAccessModel.started_at <= now,
            BreakGlassAccessModel.expires_at > now,
        )
        return and_(
            same_institution,
            or_(
                PatientModel.id.in_(grants),
                PatientModel.id.in_(teams),
                PatientModel.id.in_(episodes),
                *([PatientModel.id.in_(break_glass)] if emergency else []),
            ),
        )

    def find(self, model: type[Protected], object_id: int) -> Protected | None:
        """Busca por identificador vindo do pedido, sem deixar a tentativa fora da trilha.

        As políticas de linha escondem o registro de outra instituição antes que a aplicação o veja;
        daqui, ele e um número inexistente são iguais, e os dois ficam registrados.
        """

        found = self.db.get(model, object_id)
        user = self.db.info.get("current_user")
        if found is None and user is not None:
            self.record_denied(
                user,
                resource_type=self.RESOURCE_TYPES[model],
                resource_id=str(object_id),
                reason="not_found_or_other_institution",
            )
        return found

    def record_denied(
        self,
        user: UserModel,
        *,
        resource_type: str,
        resource_id: str,
        capability: str = "patient.read",
        purpose: str = "treatment",
        reason: str = "active_relationship_required",
    ) -> None:
        event_key = (resource_type, resource_id, capability, purpose)
        recorded = self.db.info.setdefault("authorization_denials", set())
        if event_key in recorded or len(recorded) >= 20:
            return
        recorded.add(event_key)
        event = AuditEventModel(
            user_id=user.id,
            user_role=user.role,
            action="authorization.denied",
            resource_type=resource_type,
            resource_id=resource_id,
            status="denied",
            details={
                "capability": capability,
                "purpose": purpose,
                "reason": reason,
                "correlation_id": self.db.info.get("correlation_id"),
            },
        )
        self.db.add(event)

    def require_patient(
        self,
        user: UserModel,
        patient_id: int,
        *,
        capability: str = "patient.read",
        purpose: str = "treatment",
    ) -> bool:
        allowed = self.can_access_patient(
            user,
            patient_id,
            capability=capability,
            purpose=purpose,
        )
        if not allowed:
            self.record_denied(
                user,
                resource_type="patient",
                resource_id=str(patient_id),
                capability=capability,
                purpose=purpose,
            )
        return allowed

    def can_read_import(self, user: UserModel, batch: ClinicalImportBatchModel) -> bool:
        """O lote mostra e altera o cadastro do paciente; só a auditoria dispensa o vínculo."""

        patient = self.db.get(PatientModel, batch.patient_id) if batch.patient_id else None
        foreign = batch.patient_id is not None and (
            patient is None or patient.institution_id != user.institution_id
        )
        if batch.institution_id != user.institution_id or foreign:
            self.record_denied(user, resource_type="clinical_import", resource_id=str(batch.id))
            return False
        return (
            patient is None
            or self.has_capability(user, "audit.read")
            or self.require_patient(user, patient.id)
        )

    def import_scope(self, user: UserModel):
        """A regra de `can_read_import` como filtro da listagem."""

        patients = select(PatientModel.id).where(
            PatientModel.institution_id == user.institution_id
            if self.has_capability(user, "audit.read")
            else self.patient_scope(user)
        )
        return and_(
            ClinicalImportBatchModel.institution_id == user.institution_id,
            or_(
                ClinicalImportBatchModel.patient_id.is_(None),
                ClinicalImportBatchModel.patient_id.in_(patients),
            ),
        )

    def can_read_protocol_run(self, user: UserModel, run: EmergencyProtocolRunModel) -> bool:
        if not self.same_institution(user, run.user_id):
            self.record_denied(user, resource_type="protocol_run", resource_id=str(run.id))
            return False
        return (
            run.patient_id is None
            or self.has_capability(user, "audit.read")
            or self.require_patient(user, run.patient_id)
        )

    def same_institution(self, user: UserModel, other_user_id: int | None) -> bool:
        """Registros sem coluna de instituição pertencem à de quem os criou."""

        other = self.db.get(UserModel, other_user_id) if other_user_id else None
        return other is not None and other.institution_id == user.institution_id

    def _has_grant(
        self,
        user: UserModel,
        patient_id: int,
        capability: str,
        purpose: str,
        now: datetime,
    ) -> bool:
        return bool(
            self.db.scalar(
                select(
                    exists().where(
                        PatientAccessGrantModel.patient_id == patient_id,
                        PatientAccessGrantModel.user_id == user.id,
                        PatientAccessGrantModel.institution_id == user.institution_id,
                        PatientAccessGrantModel.capability == capability,
                        PatientAccessGrantModel.purpose == purpose,
                        PatientAccessGrantModel.active.is_(True),
                        PatientAccessGrantModel.status == "active",
                        PatientAccessGrantModel.revoked_at.is_(None),
                        PatientAccessGrantModel.starts_at <= now,
                        or_(
                            PatientAccessGrantModel.expires_at.is_(None),
                            PatientAccessGrantModel.expires_at > now,
                        ),
                    )
                )
            )
        )

    def _has_team_membership(
        self,
        user: UserModel,
        patient_id: int,
        capability: str,
        purpose: str,
        now: datetime,
    ) -> bool:
        candidates = self.db.scalars(
            select(CareTeamMembershipModel).where(
                CareTeamMembershipModel.patient_id == patient_id,
                CareTeamMembershipModel.user_id == user.id,
                CareTeamMembershipModel.institution_id == user.institution_id,
                CareTeamMembershipModel.purpose == purpose,
                CareTeamMembershipModel.revoked_at.is_(None),
                CareTeamMembershipModel.starts_at <= now,
                or_(
                    CareTeamMembershipModel.expires_at.is_(None),
                    CareTeamMembershipModel.expires_at > now,
                ),
            )
        )
        return any(capability in set(item.capabilities or []) for item in candidates)

    def _has_episode_assignment(
        self,
        user: UserModel,
        patient_id: int,
        capability: str,
        purpose: str,
        now: datetime,
    ) -> bool:
        candidates = self.db.scalars(
            select(CareEpisodeAssignmentModel).where(
                CareEpisodeAssignmentModel.patient_id == patient_id,
                CareEpisodeAssignmentModel.user_id == user.id,
                CareEpisodeAssignmentModel.institution_id == user.institution_id,
                CareEpisodeAssignmentModel.purpose == purpose,
                CareEpisodeAssignmentModel.revoked_at.is_(None),
                CareEpisodeAssignmentModel.starts_at <= now,
                or_(
                    CareEpisodeAssignmentModel.expires_at.is_(None),
                    CareEpisodeAssignmentModel.expires_at > now,
                ),
            )
        )
        return any(capability in set(item.capabilities or []) for item in candidates)

    def _active_break_glass(
        self,
        user: UserModel,
        patient_id: int,
        capability: str,
        purpose: str,
        now: datetime,
    ) -> BreakGlassAccessModel | None:
        return self.db.scalar(
            select(BreakGlassAccessModel).where(
                BreakGlassAccessModel.patient_id == patient_id,
                BreakGlassAccessModel.user_id == user.id,
                BreakGlassAccessModel.institution_id == user.institution_id,
                BreakGlassAccessModel.capability == capability,
                BreakGlassAccessModel.purpose == purpose,
                BreakGlassAccessModel.status == "active",
                BreakGlassAccessModel.ended_at.is_(None),
                BreakGlassAccessModel.started_at <= now,
                BreakGlassAccessModel.expires_at > now,
            )
        )

    def _record_break_glass_object(
        self,
        access: BreakGlassAccessModel,
        patient_id: int,
        capability: str,
        now: datetime,
    ) -> None:
        accessed = list(access.objects_accessed or [])
        marker = {"type": "patient", "id": str(patient_id), "capability": capability}
        if not any(
            item.get("type") == marker["type"]
            and item.get("id") == marker["id"]
            and item.get("capability") == marker["capability"]
            for item in accessed
        ):
            accessed.append(marker | {"first_accessed_at": now.isoformat()})
            access.objects_accessed = accessed
            self.db.flush()
