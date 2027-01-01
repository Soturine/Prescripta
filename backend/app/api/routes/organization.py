from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.routes.auth import confirm_identity
from app.core.auth import CurrentUser, require_capabilities
from app.database.models import UserModel
from app.database.session import DbSession
from app.domain.country import PROFILES, PROFILES_VERSION
from app.domain.organization import OrganizationStatus, effective_limits
from app.domain.user import Capability
from app.schemas.organization_schema import (
    ConfirmedRequest,
    CountryProfilesRead,
    CountryRead,
    DeletionRequest,
    FirstStepRead,
    InvitationCreate,
    InvitationIssued,
    InvitationRead,
    OrganizationRead,
    OrganizationUpdate,
    PlanUsageRead,
)
from app.services.audit_service import AuditService
from app.services.first_steps import first_steps
from app.services.message_channels import mail_is_on
from app.services.organization_archive import export_bytes
from app.services.organization_service import (
    OrganizationService,
    describe,
    modules_of,
)

router = APIRouter(prefix="/organization", tags=["organization"])
Manager = Annotated[UserModel, Depends(require_capabilities(Capability.ORGANIZATION_MANAGE))]
Inviter = Annotated[UserModel, Depends(require_capabilities(Capability.USER_MANAGE))]
DataOwner = Annotated[UserModel, Depends(require_capabilities(Capability.ORGANIZATION_EXPORT))]


@router.get("", response_model=OrganizationRead)
def read_organization(current_user: CurrentUser) -> OrganizationRead:
    return describe(current_user.institution)


@router.patch("", response_model=OrganizationRead)
def update_organization(
    payload: OrganizationUpdate, db: DbSession, current_user: Manager
) -> OrganizationRead:
    institution = OrganizationService(db, current_user.institution_id).get(lock=True)
    changed = payload.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changed.items():
        setattr(institution, field, getattr(value, "value", value))
    AuditService(db).record_action(
        user=current_user,
        action="organization.updated",
        resource_type="organization",
        resource_id=institution.id,
        details={"fields": sorted(changed)},
    )
    db.flush()
    return describe(institution)


@router.get("/first-steps", response_model=list[FirstStepRead])
def read_first_steps(db: DbSession, current_user: Manager) -> list[dict]:
    return first_steps(db, current_user)


@router.get("/countries", response_model=CountryProfilesRead)
def read_countries(_current_user: CurrentUser) -> CountryProfilesRead:
    return CountryProfilesRead(
        version=PROFILES_VERSION,
        items=[
            CountryRead(
                **{**vars(profile), "identifiers": list(profile.identifiers)},
                has_local_catalog=profile.has_local_catalog,
            )
            for profile in PROFILES.values()
        ],
    )


@router.get("/plan", response_model=PlanUsageRead)
def read_plan(db: DbSession, current_user: Manager) -> PlanUsageRead:
    service = OrganizationService(db, current_user.institution_id)
    institution = service.get()
    return PlanUsageRead(
        plan=institution.plan,
        modules=sorted(modules_of(institution)),
        limits=effective_limits(institution.plan, institution.limit_overrides),
        usage=service.usage(),
        trial_ends_on=institution.trial_ends_on,
        status=institution.status,
        status_reason=institution.status_reason,
        purge_after=institution.purge_after,
    )


@router.get("/invitations", response_model=list[InvitationRead])
def list_invitations(db: DbSession, current_user: Inviter) -> list[InvitationRead]:
    service = OrganizationService(db, current_user.institution_id)
    found = service.invitations()
    mail = service.invitation_mail(found)
    return [
        InvitationRead.model_validate(item).model_copy(update={"mail": mail.get(item.id)})
        for item in found
    ]


@router.post("/invitations", response_model=InvitationIssued, status_code=status.HTTP_201_CREATED)
def create_invitation(
    payload: InvitationCreate, db: DbSession, current_user: Inviter, response: Response
) -> InvitationIssued:
    invitation, token = OrganizationService(db, current_user.institution_id).invite(
        **payload.model_dump(), actor=current_user
    )
    response.headers["Cache-Control"] = "no-store"
    return InvitationIssued(
        invitation=InvitationRead.model_validate(invitation), token=token, emailed=mail_is_on()
    )


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invitation(invitation_id: str, db: DbSession, current_user: Inviter) -> None:
    OrganizationService(db, current_user.institution_id).revoke_invitation(
        invitation_id, current_user
    )


@router.post(
    "/export",
    response_class=Response,
    responses={200: {"content": {"application/zip": {}}, "description": "Todos os dados"}},
)
def export_organization(
    payload: ConfirmedRequest, db: DbSession, current_user: DataOwner
) -> Response:
    confirm_identity(
        db, current_user, payload.password, payload.mfa_code, need_code=current_user.mfa_enabled
    )
    AuditService(db).record_action(
        user=current_user,
        action="organization.exported",
        resource_type="organization",
        resource_id=current_user.institution_id,
        details={},
    )
    db.flush()
    content, _manifest = export_bytes(db, current_user.institution_id)
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    return Response(
        content,
        media_type="application/zip",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{current_user.institution_id}-{stamp}.zip"'
            ),
            "Cache-Control": "no-store",
        },
    )


@router.post("/deletion", response_model=OrganizationRead)
def request_deletion(
    payload: DeletionRequest, db: DbSession, current_user: DataOwner
) -> OrganizationRead:
    """Coloca em modo de leitura e marca o prazo. Ninguém apaga nada por aqui."""

    confirm_identity(
        db, current_user, payload.password, payload.mfa_code, need_code=current_user.mfa_enabled
    )
    return describe(
        OrganizationService(db, current_user.institution_id).change_status(
            OrganizationStatus.DELETION_REQUESTED, reason=payload.reason, actor=current_user
        )
    )


@router.post("/deletion/cancel", response_model=OrganizationRead)
def cancel_deletion(db: DbSession, current_user: DataOwner) -> OrganizationRead:
    return describe(
        OrganizationService(db, current_user.institution_id).cancel_deletion(current_user)
    )
