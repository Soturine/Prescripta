"""Console de quem opera a instalação: cadastro, plano e estado das organizações, sem prontuário."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.auth import require_operator
from app.database.models import InstitutionModel, UserModel
from app.database.session import DbSession
from app.database.tenancy import acting_for
from app.domain.billing import BillingError
from app.domain.organization import PLANS, effective_limits
from app.domain.user import Capability
from app.schemas.organization_schema import (
    AdminInvitationCreate,
    InvitationIssued,
    InvitationRead,
    PlanRead,
    PlatformOrganizationCreate,
    PlatformOrganizationCreated,
    PlatformOrganizationRead,
    PlatformOrganizationUpdate,
    PlatformPage,
    PlatformStatusChange,
)
from app.services.audit_service import AuditService
from app.services.billing_providers import provider_name
from app.services.message_channels import mail_is_on
from app.services.organization_service import (
    OrganizationService,
    access_to,
    create_organization,
    modules_of,
    validate_plan,
)
from app.services.subscription_service import current, is_live

router = APIRouter(prefix="/platform", tags=["platform"])
Operator = Annotated[UserModel, Depends(require_operator(Capability.PLATFORM_MANAGE))]


def _read(db: Session, institution: InstitutionModel) -> PlatformOrganizationRead:
    with acting_for(db, institution.id):
        usage = OrganizationService(db, institution.id).usage()
    return PlatformOrganizationRead(
        id=institution.id,
        name=institution.name,
        kind=institution.kind,
        country=institution.country,
        locale=institution.locale,
        timezone=institution.timezone,
        access=access_to(institution),
        created_at=institution.created_at,
        plan=institution.plan,
        modules=sorted(modules_of(institution)),
        limits=effective_limits(institution.plan, institution.limit_overrides),
        module_overrides=institution.module_overrides,
        limit_overrides=institution.limit_overrides,
        usage=usage,
        trial_ends_on=institution.trial_ends_on,
        status=institution.status,
        status_reason=institution.status_reason,
        purge_after=institution.purge_after,
    )


@router.get("/plans", response_model=list[PlanRead])
def list_plans(_operator: Operator) -> list[PlanRead]:
    return [
        PlanRead(code=code, modules=sorted(plan.modules), limits=effective_limits(code, None))
        for code, plan in PLANS.items()
    ]


@router.get("/organizations", response_model=PlatformPage)
def list_organizations(
    db: DbSession,
    _operator: Operator,
    search: Annotated[str, Query(max_length=100)] = "",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PlatformPage:
    statement = select(InstitutionModel)
    if term := search.strip():
        statement = statement.where(
            or_(
                InstitutionModel.id.icontains(term, autoescape=True),
                InstitutionModel.name.icontains(term, autoescape=True),
            )
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    found = db.scalars(
        statement.order_by(InstitutionModel.name, InstitutionModel.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PlatformPage(items=[_read(db, item) for item in found], total=total)


@router.post(
    "/organizations",
    response_model=PlatformOrganizationCreated,
    status_code=status.HTTP_201_CREATED,
)
def create(
    payload: PlatformOrganizationCreate, db: DbSession, operator: Operator, response: Response
) -> PlatformOrganizationCreated:
    values = payload.model_dump(exclude={"admin_name", "admin_email"})
    institution, invitation, token = create_organization(
        db,
        **values,
        admin_name=payload.admin_name,
        admin_email=payload.admin_email,
        actor=operator,
    )
    _audit(db, operator, "platform.organization.created", institution.id)
    response.headers["Cache-Control"] = "no-store"
    return PlatformOrganizationCreated(
        organization=_read(db, institution),
        admin_invitation=InvitationIssued(
            invitation=InvitationRead.model_validate(invitation), token=token, emailed=mail_is_on()
        ),
    )


@router.put("/organizations/{institution_id}/plan", response_model=PlatformOrganizationRead)
def update_plan(
    institution_id: str,
    payload: PlatformOrganizationUpdate,
    db: DbSession,
    operator: Operator,
) -> PlatformOrganizationRead:
    """Reduzir o plano não apaga nada: só impede novas inclusões acima do limite."""

    validate_plan(payload.plan, payload.modules, payload.limits)
    institution = OrganizationService(db, institution_id).get(lock=True)
    with acting_for(db, institution_id):
        # Com a cobrança desligada, vale de novo o que for combinado à mão.
        subscribed = provider_name() != "off" and is_live(current(db, institution_id))
    if subscribed and payload.plan != institution.plan:
        raise BillingError(
            "plan_from_subscription", "O plano vem da assinatura. Troque-o pela assinatura."
        )
    institution.plan = payload.plan
    institution.module_overrides = payload.modules
    institution.limit_overrides = payload.limits
    institution.trial_ends_on = payload.trial_ends_on
    if not subscribed:
        institution.subscribed_until = None
    with acting_for(db, institution_id):
        AuditService(db).record_action(
            user=None,
            action="organization.plan_changed",
            resource_type="organization",
            resource_id=institution_id,
            details={"plan": payload.plan},
        )
    _audit(db, operator, "platform.organization.plan_changed", institution_id)
    return _read(db, institution)


@router.put("/organizations/{institution_id}/status", response_model=PlatformOrganizationRead)
def update_status(
    institution_id: str, payload: PlatformStatusChange, db: DbSession, operator: Operator
) -> PlatformOrganizationRead:
    with acting_for(db, institution_id):
        institution = OrganizationService(db, institution_id).change_status(
            payload.status, reason=payload.reason, actor=None
        )
    _audit(db, operator, "platform.organization.status_changed", institution_id)
    return _read(db, institution)


@router.post(
    "/organizations/{institution_id}/admin-invitation",
    response_model=InvitationIssued,
    status_code=status.HTTP_201_CREATED,
)
def invite_admin(
    institution_id: str,
    payload: AdminInvitationCreate,
    db: DbSession,
    operator: Operator,
    response: Response,
) -> InvitationIssued:
    """Para quando o primeiro convite expira. Com gente na organização, só pela linha de comando."""

    OrganizationService(db, institution_id).get()
    with acting_for(db, institution_id):
        invitation, token = OrganizationService(db, institution_id).invite_first_administrator(
            name=payload.name, email=payload.email
        )
    _audit(db, operator, "platform.organization.admin_invited", institution_id)
    response.headers["Cache-Control"] = "no-store"
    return InvitationIssued(
        invitation=InvitationRead.model_validate(invitation), token=token, emailed=mail_is_on()
    )


def _audit(db: Session, operator: UserModel, action: str, institution_id: str) -> None:
    """Trilha de quem opera, com autoria. A organização afetada recebe o próprio registro à parte,
    sem o nome da pessoa."""

    AuditService(db).record_action(
        user=operator,
        action=action,
        resource_type="organization",
        resource_id=institution_id,
        details={"organization": institution_id},
    )
