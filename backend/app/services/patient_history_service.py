from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import (
    ClinicalImportBatchModel,
    EmergencyProtocolRunModel,
    MedicationModel,
    PatientClinicalDocumentModel,
    PatientClinicalTimelineEventModel,
    PatientDocumentExtractionModel,
    PatientDocumentFileModel,
    PatientMedicationHistoryModel,
    PatientModel,
    UserModel,
)
from app.database.session import reserve_sqlite_writer
from app.domain.clinical_state import REQUIRED_CONTEXT, clinical_states, missing_labels
from app.domain.document_review import (
    ReviewConflictError,
    rejected_entities,
    select_accepted_entities,
    states_pregnancy,
)
from app.domain.organization import Limit
from app.domain.patient import age_in_years
from app.schemas.patient_history_schema import (
    PatientClinicalDocumentCreate,
    PatientClinicalDocumentUpload,
)
from app.services import document_checks, scanned_pages
from app.services.ai_settings import AIConfigurationError, AISettingsService
from app.services.audit_service import AuditService
from app.services.canonical_json import canonical_sha256, json_compatible
from app.services.clinical_document_ingestion import (
    PAGE_BREAK,
    from_image,
    ingest_pdf,
    page_coverage,
)
from app.services.clinical_profile import refresh_profile
from app.services.clinical_text_extraction import (
    PROPOSED_LIMIT,
    Spans,
    as_records,
    build_proposal,
    extract_candidates,
    fold,
    ground_external_items,
    segment,
)
from app.services.controlled_vocabulary import merge_factors
from app.services.normalizer import merge_terms
from app.services.organization_service import OrganizationService

# Recorte enviado ao contexto; o total fora dele é declarado em `omitted`.
MAX_DOCUMENTS, MAX_HISTORY, MAX_EVENTS = 12, 20, 10


class ClinicalDocumentExtractionPayload(BaseModel):
    medications: list[str] = Field(default_factory=list)
    past_medications: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    observations: list[str] = Field(default_factory=list)
    lab_results: list[str] = Field(default_factory=list)
    adverse_reactions: list[str] = Field(default_factory=list)
    mental_health_factors: list[str] = Field(default_factory=list)
    reproductive_factors: list[str] = Field(default_factory=list)
    pregnancy_or_lactation: bool | None = None
    notes: list[str] = Field(default_factory=list)

    @field_validator(
        "medications",
        "past_medications",
        "allergies",
        "conditions",
        "observations",
        "lab_results",
        "adverse_reactions",
        "mental_health_factors",
        "reproductive_factors",
        "notes",
        mode="before",
    )
    @classmethod
    def clean_list(cls, value: object) -> list[str]:
        if not isinstance(value, list):
            return []
        clean: list[str] = []
        for item in value:
            text = str(item or "").strip()
            # Rejeita marcação, não o sinal de "menor que" de um resultado ("TSH <0,5").
            if text and not re.search(r"<\s*[a-zA-Z/!]", text):
                clean.append(text[:180])
        return clean[:PROPOSED_LIMIT]


class DuplicateClinicalDocumentError(ValueError):
    pass


class PatientHistoryService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_document(
        self,
        patient: PatientModel,
        payload: PatientClinicalDocumentCreate,
        user: UserModel,
    ) -> PatientClinicalDocumentModel:
        raw_text = payload.raw_text or ""
        # O hash antigo dependia da ordem das chaves; continua sendo consultado para não duplicar
        # documentos já gravados.
        legacy_hash = hashlib.sha256(
            (raw_text + repr(payload.structured_payload)).encode("utf-8")
        ).hexdigest()
        file_hash = canonical_sha256(
            {"v": 2, "text": raw_text, "structured": json_compatible(payload.structured_payload)}
        )
        return self._store_document(
            patient, payload, user, raw_text=raw_text, hashes=(file_hash, legacy_hash)
        )

    def upload_document(
        self,
        patient: PatientModel,
        payload: PatientClinicalDocumentUpload,
        user: UserModel,
    ) -> PatientClinicalDocumentModel:
        ingested = ingest_pdf(payload.content_base64)
        size = -(-len(ingested.content) // 1_000_000)
        OrganizationService(self.db, user.institution_id).reserve(Limit.DOCUMENT_STORAGE_MB, size)
        document = self._store_document(
            patient,
            PatientClinicalDocumentCreate(
                document_type=payload.document_type,
                title=payload.title,
                source_type="pdf_upload",
                source_system=payload.source_system,
                document_date=payload.document_date,
            ),
            user,
            raw_text=ingested.text,
            hashes=(ingested.sha256,),
        )
        document.file = PatientDocumentFileModel(
            document_id=document.id,
            institution_id=patient.institution_id,
            media_type="application/pdf",
            byte_size=len(ingested.content),
            sha256=ingested.sha256,
            pages_total=ingested.pages_total,
            page_manifest=ingested.page_manifest,
            content=ingested.content,
        )
        self.db.flush()
        return document

    def _store_document(
        self,
        patient: PatientModel,
        payload: PatientClinicalDocumentCreate,
        user: UserModel,
        *,
        raw_text: str,
        hashes: tuple[str, ...],
    ) -> PatientClinicalDocumentModel:
        # Serializa envios simultâneos do mesmo arquivo para o mesmo paciente.
        self.db.refresh(patient, with_for_update=True)
        file_hash = hashes[0]
        duplicate = self.db.scalar(
            select(PatientClinicalDocumentModel.id).where(
                PatientClinicalDocumentModel.patient_id == patient.id,
                PatientClinicalDocumentModel.file_hash.in_(hashes),
                PatientClinicalDocumentModel.document_type == payload.document_type,
                PatientClinicalDocumentModel.document_date == payload.document_date
                if payload.document_date is not None
                else PatientClinicalDocumentModel.document_date.is_(None),
                PatientClinicalDocumentModel.source_system == payload.source_system
                if payload.source_system is not None
                else PatientClinicalDocumentModel.source_system.is_(None),
            )
        )
        if duplicate is not None:
            raise DuplicateClinicalDocumentError(
                "Documento clínico duplicado para o paciente e a origem informados."
            )
        document = PatientClinicalDocumentModel(
            patient_id=patient.id,
            document_type=payload.document_type,
            title=payload.title,
            summary=payload.summary or " ".join(raw_text.split())[:240],
            source_type=payload.source_type,
            source_system=payload.source_system,
            document_date=payload.document_date,
            uploaded_by=user.id,
            raw_text=raw_text,
            structured_payload=payload.structured_payload,
            file_hash=file_hash,
            storage_path=payload.storage_path,
        )
        self.db.add(document)
        self.db.flush()
        self.db.refresh(document)
        self._timeline(
            patient_id=patient.id,
            event_type="document_uploaded",
            title=f"Laudo/documento: {document.title}",
            summary=document.summary,
            source_type=document.source_type,
            source_system=document.source_system,
            payload={"document_id": document.id, "document_type": document.document_type},
            user=user,
        )
        AuditService(self.db).record_action(
            user=user,
            action="patient.document.uploaded",
            resource_type="patient_document",
            resource_id=str(document.id),
            status=document.review_status,
            details={
                "patient_id": patient.id,
                "document_type": document.document_type,
                "source_type": document.source_type,
                "file_hash": document.file_hash,
                "secret_logged": False,
            },
        )
        return document

    def read_scans(
        self, document: PatientClinicalDocumentModel, user: UserModel
    ) -> PatientClinicalDocumentModel:
        file = document.file
        manifest = file.page_manifest if file else []
        pending = [page["number"] for page in manifest if page["status"] == "needs_ocr"]
        if not pending:
            return document
        content = file.content
        # A leitura leva segundos: encerra a transação para não segurar as gravações dos outros. A
        # gravação confere o estado de novo.
        self.db.commit()
        pages = scanned_pages.read(content, pending)
        reserve_sqlite_writer(self.db, "POST")
        self.db.refresh(document, with_for_update=True)
        self.db.refresh(file, attribute_names=["page_manifest"])
        texts = document.raw_text.split(PAGE_BREAK)
        manifest = []
        for index, entry in enumerate(file.page_manifest):
            page = pages.get(entry["number"])
            if page is not None and entry["status"] == "needs_ocr":
                entry = page.manifest(entry["number"])
                texts[index] = page.text or texts[index]
            manifest.append(entry)
        file.page_manifest = manifest
        automatic = not self._reviewed_summary(document)
        document.raw_text = PAGE_BREAK.join(texts)
        if automatic:
            document.summary = " ".join(document.raw_text.split())[:240]
        self._retire_pending(document.id)
        self.db.flush()
        AuditService(self.db).record_action(
            user=user,
            action="patient.document.scans_read",
            resource_type="patient_document",
            resource_id=str(document.id),
            status="success",
            details={
                "patient_id": document.patient_id,
                "engine": "tesseract",
                "pages": {str(number): page.status for number, page in sorted(pages.items())},
                "pages_left": len(set(pending) - set(pages)),
            },
        )
        return document

    def _retire_pending(self, document_id: int) -> None:
        """Uma proposta nova torna obsoletas as pendentes; o que já foi aceito permanece."""

        for stale in self.db.scalars(
            select(PatientDocumentExtractionModel)
            .where(
                PatientDocumentExtractionModel.document_id == document_id,
                PatientDocumentExtractionModel.review_status == "pending_review",
            )
            .with_for_update()
        ):
            stale.review_status = "superseded"
            stale.validation_status = "superseded"

    def _same_text(self, document: PatientClinicalDocumentModel) -> list[int]:
        text = document_checks.normalized(document.raw_text)
        if len(text) < document_checks.MIN_COMPARED:
            return []
        return [
            other.id
            for other in self.list_documents(document.patient_id)
            if other.id != document.id and document_checks.normalized(other.raw_text) == text
        ]

    def list_documents(self, patient_id: int) -> list[PatientClinicalDocumentModel]:
        return list(
            self.db.scalars(
                select(PatientClinicalDocumentModel)
                .where(PatientClinicalDocumentModel.patient_id == patient_id)
                .order_by(PatientClinicalDocumentModel.uploaded_at.desc())
            )
        )

    def latest_extraction(
        self, patient_id: int, document_id: int
    ) -> PatientDocumentExtractionModel | None:
        return self.db.scalar(
            select(PatientDocumentExtractionModel)
            .where(
                PatientDocumentExtractionModel.patient_id == patient_id,
                PatientDocumentExtractionModel.document_id == document_id,
            )
            .order_by(PatientDocumentExtractionModel.id.desc())
            .limit(1)
        )

    def extract_document(
        self,
        patient: PatientModel,
        document: PatientClinicalDocumentModel,
        user: UserModel,
    ) -> PatientDocumentExtractionModel:
        provider = "fallback"
        model = "deterministic"
        confidence = 0.42
        text = self._source_text(document)
        candidates = extract_candidates(text, self._medication_vocabulary())
        entities, selection = build_proposal(candidates)
        coverage: dict[str, Any] = {
            "characters_total": len(text),
            "candidates_total": len(candidates),
            "identity": document_checks.identity(text, patient.name),
            "conflicts": document_checks.conflicts(candidates, patient),
            "same_text_as": self._same_text(document),
            **selection,
        }
        images = from_image(document.file.page_manifest) if document.file else {}
        if document.file is not None:
            coverage["pages"] = page_coverage(
                document.file.pages_total, document.file.page_manifest
            )
        try:
            if images:
                # O nome lido errado de uma imagem escaparia da minimização.
                raise AIConfigurationError("Texto de imagem não sai do servidor.")
            config = AISettingsService(self.db).runtime_config()
            if not config.enable_external_calls or config.provider == "fallback":
                raise AIConfigurationError("IA externa desabilitada.")
            segments = segment(text)
            merged: dict[str, Any] = {}
            for index, part in enumerate(segments, start=1):
                raw = AISettingsService(self.db).complete_json(
                    system_instructions=_document_extraction_prompt(),
                    payload={
                        "document_type": document.document_type,
                        "source_type": document.source_type,
                        "segment": f"{index}/{len(segments)}",
                        "text_minimized": self._minimize_text(part, patient),
                        "allowed_status": "pending_review",
                    },
                    purpose="clinical_document_extraction",
                    data_classification="sensitive",
                    config=config,
                )
                parsed = ClinicalDocumentExtractionPayload.model_validate(raw).model_dump()
                for key, value in parsed.items():
                    if isinstance(value, list):
                        merged[key] = [*merged.get(key, []), *value]
            grounded, rejected = ground_external_items(text, merged, candidates)
            for key, value in grounded.items():
                entities[key] = _unique([*entities.get(key, []), *value])[:PROPOSED_LIMIT]
            coverage["ai"] = {"segments": len(segments), "rejected_items": rejected}
            provider = config.provider
            model = config.model or "configured"
            confidence = 0.68
        except (AIConfigurationError, ValidationError, ValueError):
            # Tudo ou nada: resultado parcial de IA não se mistura à proposta determinística.
            pass
        extracted = ClinicalDocumentExtractionPayload(
            **entities, pregnancy_or_lactation=states_pregnancy(entities) or None
        ).model_dump()

        self._retire_pending(document.id)
        extraction = PatientDocumentExtractionModel(
            patient_id=patient.id,
            document_id=document.id,
            provider=provider,
            model=model,
            extracted_entities=extracted,
            candidates=_with_reading(as_records(candidates), text, images),
            coverage=coverage,
            confidence=confidence,
            validation_status="pending_review",
            review_status="pending_review",
        )
        document.extracted_entities = extracted
        document.confidence = confidence
        document.validation_status = "pending_review"
        document.review_status = "pending_review"
        self.db.add(extraction)
        self.db.flush()
        self.db.refresh(extraction)
        AuditService(self.db).record_action(
            user=user,
            action="patient.document.extracted",
            resource_type="patient_document",
            resource_id=str(document.id),
            status="pending_review",
            details={
                "patient_id": patient.id,
                "extraction_id": extraction.id,
                "provider": provider,
                "model": model,
                "confidence": confidence,
                "send_identifiable_data": False,
                "secret_logged": False,
            },
        )
        return extraction

    def review_extraction(
        self,
        patient: PatientModel,
        extraction: PatientDocumentExtractionModel,
        *,
        decision: str,
        accepted_entities: dict[str, Any] | None,
        user: UserModel,
        justification: str | None = None,
    ) -> PatientDocumentExtractionModel:
        now = datetime.now(UTC)
        # Trava paciente e depois extração, sempre nesta ordem: as listas do paciente são
        # lidas-modificadas-gravadas, e a mesma extração só pode receber uma decisão.
        self.db.refresh(patient, with_for_update=True)
        self.db.refresh(extraction, with_for_update=True)
        proposed = extraction.extracted_entities or {}
        entities = (
            {} if decision == "reject" else select_accepted_entities(proposed, accepted_entities)
        )
        target_status = "rejected" if decision == "reject" else "accepted"
        if extraction.review_status != "pending_review":
            if (
                extraction.review_status == target_status
                and (extraction.accepted_entities or {}) == entities
            ):
                return extraction
            raise ReviewConflictError(
                "Extração já revisada com outra decisão ou substituída por extração mais nova."
            )
        extraction.accepted_entities = entities
        extraction.review_justification = justification
        document = self.db.get(PatientClinicalDocumentModel, extraction.document_id)
        if decision == "reject":
            extraction.review_status = "rejected"
            extraction.validation_status = "rejected"
            if document is not None:
                previously_accepted = extraction.document_id in self._accepted_by_document(
                    patient.id
                )
                document.review_status = "accepted" if previously_accepted else "rejected"
                document.validation_status = "reviewed" if previously_accepted else "rejected"
            status = "rejected"
        else:
            self._apply_entities(patient, entities, document_id=extraction.document_id)
            extraction.review_status = "accepted"
            extraction.validation_status = "reviewed"
            if document is not None:
                document.review_status = "accepted"
                document.validation_status = "reviewed"
                document.reviewed_by = user.id
                document.reviewed_at = now
            status = "accepted"
            self._timeline(
                patient_id=patient.id,
                event_type="document_entities_reviewed",
                title="Revisão de documento concluída",
                summary=(
                    "Itens selecionados por revisão humana foram aplicados ao perfil."
                    if entities
                    else "Revisão humana concluída sem aceitar nenhum item."
                ),
                source_type="document_extraction",
                source_system=document.source_system if document else None,
                payload={"document_id": extraction.document_id, "entities": entities},
                user=user,
                validation_status="reviewed",
            )
        extraction.reviewed_by = user.id
        extraction.reviewed_at = now
        self.db.flush()
        self.db.refresh(extraction)
        AuditService(self.db).record_action(
            user=user,
            action="patient.document.reviewed",
            resource_type="patient_document",
            resource_id=str(extraction.document_id),
            status=status,
            details={
                "patient_id": patient.id,
                "extraction_id": extraction.id,
                "decision": decision,
                "justification": justification,
                "accepted_counts": _entity_counts(entities),
                "rejected_counts": _entity_counts(rejected_entities(proposed, entities)),
                "secret_logged": False,
            },
        )
        return extraction

    def timeline(self, patient_id: int) -> list[dict[str, Any]]:
        events = [
            {
                "id": event.id,
                "event_type": event.event_type,
                "title": event.title,
                "summary": event.summary,
                "source_type": event.source_type,
                "source_system": event.source_system,
                "source": event.source_type,
                "source_ref": event.source_ref,
                "concept_system": event.concept_system,
                "concept_code": event.concept_code,
                "concept_label": event.concept_label,
                "event_date": event.event_date.isoformat() if event.event_date else None,
                "occurred_at": (
                    event.event_date.isoformat()
                    if event.event_date
                    else event.created_at.isoformat()
                ),
                "created_at": event.created_at.isoformat(),
                "validation_status": event.validation_status,
                "payload": event.payload,
                "structured_payload": event.payload,
                "provenance": event.provenance,
                "visibility_classification": event.visibility_classification,
            }
            for event in self.db.scalars(
                select(PatientClinicalTimelineEventModel)
                .where(PatientClinicalTimelineEventModel.patient_id == patient_id)
                .order_by(PatientClinicalTimelineEventModel.created_at.desc())
            )
        ]
        protocol_runs = [
            {
                "id": run.id,
                "event_type": "protocol_run",
                "title": f"Protocolo: {run.protocol_title}",
                "summary": "; ".join(run.triage_flags or []) or run.status,
                "source_type": "protocol",
                "source_system": "Prescripta",
                "event_date": run.created_at.isoformat(),
                "created_at": run.created_at.isoformat(),
                "validation_status": run.status,
                "payload": {
                    "protocol_id": run.protocol_id,
                    "protocol_version": run.protocol_version,
                    "severity": run.protocol_severity,
                },
            }
            for run in self.db.scalars(
                select(EmergencyProtocolRunModel)
                .where(EmergencyProtocolRunModel.patient_id == patient_id)
                .order_by(EmergencyProtocolRunModel.created_at.desc())
            )
        ]
        return sorted(
            [*events, *protocol_runs],
            key=lambda item: str(item.get("created_at") or ""),
            reverse=True,
        )

    def knowledge_bundle(
        self,
        patient: PatientModel,
        *,
        include_identifiable: bool = False,
    ) -> dict[str, Any]:
        documents = self.list_documents(patient.id)
        accepted_by_document = self._accepted_by_document(patient.id)
        reviewed_docs = [doc for doc in documents if doc.id in accepted_by_document]
        reviewed_entities = self._merge_reviewed_entities(accepted_by_document)
        reviewed_document_rows = [
            {
                "id": doc.id,
                "document_type": doc.document_type,
                "title": doc.title,
                "summary": self._reviewed_summary(doc),
                "validation_status": "reviewed",
                "review_status": "accepted",
                "source_type": doc.source_type,
                "source_system": doc.source_system,
            }
            for doc in reviewed_docs[:MAX_DOCUMENTS]
        ]
        imports = list(
            self.db.scalars(
                select(ClinicalImportBatchModel)
                .where(ClinicalImportBatchModel.patient_id == patient.id)
                .order_by(ClinicalImportBatchModel.imported_at.desc())
            )
        )
        medication_history = list(
            self.db.scalars(
                select(PatientMedicationHistoryModel)
                .where(
                    PatientMedicationHistoryModel.patient_id == patient.id,
                    PatientMedicationHistoryModel.validation_status == "reviewed",
                )
                .order_by(PatientMedicationHistoryModel.created_at.desc())
            )
        )
        protocol_runs = list(
            self.db.scalars(
                select(EmergencyProtocolRunModel)
                .where(EmergencyProtocolRunModel.patient_id == patient.id)
                .order_by(EmergencyProtocolRunModel.created_at.desc())
            )
        )
        missing = self._missing_data(patient, reviewed_docs)
        timeline = [
            event
            for event in self.timeline(patient.id)
            if event["event_type"] != "document_uploaded"
        ]
        omitted = {
            name: len(rows) - limit
            for name, rows, limit in (
                ("reviewed_documents", reviewed_docs, MAX_DOCUMENTS),
                ("medication_history", medication_history, MAX_HISTORY),
                ("timeline", timeline, MAX_HISTORY),
                ("imports", imports, MAX_EVENTS),
                ("protocol_runs", protocol_runs, MAX_EVENTS),
            )
            if len(rows) > limit
        }
        return {
            "patient_id": patient.id,
            "patient_reference": (
                patient.name if include_identifiable else f"Paciente #P-{patient.id:05d}"
            ),
            "generated_at": datetime.now(UTC).isoformat(),
            "send_identifiable_data": include_identifiable,
            "structured_profile": {
                "age": age_in_years(patient.birth_date, patient.age),
                "age_years": age_in_years(patient.birth_date, patient.age),
                "weight_kg": patient.weight_kg,
                "height_cm": patient.height_cm,
                "allergies": list(patient.allergies or []),
                "current_medications": list(patient.current_medications or []),
                "comorbidities": list(patient.comorbidities or []),
                "renal_condition": patient.renal_condition,
                "hepatic_condition": patient.hepatic_condition,
                "cardiac_condition": patient.cardiac_condition,
                "gastrointestinal_history": patient.gastrointestinal_history,
                "mental_health_factors": list(patient.mental_health_factors or []),
                "reproductive_gynecologic_factors": list(
                    patient.reproductive_gynecologic_factors or []
                ),
                "adverse_reactions": list(patient.adverse_reactions or []),
                "hypertension": patient.hypertension,
                "diabetes": patient.diabetes,
                "pregnancy_or_lactation": patient.pregnancy_or_lactation,
                "clinical_states": clinical_states(patient),
                "clinical_profile_completeness_score": (
                    patient.clinical_profile_completeness_score or 0
                ),
            },
            "documents": reviewed_document_rows,
            "reviewed_documents": reviewed_document_rows,
            "reviewed_entities": reviewed_entities,
            "reviewed_extractions": [
                {"document_id": doc.id, "entities": accepted_by_document[doc.id]}
                for doc in reviewed_docs[:MAX_DOCUMENTS]
            ],
            "medication_history": [
                {
                    "id": item.id,
                    "medication_name": item.medication_name,
                    "active_ingredient": item.active_ingredient,
                    "status": item.status,
                    "validation_status": item.validation_status,
                    "source_document_id": item.source_document_id,
                }
                for item in medication_history[:MAX_HISTORY]
            ],
            # O texto do documento só entra no contexto pela revisão; o evento de anexo pode
            # carregar trecho bruto ainda pendente ou rejeitado.
            "timeline": timeline[:MAX_HISTORY],
            # O recorte mais recente vai no contexto; quem lê precisa saber que há mais.
            "omitted": omitted,
            "imported_context": [
                {
                    "id": batch.id,
                    "source_system": batch.source_system,
                    "source_type": batch.source_type,
                    "status": batch.status,
                    "imported_at": batch.imported_at.isoformat(),
                }
                for batch in imports[:MAX_EVENTS]
            ],
            "imports": [
                {
                    "id": batch.id,
                    "source_system": batch.source_system,
                    "source_type": batch.source_type,
                    "status": batch.status,
                    "imported_at": batch.imported_at.isoformat(),
                }
                for batch in imports[:MAX_EVENTS]
            ],
            "protocol_context": [
                {
                    "run_id": run.id,
                    "protocol_id": run.protocol_id,
                    "protocol_title": run.protocol_title,
                    "protocol_version": run.protocol_version,
                    "created_at": run.created_at.isoformat(),
                    "flags": list(run.triage_flags or []),
                }
                for run in protocol_runs[:MAX_EVENTS]
            ],
            "protocol_runs": [
                {
                    "run_id": run.id,
                    "protocol_id": run.protocol_id,
                    "protocol_title": run.protocol_title,
                    "protocol_version": run.protocol_version,
                    "created_at": run.created_at.isoformat(),
                    "flags": list(run.triage_flags or []),
                }
                for run in protocol_runs[:MAX_EVENTS]
            ],
            "missing_data": missing,
            "limitations": [
                "Documentos extraídos por IA/fallback entram como pendentes até revisão humana.",
                "Páginas digitalizadas são sinalizadas; o texto lido de imagem pode ter erros.",
                "O bundle é minimizado para IA e não envia identificadores por padrão.",
                *(
                    ["Contexto parcial: há registros mais antigos fora do recorte (`omitted`)."]
                    if omitted
                    else []
                ),
            ],
        }

    @staticmethod
    def _source_text(document: PatientClinicalDocumentModel) -> str:
        """Texto completo analisado; campos estruturados entram como linhas `chave: valor`."""

        lines = [document.raw_text or ""]

        def walk(value: Any, label: str) -> None:
            if isinstance(value, dict):
                for key, child in value.items():
                    walk(child, str(key))
            elif isinstance(value, list):
                for child in value:
                    walk(child, label)
            elif value is not None:
                lines.append(f"{label}: {value}")

        walk(document.structured_payload or {}, "")
        return "\n".join(line for line in lines if line)

    def _medication_vocabulary(self) -> list[str]:
        terms: set[str] = set()
        for brand, ingredient, aliases in self.db.execute(
            select(
                MedicationModel.brand_name,
                MedicationModel.active_ingredient,
                MedicationModel.commercial_aliases,
            )
        ):
            terms.update(term for term in (brand, ingredient, *(aliases or [])) if term)
        return sorted(terms)

    def _apply_entities(
        self,
        patient: PatientModel,
        entities: dict[str, Any],
        *,
        document_id: int,
    ) -> None:
        patient.current_medications = merge_terms(
            patient.current_medications,
            list(entities.get("medications") or []),
        )
        patient.allergies = merge_terms(patient.allergies, list(entities.get("allergies") or []))
        patient.comorbidities = merge_terms(
            patient.comorbidities,
            list(entities.get("conditions") or []),
        )
        patient.adverse_reactions = merge_terms(
            patient.adverse_reactions,
            list(entities.get("adverse_reactions") or []),
        )
        patient.mental_health_factors = merge_factors(
            "mental_health_factors",
            patient.mental_health_factors,
            list(entities.get("mental_health_factors") or []),
        )
        patient.reproductive_gynecologic_factors = merge_factors(
            "reproductive_gynecologic_factors",
            patient.reproductive_gynecologic_factors,
            list(entities.get("reproductive_factors") or []),
        )
        if entities.get("pregnancy_or_lactation") is True:
            patient.pregnancy_or_lactation = True
        refresh_profile(patient)
        known = set(
            self.db.scalars(
                select(PatientMedicationHistoryModel.medication_name).where(
                    PatientMedicationHistoryModel.patient_id == patient.id,
                    PatientMedicationHistoryModel.source_document_id == document_id,
                )
            )
        )
        for field, status in (("medications", "current"), ("past_medications", "historical")):
            for medication_name in entities.get(field) or []:
                name = medication_name[:180]
                if name in known:
                    continue
                known.add(name)
                self.db.add(
                    PatientMedicationHistoryModel(
                        patient_id=patient.id,
                        medication_name=name,
                        status=status,
                        source_document_id=document_id,
                        validation_status="reviewed",
                    )
                )

    def _timeline(
        self,
        *,
        patient_id: int,
        event_type: str,
        title: str,
        summary: str,
        source_type: str,
        source_system: str | None,
        payload: dict[str, Any],
        user: UserModel,
        validation_status: str = "pending_review",
    ) -> None:
        self.db.add(
            PatientClinicalTimelineEventModel(
                patient_id=patient_id,
                institution_id=user.institution_id,
                event_type=event_type,
                title=title,
                summary=summary,
                source_type=source_type,
                source_system=source_system,
                payload=payload,
                validation_status=validation_status,
                created_by=user.id,
            )
        )

    def _accepted_by_document(self, patient_id: int) -> dict[int, dict[str, Any]]:
        """União dos itens aceitos por documento, em ordem de revisão."""

        result: dict[int, dict[str, Any]] = {}
        for extraction in self.db.scalars(
            select(PatientDocumentExtractionModel)
            .where(
                PatientDocumentExtractionModel.patient_id == patient_id,
                PatientDocumentExtractionModel.review_status == "accepted",
                PatientDocumentExtractionModel.accepted_entities.is_not(None),
            )
            .order_by(PatientDocumentExtractionModel.id)
        ):
            merged = result.setdefault(extraction.document_id, {})
            for key, value in (extraction.accepted_entities or {}).items():
                merged[key] = (
                    _unique([*merged.get(key, []), *value]) if isinstance(value, list) else value
                )
        return result

    @staticmethod
    def _reviewed_summary(document: PatientClinicalDocumentModel) -> str:
        """Omite o resumo derivado do texto bruto: ele não passou pela revisão por item."""

        raw = document.raw_text or ""
        # Versões anteriores gravavam os primeiros caracteres sem juntar as linhas.
        automatic = {raw[:240], " ".join(raw.split())[:240]} - {""}
        return "" if document.summary in automatic else document.summary

    def _merge_reviewed_entities(
        self,
        accepted_by_document: dict[int, dict[str, Any]],
    ) -> dict[str, list[str]]:
        merged: dict[str, list[str]] = {
            "medications": [],
            "allergies": [],
            "conditions": [],
            "mental_health_factors": [],
            "reproductive_factors": [],
            "adverse_reactions": [],
        }
        for entities in accepted_by_document.values():
            for key in merged:
                merged[key] = merge_terms(merged[key], list(entities.get(key) or []))
        return merged

    def _missing_data(
        self,
        patient: PatientModel,
        reviewed_docs: list[PatientClinicalDocumentModel],
    ) -> list[str]:
        return [
            *(["altura"] if patient.height_cm is None else []),
            *missing_labels(patient, REQUIRED_CONTEXT),
            *([] if reviewed_docs else ["documentos revisados"]),
        ]

    def _minimize_text(self, text: str, patient: PatientModel) -> str:
        minimized = re.sub(r"[\w.\-+]+@[\w.\-]+", "[email]", text)
        minimized = re.sub(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b", "[documento]", minimized)
        minimized = re.sub(
            r"\b(?:\+?55\s?)?\(?\d{2}\)?\s?\d{4,5}-?\d{4}\b",
            "[telefone]",
            minimized,
        )
        if patient.name:
            minimized = re.sub(re.escape(patient.name), "[paciente]", minimized, flags=re.I)
        return minimized


def _with_reading(
    records: list[dict[str, Any]], text: str, images: dict[int, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Diz de cada item se veio de imagem e se ficou em dúvida.

    Vale a dúvida nas palavras do item e nas que o decidem: "Nega" lido como "Mega" inverte o
    sentido sem tocar no nome do remédio. Palavra que pertence a outro item não conta.
    """

    starts = [0, *(match.end() for match in re.finditer(PAGE_BREAK, text))]
    items = Spans((record["start"], record["end"]) for record in records)
    doubts = {
        number: [
            (starts[number - 1] + first, starts[number - 1] + last)
            for first, last in page.get("uncertain", [])
        ]
        for number, page in images.items()
    }
    shared = {
        number: Spans(span for span in spans if not items.touches(*span))
        for number, spans in doubts.items()
    }
    own = {number: Spans(spans) for number, spans in doubts.items()}
    for record in records:
        scope, page = record.pop("scope"), record["page"]
        record["from_image"] = page in images
        record["uncertain"] = page in images and (
            own[page].touches(record["start"], record["end"]) or shared[page].touches(*scope)
        )
    return records


def _entity_counts(entities: dict[str, Any]) -> dict[str, int]:
    return {key: len(value) if isinstance(value, list) else 1 for key, value in entities.items()}


def _document_extraction_prompt() -> str:
    return (
        "Extraia entidades clínicas de texto minimizado para JSON. "
        "Não diagnostique, não valide automaticamente, não invente dados ausentes. "
        "Use apenas campos: medications (uso atual), past_medications (uso encerrado), "
        "allergies, conditions, observations, lab_results, "
        "adverse_reactions, mental_health_factors, reproductive_factors, "
        "pregnancy_or_lactation, notes. "
        "Tudo deve ficar pendente de revisão humana."
    )


def _unique(values: list[str]) -> list[str]:
    """Remove repetição sem alterar o texto: valor e unidade de exame precisam ficar intactos."""

    return list({" ".join(fold(value).split()): value for value in reversed(values)}.values())[::-1]
