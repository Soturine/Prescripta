from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import require_capabilities
from app.core.security import hash_password
from app.database.models import UserModel
from app.database.session import get_db
from app.domain.organization import Limit
from app.domain.user import ROLE_PROFESSION, Capability
from app.repositories.user_repository import UserRepository
from app.schemas.user_schema import (
    UserClinicalProfileUpdate,
    UserCreate,
    UserRead,
    UserRoleUpdate,
    UserStatusUpdate,
)
from app.services.account_security import AccountSecurityService
from app.services.audit_service import AuditService
from app.services.capability_policy import (
    InvalidProfessionalProfile,
    validate_professional_profile,
)
from app.services.organization_service import OrganizationService

router = APIRouter(prefix="/users", tags=["users"])
DbSession = Annotated[Session, Depends(get_db)]
AdminUser = Annotated[
    UserModel, Depends(require_capabilities(Capability.USER_MANAGE))
]


def _managed_user(db: Session, user_id: int, admin: UserModel) -> UserModel:
    """Conta de outra instituição responde como inexistente."""

    user = UserRepository(db).get(user_id)
    if user is None or user.institution_id != admin.institution_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado.")
    return user


@router.get("", response_model=list[UserRead])
def list_users(db: DbSession, current_user: AdminUser) -> list[UserRead]:
    return UserRepository(db).list(current_user.institution_id)


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, db: DbSession, current_user: AdminUser) -> UserRead:
    repository = UserRepository(db)
    if payload.institution_id not in {None, current_user.institution_id}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Contas só podem ser criadas na própria instituição.",
        )
    if repository.identity(payload.email) is not None:
        # A senha é da pessoa: quem administra uma organização não a define por cima da existente.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="E-mail já cadastrado. Envie um convite para vincular esta pessoa.",
        )
    OrganizationService(db, current_user.institution_id).reserve(Limit.USERS)
    profession = payload.profession or ROLE_PROFESSION[payload.role]
    try:
        validate_professional_profile(
            role=payload.role,
            profession=profession,
            capabilities=payload.capabilities,
            specialty_codes=payload.specialty_codes,
        )
    except InvalidProfessionalProfile as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    user = repository.create(
        name=payload.name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role=payload.role.value,
        profession=profession.value,
        capabilities=payload.capabilities,
        is_active=payload.is_active,
        specialty_code=payload.specialty_code,
        specialty_codes=payload.specialty_codes,
        credential_type=payload.credential_type,
        credential_code_demo=payload.credential_code_demo,
        credential_region=payload.credential_region,
        credential_expires_at=payload.credential_expires_at,
        institutional_policy=payload.institutional_policy,
        sensitive_data_segments=payload.sensitive_data_segments,
        crm_demo=payload.crm_demo,
        crm_uf=payload.crm_uf.upper() if payload.crm_uf else None,
        rqe_demo=payload.rqe_demo,
        credential_verification_status="demo_unverified",
        institution_id=current_user.institution_id,
    )
    AuditService(db).record_action(
        user=current_user,
        action="user.create",
        resource_type="user",
        resource_id=str(user.id),
        details={"email": user.email, "role": user.role, "is_active": user.is_active},
    )
    return user


@router.patch("/{user_id}/status", response_model=UserRead)
def update_user_status(
    user_id: int,
    payload: UserStatusUpdate,
    db: DbSession,
    current_user: AdminUser,
) -> UserRead:
    repository = UserRepository(db)
    user = _managed_user(db, user_id, current_user)
    organization = OrganizationService(db, current_user.institution_id)
    if payload.is_active and not user.is_active:
        organization.reserve(Limit.USERS)
    elif not payload.is_active:
        organization.keep_an_administrator(user)
    updated = repository.set_status(user, payload.is_active)
    if not updated.is_active:
        AccountSecurityService(db).end_membership_sessions(updated)
    AuditService(db).record_action(
        user=current_user,
        action="user.status_update",
        resource_type="user",
        resource_id=str(updated.id),
        details={"email": updated.email, "is_active": updated.is_active},
    )
    return updated


@router.patch("/{user_id}/clinical-profile", response_model=UserRead)
def update_user_clinical_profile(
    user_id: int,
    payload: UserClinicalProfileUpdate,
    db: DbSession,
    current_user: AdminUser,
) -> UserRead:
    user = _managed_user(db, user_id, current_user)
    values = payload.model_dump(exclude_unset=True)
    profession = values.get("profession", user.profession)
    capabilities = values.get("capabilities", list(user.capabilities or []))
    specialty_codes = values.get("specialty_codes", list(user.specialty_codes or []))
    try:
        validate_professional_profile(
            role=user.role,
            profession=profession,
            capabilities=capabilities,
            specialty_codes=specialty_codes,
        )
    except InvalidProfessionalProfile as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    if Capability.USER_MANAGE not in capabilities:
        OrganizationService(db, current_user.institution_id).keep_an_administrator(user)
    for field, value in values.items():
        setattr(user, field, value.value if hasattr(value, "value") else value)
    user.credential_verification_status = "demo_unverified"
    db.flush()
    db.refresh(user)
    AuditService(db).record_action(
        user=current_user,
        action="user.clinical_profile_update",
        resource_type="user",
        resource_id=str(user.id),
        details={
            "specialty": user.specialty_code,
            "credential_verification_status": "demo_unverified",
        },
    )
    return user


@router.patch("/{user_id}/role", response_model=UserRead)
def update_user_role(
    user_id: int,
    payload: UserRoleUpdate,
    db: DbSession,
    current_user: AdminUser,
) -> UserRead:
    user = _managed_user(db, user_id, current_user)
    # Trocar o papel zera as permissões, mesmo quando o novo papel também é de administração.
    OrganizationService(db, current_user.institution_id).keep_an_administrator(user)
    user.role = payload.role.value
    user.profession = ROLE_PROFESSION[payload.role].value
    user.capabilities = []
    user.capability_policy_version = "explicit-v1"
    AccountSecurityService(db).end_membership_sessions(user)
    db.refresh(user)
    updated = user
    AuditService(db).record_action(
        user=current_user,
        action="user.role_update",
        resource_type="user",
        resource_id=str(updated.id),
        details={"email": updated.email, "role": updated.role},
    )
    return updated


@router.post("/{user_id}/mfa/reset", status_code=status.HTTP_204_NO_CONTENT)
def reset_user_mfa(user_id: int, db: DbSession, current_user: AdminUser) -> None:
    """Para quem perdeu o aparelho e os códigos. A própria conta usa o fluxo com senha e código."""

    user = _managed_user(db, user_id, current_user)
    if user.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Outra pessoa da administração precisa redefinir o seu segundo fator.",
        )
    if len(UserRepository(db).memberships(user.identity)) > 1:
        # Retirar aqui também desprotegeria a conta nas outras organizações.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta pessoa entra em outras organizações. Peça a quem mantém o servidor.",
        )
    AccountSecurityService(db).disable(user, actor=current_user)
