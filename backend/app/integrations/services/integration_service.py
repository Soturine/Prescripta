from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import (
    ClinicalImportBatchModel,
    ClinicalSourceRecordModel,
    ConsentRecordModel,
    UserModel,
)
from app.integrations.services.clinical_reconciliation_service import (
    ClinicalReconciliationService,
    ReconciliationConflictError,
)
from app.integrations.services.consent_service import ConsentService
from app.integrations.services.integration_audit_service import IntegrationAuditService
from app.services.canonical_json import canonical_sha256
from app.services.object_authorization import ObjectAuthorizationService


class IntegrationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.consent = ConsentService(db)
        self.audit = IntegrationAuditService(db)

    def create_import_batch(
        self,
        *,
        source_system: str,
        source_type: str,
        records: list[dict],
        user: UserModel,
        patient_id: int | None,
        consent_confirmed: bool,
        authorized_by: str,
        purpose: str,
        idempotency_key: str | None = None,
        source_hash: str | None = None,
        notices: Sequence[str] = (),
    ) -> ClinicalImportBatchModel:
        """`notices`: o que o outro sistema disse que faltou. Fica no lote, para quem revisa."""

        written = {
            "source_system": source_system,
            "source_type": source_type,
            "records": records,
            "user": user,
            "patient_id": patient_id,
            "consent_confirmed": consent_confirmed,
            "authorized_by": authorized_by,
            "purpose": purpose,
            "idempotency_key": idempotency_key,
            "source_hash": source_hash,
            "notices": notices,
        }
        if idempotency_key is None:
            return self._write_batch(**written)
        repeated = (user, source_type, idempotency_key, source_hash)
        if existing := self._previous(*repeated):
            return existing
        try:
            with self.db.begin_nested():
                return self._write_batch(**written)
        except IntegrityError:
            # Outro envio igual chegou ao mesmo tempo e gravou primeiro.
            if winner := self._previous(*repeated):
                return winner
            raise

    def _write_batch(
        self,
        *,
        source_system: str,
        source_type: str,
        records: list[dict],
        user: UserModel,
        patient_id: int | None,
        consent_confirmed: bool,
        authorized_by: str,
        purpose: str,
        idempotency_key: str | None,
        source_hash: str | None,
        notices: Sequence[str],
    ) -> ClinicalImportBatchModel:
        consent = self.consent.create_import_consent(
            consent_confirmed=consent_confirmed,
            patient_id=patient_id,
            authorized_by=authorized_by,
            purpose=purpose,
            source_system=source_system,
        )
        batch = ClinicalImportBatchModel(
            institution_id=user.institution_id,
            source_system=source_system,
            source_type=source_type,
            imported_by=user.id,
            patient_id=patient_id,
            consent_id=consent.id,
            status="pending_review",
            errors=[*notices]
            or ([] if records else ["Nenhum registro reconhecido no payload demonstrativo."]),
            idempotency_key=idempotency_key,
            source_hash=source_hash or canonical_sha256(records),
        )
        self.db.add(batch)
        self.db.flush()
        for record in records:
            self.db.add(
                ClinicalSourceRecordModel(
                    batch_id=batch.id,
                    record_type=record["record_type"],
                    source_payload=record.get("source_payload") or {},
                    mapped_payload=record.get("mapped_payload") or {},
                    confidence=float(record.get("confidence") or 0),
                )
            )
        self.audit.record(
            user=user,
            patient_id=patient_id,
            batch_id=batch.id,
            action="clinical_import.created",
            source_system=source_system,
            details={
                "source_type": source_type,
                "records_count": len(records),
                "status": batch.status,
                "purpose": purpose,
            },
        )
        self.db.flush()
        self.db.refresh(batch)
        return batch

    def _previous(
        self, user: UserModel, source_type: str, key: str, source_hash: str | None
    ) -> ClinicalImportBatchModel | None:
        found = self.db.scalar(
            select(ClinicalImportBatchModel).where(
                ClinicalImportBatchModel.institution_id == user.institution_id,
                ClinicalImportBatchModel.source_type == source_type,
                ClinicalImportBatchModel.idempotency_key == key,
            )
        )
        if found and found.source_hash != source_hash:
            raise ValueError("Idempotency key já utilizada com outro payload.")
        return found

    def batches_query(self, user: UserModel) -> Select[tuple[ClinicalImportBatchModel]]:
        return (
            select(ClinicalImportBatchModel)
            .where(ObjectAuthorizationService(self.db).import_scope(user))
            .order_by(
                ClinicalImportBatchModel.imported_at.desc(), ClinicalImportBatchModel.id.desc()
            )
        )

    def records_of(self, batch_ids: list[int]) -> dict[int, list[ClinicalSourceRecordModel]]:
        """Registros de vários lotes em uma consulta só."""

        found: dict[int, list[ClinicalSourceRecordModel]] = {}
        for record in self.db.scalars(
            select(ClinicalSourceRecordModel)
            .where(ClinicalSourceRecordModel.batch_id.in_(batch_ids))
            .order_by(ClinicalSourceRecordModel.id)
        ):
            found.setdefault(record.batch_id, []).append(record)
        return found

    def list_records(self, batch_id: int) -> list[ClinicalSourceRecordModel]:
        return list(
            self.db.scalars(
                select(ClinicalSourceRecordModel)
                .where(ClinicalSourceRecordModel.batch_id == batch_id)
                .order_by(ClinicalSourceRecordModel.id)
            )
        )

    def link_patient(
        self, batch: ClinicalImportBatchModel, patient_id: int, user: UserModel
    ) -> ClinicalImportBatchModel:
        """Um lote recebido sem paciente espera alguém dizer de quem ele é."""

        ClinicalReconciliationService(self.db).reserve(batch)
        if batch.patient_id is not None:
            raise ReconciliationConflictError("Este lote já pertence a um paciente.")
        batch.patient_id = patient_id
        if batch.consent_id and (
            consent := self.db.get(ConsentRecordModel, batch.consent_id)
        ):
            consent.patient_id = patient_id
        self.audit.record(
            user=user,
            patient_id=patient_id,
            batch_id=batch.id,
            action="clinical_import.linked",
            source_system=batch.source_system,
            details={},
        )
        self.db.flush()
        return batch

    def accept_batch(
        self, batch: ClinicalImportBatchModel, user: UserModel
    ) -> ClinicalImportBatchModel:
        """Encerra a revisão. O que entrou no cadastro foi decidido item a item."""

        review = ClinicalReconciliationService(self.db)
        review.reserve(batch)
        items = review.build(batch).items if batch.patient_id else []
        if waiting := sum(item.decision is None for item in items):
            raise ReconciliationConflictError(
                f"Falta decidir {waiting} item(ns) antes de encerrar o lote."
            )
        batch.status = "accepted"
        batch.finished_at = datetime.now(UTC)
        refused = {item.source_record_id for item in items if item.decision == "rejected"}
        refused -= {item.source_record_id for item in items if item.decision == "accepted"}
        for record in self.list_records(batch.id):
            record.accepted_by_user = record.id not in refused
            record.rejected_reason = "Itens recusados na revisão." if record.id in refused else None
        self.audit.record(
            user=user,
            patient_id=batch.patient_id,
            batch_id=batch.id,
            action="clinical_import.accepted",
            source_system=batch.source_system,
            details={"status": batch.status, "human_review_required": True},
        )
        self.db.flush()
        self.db.refresh(batch)
        return batch

    def reject_batch(
        self,
        batch: ClinicalImportBatchModel,
        user: UserModel,
        *,
        reason: str | None = None,
    ) -> ClinicalImportBatchModel:
        review = ClinicalReconciliationService(self.db)
        review.reserve(batch)
        if "accepted" in review.decisions(batch).values():
            raise ReconciliationConflictError(
                "Parte do lote já entrou no cadastro. Recuse os itens que faltam e encerre o lote."
            )
        batch.status = "rejected"
        batch.finished_at = datetime.now(UTC)
        for record in self.list_records(batch.id):
            record.accepted_by_user = False
            record.rejected_reason = reason or "Rejeitado em revisão humana."
        self.audit.record(
            user=user,
            patient_id=batch.patient_id,
            batch_id=batch.id,
            action="clinical_import.rejected",
            source_system=batch.source_system,
            details={"status": batch.status, "reason": reason},
        )
        self.db.flush()
        self.db.refresh(batch)
        return batch
