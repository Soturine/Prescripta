from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database.models import IdentityModel, UserModel
from app.database.tenancy import declare


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list(self, institution_id: str) -> list[UserModel]:
        return list(
            self.db.scalars(
                select(UserModel)
                .where(UserModel.institution_id == institution_id)
                .order_by(UserModel.name)
            )
        )

    def get(self, user_id: int) -> UserModel | None:
        return self.db.get(UserModel, user_id)

    def identity(self, email: str) -> IdentityModel | None:
        address = email.casefold()
        declare(self.db, login_email=address)
        return self.db.scalar(select(IdentityModel).where(IdentityModel.email == address))

    def memberships(self, identity: IdentityModel) -> list[UserModel]:
        """Vínculos da própria pessoa, em qualquer organização. Só depois de confirmar quem é."""

        declare(self.db, identity_id=identity.id)
        try:
            return list(
                self.db.scalars(
                    select(UserModel)
                    .where(UserModel.identity_id == identity.id)
                    .options(joinedload(UserModel.institution))
                    .order_by(UserModel.id)
                )
            )
        finally:
            declare(self.db, identity_id=None)

    def create(
        self,
        *,
        name: str,
        email: str,
        hashed_password: str,
        role: str,
        profession: str,
        capabilities: list[str] | None = None,
        is_active: bool = True,
        specialty_code: str | None = None,
        specialty_codes: list[str] | None = None,
        credential_type: str | None = None,
        credential_code_demo: str | None = None,
        credential_region: str | None = None,
        credential_expires_at=None,
        institutional_policy: dict | None = None,
        sensitive_data_segments: list[str] | None = None,
        crm_demo: str | None = None,
        crm_uf: str | None = None,
        rqe_demo: str | None = None,
        credential_verification_status: str = "demo_unverified",
        institution_id: str = "demo",
        set_by_other: bool = True,
    ) -> UserModel:
        address = email.casefold()
        declare(self.db, login_email=address)
        user = UserModel(
            identity=IdentityModel(
                email=address, hashed_password=hashed_password, password_set_by_other=set_by_other
            ),
            name=name,
            email=address,
            role=role,
            profession=profession,
            capabilities=list(capabilities or []),
            capability_policy_version="explicit-v1",
            is_active=is_active,
            specialty_code=specialty_code,
            specialty_codes=list(specialty_codes or ([specialty_code] if specialty_code else [])),
            credential_type=credential_type,
            credential_code_demo=credential_code_demo,
            credential_region=credential_region,
            credential_expires_at=credential_expires_at,
            institutional_policy=dict(institutional_policy or {}),
            sensitive_data_segments=list(sensitive_data_segments or []),
            crm_demo=crm_demo,
            crm_uf=crm_uf,
            rqe_demo=rqe_demo,
            credential_verification_status=credential_verification_status,
            institution_id=institution_id,
        )
        self.db.add(user)
        self.db.flush()
        self.db.refresh(user)
        return user

    def set_status(self, user: UserModel, is_active: bool) -> UserModel:
        user.is_active = is_active
        self.db.flush()
        self.db.refresh(user)
        return user

    def set_role(self, user: UserModel, role: str) -> UserModel:
        user.role = role
        self.db.flush()
        self.db.refresh(user)
        return user
