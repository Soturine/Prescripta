from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.auth import require_capabilities
from app.database.models import UserModel
from app.database.session import DbSession
from app.domain.user import Capability
from app.reports.audit import decision_timeline, evidence_view
from app.reports.service import ReportNotFoundError, ReportService
from app.repositories.audit_repository import AuditRepository
from app.schemas.audit_schema import AuditFilters, AuditPage, AuditRead

router = APIRouter(prefix="/audit", tags=["audit"])
AuditReader = Annotated[
    UserModel, Depends(require_capabilities(Capability.AUDIT_READ))
]


@router.get("", response_model=AuditPage)
def list_audit(
    db: DbSession,
    _current_user: AuditReader,
    filters: Annotated[AuditFilters, Depends()],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
) -> AuditPage:
    items, total = AuditRepository(db).list_filtered(
        **filters.used(),
        page=page,
        page_size=page_size,
        include_total=True,
    )
    total_pages = (total + page_size - 1) // page_size
    return AuditPage(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
        has_next=page < total_pages,
        has_previous=page > 1,
    )


@router.get("/{event_id}", response_model=AuditRead)
def get_audit_event(event_id: int, db: DbSession, _current_user: AuditReader) -> AuditRead:
    event = AuditRepository(db).get_event(event_id)
    if event is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evento não encontrado.")
    return event


@router.get("/{event_id}/timeline")
def get_audit_timeline(event_id: int, db: DbSession, _current_user: AuditReader) -> list[dict]:
    event = AuditRepository(db).get_event(event_id)
    if event is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evento não encontrado.")
    if event.resource_type == "prescription" and event.resource_id:
        try:
            bundle = ReportService(db).prescription_bundle(int(event.resource_id))
            return decision_timeline(bundle)
        except (ValueError, ReportNotFoundError):
            pass
    if event.resource_type == "protocol_run" and event.resource_id:
        try:
            preview = ReportService(db).protocol_run_preview(int(event.resource_id))
            return preview.timeline
        except (ValueError, ReportNotFoundError):
            pass
    return [
        {
            "order": 1,
            "title": "Evento registrado",
            "status": event.action,
            "at": event.created_at.isoformat(),
            "details": event.details,
        }
    ]


@router.get("/{event_id}/evidence")
def get_audit_evidence(event_id: int, db: DbSession, _current_user: AuditReader) -> list[dict]:
    event = AuditRepository(db).get_event(event_id)
    if event is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evento não encontrado.")
    if event.resource_type == "prescription" and event.resource_id:
        try:
            bundle = ReportService(db).prescription_bundle(int(event.resource_id))
            return evidence_view(bundle)
        except (ValueError, ReportNotFoundError):
            pass
    if event.resource_type == "protocol_run" and event.resource_id:
        try:
            preview = ReportService(db).protocol_run_preview(int(event.resource_id))
            return preview.evidence
        except (ValueError, ReportNotFoundError):
            pass
    return []
