from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.pagination import TOTAL_HEADER, PageParams
from app.core.auth import require_capabilities, require_operator
from app.database.models import UserModel
from app.database.session import DbSession
from app.domain.user import Capability
from app.repositories.medication_repository import MedicationRepository
from app.schemas.counseling_schema import (
    MedicationCounselingGenerateRequest,
    MedicationCounselingReviewRequest,
    MedicationCounselingSummaryRead,
)
from app.schemas.medication_knowledge_schema import (
    MedicationBulkImportRequest,
    MedicationKnowledgeCurationRead,
    MedicationKnowledgeLookupRequest,
    MedicationKnowledgeReviewRequest,
)
from app.schemas.medication_schema import MedicationCreate, MedicationRead, MedicationUpdate
from app.services.adverse_effect_taxonomy import taxonomy_snapshot
from app.services.audit_service import AuditService
from app.services.medication_counseling_service import MedicationCounselingService
from app.services.medication_knowledge_service import (
    KnowledgeAlreadyReviewedError,
    MedicationKnowledgeService,
)

router = APIRouter(prefix="/medications", tags=["medications"])
MedicationReader = Annotated[
    UserModel,
    Depends(require_capabilities(Capability.MEDICATION_READ)),
]
# O catálogo e os resumos são os mesmos para todas as organizações, inclusive os tetos de dose.
MedicationManager = Annotated[UserModel, Depends(require_operator(Capability.MEDICATION_MANAGE))]
CounselingReader = Annotated[
    UserModel,
    Depends(require_capabilities(Capability.MEDICATION_READ)),
]
CounselingManager = MedicationManager


@router.get("", response_model=list[MedicationRead])
def list_medications(
    db: DbSession,
    _current_user: MedicationReader,
    response: Response,
    q: str | None = Query(
        default=None, max_length=120, description="Marca, princípio ativo, outro nome ou classe."
    ),
    validation_status: str | None = Query(default=None, max_length=40),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
) -> list[MedicationRead]:
    found, total = MedicationRepository(db).search(
        q, validation_status=validation_status, offset=(page - 1) * page_size, limit=page_size
    )
    response.headers[TOTAL_HEADER] = str(total)
    return found


def _check_owner(payload: MedicationCreate | MedicationUpdate, user: UserModel) -> None:
    if payload.institution_id not in {None, user.institution_id}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="O medicamento só pode ser do catálogo comum ou da sua organização.",
        )


@router.post("", response_model=MedicationRead, status_code=status.HTTP_201_CREATED)
def create_medication(
    payload: MedicationCreate,
    db: DbSession,
    current_user: MedicationManager,
) -> MedicationRead:
    _check_owner(payload, current_user)
    medication = MedicationRepository(db).create(payload)
    AuditService(db).record_action(
        user=current_user,
        action="medication.create",
        resource_type="medication",
        resource_id=str(medication.id),
        details={"brand_name": medication.brand_name},
    )
    return medication


@router.get("/adverse-effect-taxonomy", response_model=list[dict])
def adverse_effect_taxonomy(_current_user: CounselingReader) -> list[dict]:
    return taxonomy_snapshot()


@router.post("/knowledge/lookup", response_model=MedicationKnowledgeCurationRead)
def medication_knowledge_lookup(
    payload: MedicationKnowledgeLookupRequest,
    db: DbSession,
    current_user: MedicationManager,
) -> MedicationKnowledgeCurationRead:
    return MedicationKnowledgeService(db).lookup(payload, user=current_user)


@router.post("/knowledge/bulk-import", response_model=list[MedicationKnowledgeCurationRead])
def medication_knowledge_bulk_import(
    payload: MedicationBulkImportRequest,
    db: DbSession,
    current_user: MedicationManager,
) -> list[MedicationKnowledgeCurationRead]:
    return MedicationKnowledgeService(db).bulk_import(payload, user=current_user)


@router.get("/knowledge/curation-queue", response_model=list[MedicationKnowledgeCurationRead])
def medication_knowledge_queue(
    db: DbSession,
    _current_user: MedicationReader,
    page: PageParams,
    review_status: str | None = None,
) -> list[MedicationKnowledgeCurationRead]:
    return page.apply(db, MedicationKnowledgeService(db).queue_query(review_status))


@router.post(
    "/knowledge/curation-queue/{item_id}/review",
    response_model=MedicationKnowledgeCurationRead,
)
def review_medication_knowledge(
    item_id: int,
    payload: MedicationKnowledgeReviewRequest,
    db: DbSession,
    current_user: MedicationManager,
) -> MedicationKnowledgeCurationRead:
    try:
        return MedicationKnowledgeService(db).review(item_id, payload, user=current_user)
    except KnowledgeAlreadyReviewedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/{medication_id}/counseling-summary",
    response_model=MedicationCounselingSummaryRead | None,
)
def get_counseling_summary(
    medication_id: int,
    db: DbSession,
    _current_user: CounselingReader,
) -> MedicationCounselingSummaryRead | None:
    medication = MedicationRepository(db).get(medication_id)
    if medication is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Medicamento não encontrado."
        )
    service = MedicationCounselingService(db)
    return service.read_model(service.get_best_for_medication(medication))


@router.post(
    "/{medication_id}/counseling-summary/generate",
    response_model=MedicationCounselingSummaryRead,
)
def generate_counseling_summary(
    medication_id: int,
    payload: MedicationCounselingGenerateRequest,
    db: DbSession,
    current_user: CounselingManager,
) -> MedicationCounselingSummaryRead:
    medication = MedicationRepository(db).get(medication_id)
    if medication is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Medicamento não encontrado."
        )
    summary = MedicationCounselingService(db).generate_for_medication(
        medication,
        source_text=payload.source_text,
        force_regenerate=payload.force_regenerate,
        provider_name=payload.provider_name,
    )
    AuditService(db).record_action(
        user=current_user,
        action="medication_counseling.generate",
        resource_type="medication",
        resource_id=str(medication.id),
        details={
            "summary_id": summary.id,
            "source_id": summary.source_id,
            "status": summary.validation_status,
            "generated_by": summary.generated_by,
            "provider": summary.provider_name,
            "requires_review": summary.requires_review,
        },
    )
    return MedicationCounselingSummaryRead.model_validate(summary)


@router.post(
    "/{medication_id}/counseling-summary/review",
    response_model=MedicationCounselingSummaryRead,
)
def review_counseling_summary(
    medication_id: int,
    payload: MedicationCounselingReviewRequest,
    db: DbSession,
    current_user: CounselingManager,
) -> MedicationCounselingSummaryRead:
    medication = MedicationRepository(db).get(medication_id)
    if medication is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Medicamento não encontrado."
        )
    service = MedicationCounselingService(db)
    summary = service.get_best_for_medication(medication)
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resumo de orientação não encontrado.",
        )
    if payload.summary_id != summary.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Há um resumo mais novo. Atualize a página e revise o texto atual.",
        )
    updated = service.review_summary(summary, payload)
    AuditService(db).record_action(
        user=current_user,
        action="medication_counseling.review",
        resource_type="medication",
        resource_id=str(medication.id),
        status=updated.validation_status,
        details={
            "summary_id": updated.id,
            "source_id": updated.source_id,
            "validation_status": updated.validation_status,
            "justification": payload.justification,
        },
    )
    return MedicationCounselingSummaryRead.model_validate(updated)


@router.get("/{medication_id}", response_model=MedicationRead)
def get_medication(
    medication_id: int,
    db: DbSession,
    _current_user: MedicationReader,
) -> MedicationRead:
    medication = MedicationRepository(db).get(medication_id)
    if medication is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Medicamento não encontrado."
        )
    return medication


@router.put("/{medication_id}", response_model=MedicationRead)
def update_medication(
    medication_id: int,
    payload: MedicationUpdate,
    db: DbSession,
    current_user: MedicationManager,
) -> MedicationRead:
    repository = MedicationRepository(db)
    medication = repository.get(medication_id)
    if medication is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Medicamento não encontrado."
        )
    _check_owner(payload, current_user)
    updated = repository.update(medication, payload)
    AuditService(db).record_action(
        user=current_user,
        action="medication.update",
        resource_type="medication",
        resource_id=str(updated.id),
        details={"brand_name": updated.brand_name},
    )
    return updated
