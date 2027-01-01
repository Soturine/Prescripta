from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.pagination import PageParams
from app.core.auth import require_any_capability, require_capabilities
from app.core.config import is_local_environment, settings
from app.database.models import ClinicalImportBatchModel, ClinicalSourceRecordModel, UserModel
from app.database.session import DbSession
from app.domain.user import Capability
from app.integrations.adapters.csv.csv_importer import CsvImporter
from app.integrations.adapters.errors import ImportFormatError
from app.integrations.adapters.fhir.fhir_bundle_importer import (
    FhirBundleImporter,
    FhirBundleValidationError,
)
from app.integrations.adapters.json.generic_json_importer import GenericJsonImporter
from app.integrations.services.clinical_reconciliation_service import (
    ClinicalReconciliationService,
    ReconciliationConflictError,
)
from app.integrations.services.integration_service import IntegrationService
from app.integrations.services.smart_launch import STATE_SECONDS, SmartLaunch, returning
from app.schemas.integration_schema import (
    ClinicalImportBatchRead,
    ClinicalReconciliationItemRead,
    ClinicalReconciliationRead,
    ClinicalSourceRecordRead,
    CsvImportRequest,
    FhirBundleImportRequest,
    GenericJsonImportRequest,
    ImportPatientLink,
    ImportReviewRequest,
    ReconciliationDecisionRequest,
    SmartFinish,
    SmartStart,
    SmartStarted,
)
from app.services.canonical_json import canonical_sha256
from app.services.object_authorization import ObjectAuthorizationService

router = APIRouter(prefix="/integrations", tags=["integrations"])
SMART_COOKIE = "prescripta_smart"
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


@contextmanager
def _format_checked() -> Iterator[None]:
    try:
        yield
    except (FhirBundleValidationError, ImportFormatError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.post("/fhir/import-bundle", response_model=ClinicalImportBatchRead)
def import_fhir_bundle(
    payload: FhirBundleImportRequest,
    db: DbSession,
    current_user: ImportManager,
) -> ClinicalImportBatchRead:
    with _format_checked():
        records = FhirBundleImporter().import_bundle(payload.bundle)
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
    with _format_checked():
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
    with _format_checked():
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


@router.get("/smart/issuers")
def list_smart_issuers(_user: ImportManager) -> list[str]:
    return sorted(settings.smart_issuers)


@router.post("/smart/start")
def start_smart_launch(
    payload: SmartStart, db: DbSession, current_user: ImportManager, response: Response
) -> SmartStarted:
    _check_target(db, current_user, payload.patient_id)
    url, sealed = SmartLaunch(payload.issuer).start(
        user_id=current_user.id,
        patient_id=payload.patient_id,
        authorized_by=payload.authorized_by,
        purpose=payload.purpose,
        launch=payload.launch,
    )
    response.set_cookie(
        SMART_COOKIE,
        sealed,
        max_age=STATE_SECONDS,
        path=f"{settings.api_prefix}/integrations/smart",
        httponly=True,
        secure=not is_local_environment(settings.environment),
        samesite="lax",
    )
    return SmartStarted(authorize_url=url)


@router.post("/smart/finish", response_model=ClinicalImportBatchRead)
def finish_smart_launch(
    payload: SmartFinish,
    db: DbSession,
    current_user: ImportManager,
    response: Response,
    sealed: Annotated[str | None, Cookie(alias=SMART_COOKIE)] = None,
) -> ClinicalImportBatchRead:
    trip = returning(sealed, payload.state, current_user.id)
    found = SmartLaunch(trip.issuer).finish(trip, payload.code)
    batch = _create_import_batch(
        db,
        source_system=trip.issuer[:120],
        source_type="smart_launch",
        records=found.records,
        user=current_user,
        patient_id=trip.patient_id,
        consent_confirmed=True,
        authorized_by=trip.authorized_by,
        purpose=trip.purpose,
        idempotency_key=trip.state,
        source_hash=canonical_sha256(found.bundle),
        notices=found.notices,
    )
    response.delete_cookie(SMART_COOKIE, path=f"{settings.api_prefix}/integrations/smart")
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
    try:
        updated = service.accept_batch(batch, current_user)
    except ReconciliationConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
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
    try:
        updated = service.reject_batch(batch, current_user, reason=payload.reason)
    except ReconciliationConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _read_batch(db, updated)


@router.post("/imports/{batch_id}/patient", response_model=ClinicalImportBatchRead)
def link_import_to_patient(
    batch_id: int,
    payload: ImportPatientLink,
    db: DbSession,
    current_user: ImportManager,
) -> ClinicalImportBatchRead:
    batch = _get_batch_or_404(db, batch_id, current_user)
    _check_target(db, current_user, payload.patient_id)
    try:
        linked = IntegrationService(db).link_patient(batch, payload.patient_id, current_user)
    except ReconciliationConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _read_batch(db, linked)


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
    except ReconciliationConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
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
    try:
        return ClinicalReconciliationService(db).accept_all_without_conflict(batch, current_user)
    except ReconciliationConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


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


def _check_target(db: Session, user: UserModel, patient_id: int | None) -> None:
    if patient_id is not None and not ObjectAuthorizationService(db).require_patient(
        user, patient_id
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )


def _create_import_batch(db: Session, **kwargs) -> ClinicalImportBatchModel:
    _check_target(db, kwargs["user"], kwargs["patient_id"])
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
