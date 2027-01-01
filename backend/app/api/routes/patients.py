from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.pagination import TOTAL_HEADER
from app.core.auth import require_capabilities
from app.database.models import (
    PatientClinicalDocumentModel,
    PatientDocumentExtractionModel,
    PatientIdentifierModel,
    PatientPsychologicalContextModel,
    UserModel,
)
from app.database.session import DbSession, reserve_sqlite_writer
from app.domain.clinical_state import ABSENT_CODES, present_condition
from app.domain.document_review import ReviewConflictError, ReviewSelectionError
from app.domain.user import Capability
from app.repositories.patient_repository import (
    PatientFilter,
    PatientRepository,
    StalePatientError,
)
from app.schemas.care_timeline_schema import CareTimeline
from app.schemas.patient_history_schema import (
    PatientClinicalDocumentCreate,
    PatientClinicalDocumentRead,
    PatientClinicalDocumentUpload,
    PatientDocumentExtractionRead,
    PatientDocumentReviewRequest,
    PatientKnowledgeBundleRead,
)
from app.schemas.patient_schema import (
    PatientCreate,
    PatientFunctionalProfileRead,
    PatientFunctionalProfileUpdate,
    PatientIdentifierCreate,
    PatientIdentifierRead,
    PatientPsychologicalContextRead,
    PatientPsychologicalContextUpdate,
    PatientRead,
    PatientUpdate,
    QuickTriageRequest,
)
from app.services import scanned_pages
from app.services.audit_service import AuditService
from app.services.care_timeline_service import CareTimelineService
from app.services.clinical_document_ingestion import DocumentIngestionError
from app.services.clinical_profile import (
    ContradictoryAbsenceError,
    clinical_profile_badge,
    normalize_patient_payload,
    reviewed_now,
)
from app.services.controlled_vocabulary import label_for_code, merge_factors
from app.services.normalizer import merge_terms
from app.services.patient_functional_profile import PatientFunctionalProfileService
from app.services.patient_history_service import (
    DuplicateClinicalDocumentError,
    PatientHistoryService,
)
from app.services.patient_identifier_service import PatientIdentifierService
from app.services.scanned_pages import ScanError

router = APIRouter(prefix="/patients", tags=["patients"])
PatientReader = Annotated[
    UserModel, Depends(require_capabilities(Capability.PATIENT_READ))
]
PatientManager = Annotated[
    UserModel, Depends(require_capabilities(Capability.PATIENT_WRITE))
]
PatientCreator = Annotated[
    UserModel, Depends(require_capabilities(Capability.PATIENT_CREATE))
]
PsychologyReader = Annotated[
    UserModel,
    Depends(require_capabilities(Capability.PATIENT_SENSITIVE_PSYCHOLOGY_READ)),
]
PsychologyWriter = Annotated[
    UserModel, Depends(require_capabilities(Capability.PSYCHOLOGY_CONTEXT_WRITE))
]


@router.get("", response_model=list[PatientRead])
def list_patients(
    db: DbSession,
    current_user: PatientReader,
    response: Response,
    q: str | None = Query(
        default=None, max_length=120, description="Nome, alergia ou medicamento em uso."
    ),
    only: Annotated[PatientFilter | None, Query(alias="filter")] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
) -> list[PatientRead]:
    patients, total = PatientRepository(db).search(
        q, only=only, offset=(page - 1) * page_size, limit=page_size
    )
    response.headers[TOTAL_HEADER] = str(total)
    identifiers_by_patient: dict[int, list[PatientIdentifierModel]] = {}
    if patients:
        identifiers = db.query(PatientIdentifierModel).filter(
            PatientIdentifierModel.patient_id.in_([patient.id for patient in patients])
        ).order_by(PatientIdentifierModel.is_primary.desc(), PatientIdentifierModel.id).all()
        for identifier in identifiers:
            identifiers_by_patient.setdefault(identifier.patient_id, []).append(identifier)
    for patient in patients:
        _attach_patient_metadata(db, patient, identifiers_by_patient.get(patient.id, []))
    return [_patient_read(patient, current_user) for patient in patients]


@router.post("", response_model=PatientRead, status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: PatientCreate,
    db: DbSession,
    current_user: PatientCreator,
) -> PatientRead:
    repository = PatientRepository(db)
    duplicate = repository.find_duplicate(payload)
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Paciente possivelmente duplicado. Revise o cadastro existente.",
        )
    try:
        patient = repository.create(payload)
    except ContradictoryAbsenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    _attach_patient_metadata(db, patient)
    AuditService(db).record_action(
        user=current_user,
        action="patient.create",
        resource_type="patient",
        resource_id=str(patient.id),
        details={},
    )
    return _patient_read(patient, current_user)


@router.get("/{patient_id}", response_model=PatientRead)
def get_patient(patient_id: int, db: DbSession, current_user: PatientReader) -> PatientRead:
    patient = PatientRepository(db).get(patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    patient.clinical_profile_badge = clinical_profile_badge(
        patient.clinical_profile_completeness_score or 0
    )
    _attach_patient_metadata(db, patient)
    return _patient_read(patient, current_user)


@router.put("/{patient_id}", response_model=PatientRead)
def update_patient(
    patient_id: int,
    payload: PatientUpdate,
    db: DbSession,
    current_user: PatientManager,
) -> PatientRead:
    repository = PatientRepository(db)
    patient = repository.get(patient_id, capability="patient.write", lock=True)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    before = {column.name: getattr(patient, column.name) for column in patient.__table__.columns}
    try:
        updated = repository.update(patient, payload)
    except StalePatientError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    _attach_patient_metadata(db, updated)
    AuditService(db).record_action(
        user=current_user,
        action="patient.update",
        resource_type="patient",
        resource_id=str(updated.id),
        # Só quais campos mudaram: nome, contato e valores ficam no cadastro.
        details={
            "changed": sorted(
                name
                for name, value in before.items()
                if getattr(updated, name) != value and not name.startswith("clinical_profile_")
            )
        },
    )
    return _patient_read(updated, current_user)


@router.patch("/{patient_id}/quick-triage", response_model=PatientRead)
def quick_triage_patient(
    patient_id: int,
    payload: QuickTriageRequest,
    db: DbSession,
    current_user: PatientManager,
) -> PatientRead:
    repository = PatientRepository(db)
    patient = repository.get(patient_id, capability="patient.write", lock=True)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )

    before = {
        "renal_condition": patient.renal_condition,
        "hepatic_condition": patient.hepatic_condition,
        "cardiac_condition": patient.cardiac_condition,
        "gastrointestinal_history": patient.gastrointestinal_history,
        "allergies": list(patient.allergies or []),
        "current_medications": list(patient.current_medications or []),
        "adverse_reactions": list(patient.adverse_reactions or []),
    }
    conflicts: list[str] = []

    values = {
        "renal_condition": _triage_value(
            payload.renal_condition,
            patient.renal_condition,
            "funcao_renal_a_revisar",
        ),
        "hepatic_condition": _triage_value(
            payload.hepatic_condition,
            patient.hepatic_condition,
            "funcao_hepatica_a_revisar",
        ),
        "cardiac_condition": _triage_value(
            payload.cardiac_condition,
            patient.cardiac_condition,
            "risco_cardiovascular_a_revisar",
        ),
        "gastrointestinal_history": _triage_value(
            payload.gastrointestinal_history,
            patient.gastrointestinal_history,
            "historico_gastrointestinal_a_revisar",
        ),
        "hypertension": (
            patient.hypertension if payload.hypertension is None else payload.hypertension
        ),
        "diabetes": patient.diabetes if payload.diabetes is None else payload.diabetes,
        "pregnancy_or_lactation": (
            patient.pregnancy_or_lactation
            if payload.pregnancy_or_lactation is None
            else payload.pregnancy_or_lactation
        ),
        "allergies": merge_terms(patient.allergies, payload.allergies),
        "current_medications": merge_terms(
            patient.current_medications,
            payload.current_medications,
        ),
        "mental_health_factors": merge_terms(
            patient.mental_health_factors,
            payload.mental_health_factors,
        ),
        "reproductive_gynecologic_factors": merge_terms(
            patient.reproductive_gynecologic_factors,
            payload.reproductive_gynecologic_factors,
        ),
        "adverse_reactions": merge_terms(patient.adverse_reactions, payload.adverse_reactions),
        "clinical_notes": payload.clinical_notes or patient.clinical_notes,
        "clinical_profile_reviewed_at": reviewed_now(),
        "confirmed_absent": sorted(
            {*(patient.confirmed_absent or []), *payload.confirmed_absent}
        ),
    }
    if payload.condition_to_review:
        values["comorbidities"] = merge_terms(patient.comorbidities, [payload.condition_to_review])

    for field in ("renal_condition", "hepatic_condition", "cardiac_condition"):
        if before[field] and values[field] and before[field] != values[field]:
            conflicts.append(field)

    try:
        normalized = normalize_patient_payload(values, patient)
    except ContradictoryAbsenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    for field, value in normalized.items():
        setattr(patient, field, value)
    db.flush()
    db.refresh(patient)
    patient.clinical_profile_badge = clinical_profile_badge(
        patient.clinical_profile_completeness_score or 0
    )
    _attach_patient_metadata(db, patient)
    AuditService(db).record_action(
        user=current_user,
        action="patient.quick_triage",
        resource_type="patient",
        resource_id=str(patient.id),
        details={
            "before": before,
            "after_score": patient.clinical_profile_completeness_score,
            "conflicts": conflicts,
        },
    )
    return _patient_read(patient, current_user)


@router.get("/{patient_id}/identifiers", response_model=list[PatientIdentifierRead])
def list_patient_identifiers(
    patient_id: int,
    db: DbSession,
    _current_user: PatientReader,
) -> list[PatientIdentifierRead]:
    patient = PatientRepository(db).get(patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    return PatientIdentifierService(db).list_for_patient(patient_id)


@router.get("/{patient_id}/functional-profile", response_model=PatientFunctionalProfileRead)
def get_functional_profile(
    patient_id: int,
    db: DbSession,
    _current_user: PatientReader,
) -> PatientFunctionalProfileRead:
    patient = PatientRepository(db).get(patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    return PatientFunctionalProfileService(db).read_for_patient(patient_id)


@router.put("/{patient_id}/functional-profile", response_model=PatientFunctionalProfileRead)
def update_functional_profile(
    patient_id: int,
    payload: PatientFunctionalProfileUpdate,
    db: DbSession,
    current_user: PatientManager,
) -> PatientFunctionalProfileRead:
    patient = PatientRepository(db).get(patient_id, capability="patient.write")
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    service = PatientFunctionalProfileService(db)
    profile = service.upsert(patient_id, payload)
    read_profile = service._to_read(profile)
    AuditService(db).record_action(
        user=current_user,
        action="patient.functional_profile.update",
        resource_type="patient",
        resource_id=str(patient_id),
        details={
            "unknown_fields": read_profile.unknown_fields,
            "source": read_profile.source,
        },
    )
    return read_profile


@router.get(
    "/{patient_id}/documents",
    response_model=list[PatientClinicalDocumentRead],
)
def list_patient_documents(
    patient_id: int,
    db: DbSession,
    _current_user: PatientReader,
) -> list[PatientClinicalDocumentRead]:
    patient = PatientRepository(db).get(patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    return PatientHistoryService(db).list_documents(patient_id)


@router.post(
    "/{patient_id}/documents",
    response_model=PatientClinicalDocumentRead,
    status_code=status.HTTP_201_CREATED,
)
def create_patient_document(
    patient_id: int,
    payload: PatientClinicalDocumentCreate,
    db: DbSession,
    current_user: PatientManager,
) -> PatientClinicalDocumentRead:
    patient = PatientRepository(db).get(patient_id, capability="patient.write")
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    try:
        return PatientHistoryService(db).create_document(patient, payload, current_user)
    except DuplicateClinicalDocumentError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post(
    "/{patient_id}/documents/upload",
    response_model=PatientClinicalDocumentRead,
    status_code=status.HTTP_201_CREATED,
)
def upload_patient_document(
    patient_id: int,
    payload: PatientClinicalDocumentUpload,
    db: DbSession,
    current_user: PatientManager,
) -> PatientClinicalDocumentRead:
    patient = PatientRepository(db).get(patient_id, capability="patient.write")
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    try:
        return PatientHistoryService(db).upload_document(patient, payload, current_user)
    except DocumentIngestionError as exc:
        code = (
            status.HTTP_413_CONTENT_TOO_LARGE
            if exc.code == "size"
            else status.HTTP_422_UNPROCESSABLE_CONTENT
        )
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    except DuplicateClinicalDocumentError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/{patient_id}/documents/{document_id}/file", response_class=Response)
def download_patient_document(
    patient_id: int,
    document_id: int,
    db: DbSession,
    current_user: PatientReader,
) -> Response:
    patient = PatientRepository(db).get(patient_id)
    document = db.get(PatientClinicalDocumentModel, document_id) if patient else None
    if document is None or document.patient_id != patient_id or document.file is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Arquivo não encontrado.")
    AuditService(db).record_action(
        user=current_user,
        action="patient.document.downloaded",
        resource_type="patient_document",
        resource_id=str(document.id),
        status="success",
        details={"patient_id": patient_id, "sha256": document.file.sha256},
    )
    return Response(
        content=document.file.content,
        media_type=document.file.media_type,
        headers={
            # Nome neutro: o título pode conter informação clínica.
            "Content-Disposition": f'attachment; filename="documento-{document.id}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/{patient_id}/documents/{document_id}/extraction",
    response_model=PatientDocumentExtractionRead,
)
def read_latest_patient_document_extraction(
    patient_id: int,
    document_id: int,
    db: DbSession,
    _current_user: PatientReader,
) -> PatientDocumentExtractionRead:
    """Última proposta do documento, para retomar a revisão sem extrair de novo."""

    patient = PatientRepository(db).get(patient_id)
    extraction = (
        PatientHistoryService(db).latest_extraction(patient_id, document_id) if patient else None
    )
    if extraction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Extração clínica não encontrada."
        )
    return extraction


@router.post(
    "/{patient_id}/documents/{document_id}/read-scans",
    response_model=PatientClinicalDocumentRead,
)
def read_scanned_pages(
    patient_id: int,
    document_id: int,
    db: DbSession,
    current_user: PatientManager,
) -> PatientClinicalDocumentRead:
    """Lê no próprio servidor as páginas sem texto. O que não couber no tempo segue pendente."""

    patient = PatientRepository(db).get(patient_id, capability="patient.write")
    document = db.get(PatientClinicalDocumentModel, document_id) if patient else None
    if document is None or document.patient_id != patient_id:
        raise HTTPException(status_code=404, detail="Documento não encontrado.")
    service = PatientHistoryService(db)
    pending = service.unread_scans(document)
    if not pending:
        return document
    content = document.file.content
    # A leitura leva segundos: encerra a transação para não segurar as gravações dos outros.
    db.commit()
    try:
        pages = scanned_pages.read(content, pending)
    except ScanError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS
            if exc.code == "ocr_busy"
            else status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    reserve_sqlite_writer(db, "POST")
    return service.save_scans(document, pages, current_user)


@router.post(
    "/{patient_id}/documents/{document_id}/extract",
    response_model=PatientDocumentExtractionRead,
)
def extract_patient_document(
    patient_id: int,
    document_id: int,
    db: DbSession,
    current_user: PatientManager,
) -> PatientDocumentExtractionRead:
    patient = PatientRepository(db).get(patient_id, capability="patient.write")
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    document = db.get(PatientClinicalDocumentModel, document_id)
    if document is None or document.patient_id != patient_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Documento clínico não encontrado.",
        )
    return PatientHistoryService(db).extract_document(patient, document, current_user)


@router.post(
    "/{patient_id}/document-extractions/{extraction_id}/review",
    response_model=PatientDocumentExtractionRead,
)
def review_patient_document_extraction(
    patient_id: int,
    extraction_id: int,
    payload: PatientDocumentReviewRequest,
    db: DbSession,
    current_user: PatientManager,
) -> PatientDocumentExtractionRead:
    patient = PatientRepository(db).get(patient_id, capability="patient.write")
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    extraction = db.get(PatientDocumentExtractionModel, extraction_id)
    if extraction is None or extraction.patient_id != patient_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Extração clínica não encontrada.",
        )
    try:
        return PatientHistoryService(db).review_extraction(
            patient,
            extraction,
            decision=payload.decision,
            accepted_entities=payload.accepted_entities,
            user=current_user,
            justification=payload.justification,
        )
    except ReviewSelectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except ReviewConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/{patient_id}/care-timeline", response_model=CareTimeline)
def care_timeline(
    patient_id: int,
    db: DbSession,
    current_user: PatientReader,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100_000),
) -> dict:
    if PatientRepository(db).get(patient_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    return CareTimelineService(db, current_user).read(patient_id, limit=limit, offset=offset)


@router.get(
    "/{patient_id}/knowledge-bundle",
    response_model=PatientKnowledgeBundleRead,
)
def patient_knowledge_bundle(
    patient_id: int,
    db: DbSession,
    _current_user: PatientReader,
) -> PatientKnowledgeBundleRead:
    patient = PatientRepository(db).get(patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    return PatientHistoryService(db).knowledge_bundle(patient)


@router.post(
    "/{patient_id}/identifiers",
    response_model=PatientIdentifierRead,
    status_code=status.HTTP_201_CREATED,
)
def create_patient_identifier(
    patient_id: int,
    payload: PatientIdentifierCreate,
    db: DbSession,
    current_user: PatientManager,
) -> PatientIdentifierRead:
    patient = PatientRepository(db).get(patient_id, capability="patient.write")
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    try:
        identifier = PatientIdentifierService(db).create(
            patient_id=patient_id,
            identifier_type=payload.identifier_type,
            identifier_value=payload.identifier_value,
            issuing_system=payload.issuing_system,
            is_primary=payload.is_primary,
            typed_here=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    AuditService(db).record_action(
        user=current_user,
        action="patient.identifier.create",
        resource_type="patient",
        resource_id=str(patient_id),
        details={
            "identifier_type": identifier.identifier_type,
            "issuing_system": identifier.issuing_system,
            "display_masked": identifier.display_masked,
        },
    )
    return identifier


@router.get("/{patient_id}/clinical-context", response_model=dict)
def patient_clinical_context(
    patient_id: int,
    db: DbSession,
    _current_user: PatientReader,
) -> dict:
    patient = PatientRepository(db).get(patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Paciente não encontrado."
        )
    factors = [
        factor
        for factor in [
            *(
                label_for_code(present_condition(field, getattr(patient, field)))
                for field in ABSENT_CODES
            ),
            "hipertensão" if patient.hypertension else None,
            "diabetes" if patient.diabetes else None,
            *(patient.allergies or []),
            *(patient.adverse_reactions or []),
            *(patient.current_medications or []),
        ]
        if factor
    ]
    return {
        "patient_id": patient.id,
        "patient_name": patient.name,
        "nodes": [
            {"id": "patient", "label": patient.name, "type": "Paciente"},
            *[
                {"id": f"factor-{index}", "label": factor, "type": "Fator clínico"}
                for index, factor in enumerate(factors)
            ],
        ],
        "edges": [
            {"from": "patient", "to": f"factor-{index}", "label": "possui histórico"}
            for index, _factor in enumerate(factors)
        ],
        "clinical_profile_completeness_score": patient.clinical_profile_completeness_score or 0,
        "educational_notice": "Mapa lógico demonstrativo; não é grafo clínico validado.",
    }


@router.get(
    "/{patient_id}/psychological-context",
    response_model=PatientPsychologicalContextRead,
)
def get_patient_psychological_context(
    patient_id: int,
    db: DbSession,
    current_user: PsychologyReader,
    purpose: str = Query(default="treatment"),
) -> PatientPsychologicalContextRead:
    patient = PatientRepository(db).get(
        patient_id,
        capability=Capability.PATIENT_SENSITIVE_PSYCHOLOGY_READ.value,
        purpose=purpose,
    )
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contexto psicológico não encontrado para a finalidade informada.",
        )
    context = db.query(PatientPsychologicalContextModel).filter_by(
        patient_id=patient_id
    ).one_or_none()
    if context is None or context.purpose != purpose:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contexto psicológico não encontrado para a finalidade informada.",
        )
    AuditService(db).record_action(
        user=current_user,
        action="patient.psychological_context.read",
        resource_type="patient_psychological_context",
        resource_id=str(context.id),
        status="accessed",
        details={"patient_id": patient.id, "purpose": purpose, "content_logged": False},
    )
    return context


@router.put(
    "/{patient_id}/psychological-context",
    response_model=PatientPsychologicalContextRead,
)
def update_patient_psychological_context(
    patient_id: int,
    payload: PatientPsychologicalContextUpdate,
    db: DbSession,
    current_user: PsychologyWriter,
) -> PatientPsychologicalContextRead:
    patient = PatientRepository(db).get(
        patient_id,
        capability=Capability.PSYCHOLOGY_CONTEXT_WRITE.value,
        purpose=payload.purpose,
        lock=True,
    )
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Paciente não encontrado.",
        )
    context = db.query(PatientPsychologicalContextModel).filter_by(
        patient_id=patient_id
    ).one_or_none()
    values = payload.model_dump()
    factors = "mental_health_factors"
    previous = merge_factors(factors, [], context.medication_safety_factors if context else [])
    if context is None:
        context = PatientPsychologicalContextModel(
            patient_id=patient.id,
            institution_id=patient.institution_id,
            updated_by_user_id=current_user.id,
            **values,
        )
        db.add(context)
    else:
        for field, value in values.items():
            setattr(context, field, value)
        context.updated_by_user_id = current_user.id
    # O motor e os relatórios recebem apenas os fatores minimizados, nunca as notas.
    # O que veio de outro lugar do prontuário fica; só sai o que este contexto deixou de citar.
    kept = [factor for factor in patient.mental_health_factors or [] if factor not in previous]
    patient.mental_health_factors = merge_factors(factors, kept, payload.medication_safety_factors)
    db.flush()
    AuditService(db).record_action(
        user=current_user,
        action="patient.psychological_context.update",
        resource_type="patient_psychological_context",
        resource_id=str(context.id),
        status="updated",
        details={
            "patient_id": patient.id,
            "purpose": payload.purpose,
            "safety_factor_count": len(patient.mental_health_factors),
            "content_logged": False,
        },
    )
    db.flush()
    db.refresh(context)
    return context


def _triage_value(
    incoming: bool | str | None,
    existing: str | None,
    default_code: str,
) -> str | None:
    if isinstance(incoming, str):
        return incoming or existing
    if incoming:
        return default_code
    return existing


def _attach_patient_metadata(db: Session, patient, identifiers=None) -> None:
    patient.clinical_profile_badge = clinical_profile_badge(
        patient.clinical_profile_completeness_score or 0
    )
    patient.identifiers = (
        identifiers
        if identifiers is not None
        else PatientIdentifierService(db).list_for_patient(patient.id)
    )
    patient.possible_duplicate_matches = []


def _patient_read(patient, _user: UserModel) -> PatientRead:
    """Expõe somente fatores minimizados; notas psicológicas vivem em outro segmento."""

    return PatientRead.model_validate(patient)
