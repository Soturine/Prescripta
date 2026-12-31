from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.pagination import PageParams
from app.core.auth import require_any_capability, require_capabilities
from app.database.models import ClinicalImportBatchModel, ClinicalSourceRecordModel, UserModel
from app.database.session import get_db
from app.domain.user import Capability
from app.integrations.adapters.csv.csv_importer import CsvImporter
from app.integrations.adapters.fhir.fhir_bundle_importer import FhirBundleImporter
from app.integrations.adapters.json.generic_json_importer import GenericJsonImporter
from app.integrations.services.clinical_reconciliation_service import (
    ClinicalReconciliationService,
    ReconciliationConflictError,
)
from app.integrations.services.integration_service import IntegrationService
from app.schemas.integration_schema import (
    ClinicalImportBatchRead,
    ClinicalReconciliationItemRead,
    ClinicalReconciliationRead,
    ClinicalSourceRecordRead,
    CsvImportRequest,
    FhirBundleImportRequest,
    GenericJsonImportRequest,
    ImportReviewRequest,
    ReconciliationDecisionRequest,
)
from app.services.canonical_json import canonical_sha256
from app.services.object_authorization import ObjectAuthorizationService

router = APIRouter(prefix="/integrations", tags=["integrations"])
DbSession = Annotated[Session, Depends(get_db)]
ImportReader = Annotated[
    UserModel,
    Depends(
        require_any_capability(
            Capability.RECONCILIATION_REVIEW,
            Capability.AUDIT_READ,
        )
    ),
]
ImportManager = Annotated[
    UserModel, Depends(require_capabilities(Capability.RECONCILIATION_REVIEW))
]


@router.post("/fhir/import-bundle", response_model=ClinicalImportBatchRead)
def import_fhir_bundle(
    payload: FhirBundleImportRequest,
    db: DbSession,
    current_user: ImportManager,
) -> ClinicalImportBatchRead:
    try:
        records = FhirBundleImporter().import_bundle(payload.bundle)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    batch = _create_import_batch(
        db,
        source_system=payload.source_system,
        source_type="fhir_bundle",
        records=records,
        user=current_user,
        patient_id=payload.patient_id,
        consent_confirmed=payload.consent_confirmed,
        authorized_by=payload.authorized_by,
        purpose=payload.purpose,
        idempotency_key=payload.idempotency_key,
        source_hash=canonical_sha256(payload.bundle),
    )
    return _read_batch(db, batch)


@router.post("/json/import", response_model=ClinicalImportBatchRead)
def import_json_payload(
    payload: GenericJsonImportRequest,
    db: DbSession,
    current_user: ImportManager,
) -> ClinicalImportBatchRead:
    records = GenericJsonImporter().import_payload(payload.payload)
    batch = _create_import_batch(
        db,
        source_system=payload.source_system,
        source_type="generic_json",
        records=records,
        user=current_user,
        patient_id=payload.patient_id,
        consent_confirmed=payload.consent_confirmed,
        authorized_by=payload.authorized_by,
        purpose=payload.purpose,
    )
    return _read_batch(db, batch)


@router.post("/csv/import", response_model=ClinicalImportBatchRead)
def import_csv_payload(
    payload: CsvImportRequest,
    db: DbSession,
    current_user: ImportManager,
) -> ClinicalImportBatchRead:
    records = CsvImporter().import_text(payload.csv_text)
    batch = _create_import_batch(
        db,
        source_system=payload.source_system,
        source_type="csv",
        records=records,
        user=current_user,
        patient_id=payload.patient_id,
        consent_confirmed=payload.consent_confirmed,
        authorized_by=payload.authorized_by,
        purpose=payload.purpose,
    )
    return _read_batch(db, batch)


@router.get("/imports", response_model=list[ClinicalImportBatchRead])
def list_imports(
    db: DbSession, current_user: ImportReader, page: PageParams
) -> list[ClinicalImportBatchRead]:
    service = IntegrationService(db)
    batches = page.apply(db, service.batches_query(current_user))
    records = service.records_of([batch.id for batch in batches])
    return [_batch_response(batch, records.get(batch.id, [])) for batch in batches]


@router.get("/imports/{batch_id}", response_model=ClinicalImportBatchRead)
def get_import(
    batch_id: int,
    db: DbSession,
    current_user: ImportReader,
) -> ClinicalImportBatchRead:
    batch = _get_batch_or_404(db, batch_id, current_user)
    return _read_batch(db, batch)


@router.post("/imports/{batch_id}/accept", response_model=ClinicalImportBatchRead)
def accept_import(
    batch_id: int,
    db: DbSession,
    current_user: ImportManager,
) -> ClinicalImportBatchRead:
    service = IntegrationService(db)
    batch = _get_batch_or_404(db, batch_id, current_user)
    updated = service.accept_batch(batch, current_user)
    return _read_batch(db, updated)


@router.post("/imports/{batch_id}/reject", response_model=ClinicalImportBatchRead)
def reject_import(
    batch_id: int,
    payload: ImportReviewRequest,
    db: DbSession,
    current_user: ImportManager,
) -> ClinicalImportBatchRead:
    service = IntegrationService(db)
    batch = _get_batch_or_404(db, batch_id, current_user)
    updated = service.reject_batch(batch, current_user, reason=payload.reason)
    return _read_batch(db, updated)


@router.get("/imports/{batch_id}/reconciliation", response_model=ClinicalReconciliationRead)
def get_import_reconciliation(
    batch_id: int,
    db: DbSession,
    current_user: ImportReader,
) -> ClinicalReconciliationRead:
    batch = _get_batch_or_404(db, batch_id, current_user)
    return ClinicalReconciliationService(db).build(batch)


@router.post(
    "/imports/{batch_id}/reconciliation/items/{item_id}/accept",
    response_model=ClinicalReconciliationItemRead,
)
def accept_reconciliation_item(
    batch_id: int,
    item_id: str,
    payload: ReconciliationDecisionRequest,
    db: DbSession,
    current_user: ImportManager,
) -> ClinicalReconciliationItemRead:
    batch = _get_batch_or_404(db, batch_id, current_user)
    try:
        return ClinicalReconciliationService(db).accept_item(
            batch,
            item_id,
            current_user,
            justification=payload.justification,
        )
    except ReconciliationConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/imports/{batch_id}/reconciliation/items/{item_id}/reject",
    response_model=ClinicalReconciliationItemRead,
)
def reject_reconciliation_item(
    batch_id: int,
    item_id: str,
    payload: ReconciliationDecisionRequest,
    db: DbSession,
    current_user: ImportManager,
) -> ClinicalReconciliationItemRead:
    batch = _get_batch_or_404(db, batch_id, current_user)
    try:
        return ClinicalReconciliationService(db).reject_item(
            batch,
            item_id,
            current_user,
            justification=payload.justification,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/imports/{batch_id}/reconciliation/accept-safe",
    response_model=ClinicalReconciliationRead,
)
def accept_reconciliation_items_without_conflict(
    batch_id: int,
    db: DbSession,
    current_user: ImportManager,
) -> ClinicalReconciliationRead:
    batch = _get_batch_or_404(db, batch_id, current_user)
    return ClinicalReconciliationService(db).accept_all_without_conflict(batch, current_user)


def _get_batch_or_404(
    db: Session, batch_id: int, current_user: UserModel
) -> ClinicalImportBatchModel:
    access = ObjectAuthorizationService(db)
    batch = access.find(ClinicalImportBatchModel, batch_id)
    if batch is None or not access.can_read_import(current_user, batch):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Importação clínica não encontrada.",
        )
    return batch


def _create_import_batch(db: Session, **kwargs) -> ClinicalImportBatchModel:
    patient_id = kwargs["patient_id"]
    if patient_id is not None and not ObjectAuthorizationService(db).require_patient(
        kwargs["user"], patient_id
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    try:
        return IntegrationService(db).create_import_batch(**kwargs)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


def _read_batch(db: Session, batch: ClinicalImportBatchModel) -> ClinicalImportBatchRead:
    return _batch_response(batch, IntegrationService(db).list_records(batch.id))


def _batch_response(
    batch: ClinicalImportBatchModel, records: list[ClinicalSourceRecordModel]
) -> ClinicalImportBatchRead:
    return ClinicalImportBatchRead(
        id=batch.id,
        source_system=batch.source_system,
        source_type=batch.source_type,
        imported_by=batch.imported_by,
        patient_id=batch.patient_id,
        consent_id=batch.consent_id,
        status=batch.status,
        imported_at=batch.imported_at,
        finished_at=batch.finished_at,
        errors=list(batch.errors or []),
        records=[ClinicalSourceRecordRead.model_validate(record) for record in records],
    )
