"""Ciclo de vida, plano, limites, convites e vínculos de uma organização."""

from __future__ import annotations

import secrets
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import digest, hash_password, verify_password
from app.database.billing_models import BillingSubscriptionModel
from app.database.models import (
    IdentityModel,
    InstitutionInvitationModel,
    InstitutionModel,
    PatientDocumentFileModel,
    PatientModel,
    UserModel,
)
from app.database.tenancy import act_for_institution, acting_for, declare
from app.domain.account_mail import AccountMailKind
from app.domain.billing import LIVE
from app.domain.country import profile_of
from app.domain.instant import as_utc
from app.domain.organization import (
    PLANS,
    TRANSITIONS,
    Access,
    Limit,
    Module,
    OrganizationError,
    OrganizationStatus,
    access_for,
    effective_limits,
    effective_modules,
)
from app.domain.user import ROLE_PROFESSION, Capability, UserRole
from app.schemas.organization_schema import OrganizationRead
from app.services.account_mail import AccountMailer, confirm_identity_by_mail
from app.services.account_security import AccountSecurityService
from app.services.audit_service import AuditService
from app.services.capability_policy import (
    InvalidProfessionalProfile,
    allowed_capabilities,
    validate_professional_profile,
)

INVITATION_VALID_FOR = timedelta(days=7)
DELETION_WAIT = timedelta(days=30)


def operates_platform(institution_id: str) -> bool:
    """A organização operadora cuida do que vale para a instalação inteira (ADR 022)."""

    platform = settings.platform_institution_id.strip()
    return bool(platform) and institution_id == platform


def refuse_with_subscription(db: Session, institution_id: str, *, running: bool = False) -> None:
    if running or db.scalar(
        select(BillingSubscriptionModel.id).where(
            BillingSubscriptionModel.institution_id == institution_id,
            BillingSubscriptionModel.status.in_(LIVE),
            BillingSubscriptionModel.cancelling.is_(False),
        )
    ):
        raise OrganizationError(
            "subscription_running", "Cancele a assinatura antes de encerrar a organização."
        )


def access_to(institution: InstitutionModel) -> Access:
    return access_for(
        institution.status,
        datetime.now(UTC).date(),
        institution.trial_ends_on,
        institution.subscribed_until,
    )


def modules_of(institution: InstitutionModel) -> frozenset[Module]:
    return effective_modules(institution.plan, institution.module_overrides)


def describe(institution: InstitutionModel) -> OrganizationRead:
    return OrganizationRead(
        id=institution.id,
        name=institution.name,
        kind=institution.kind,
        status=institution.status,
        access=access_to(institution),
        country=institution.country,
        has_local_catalog=profile_of(institution.country).has_local_catalog,
        timezone=institution.timezone,
        locale=institution.locale,
        modules=sorted(modules_of(institution)),
        operates_platform=operates_platform(institution.id),
    )


def _locked(db: Session, statement: Select) -> Select:
    """Trava e relê. Sem reler, a sessão devolveria o estado de antes da espera pela trava."""

    db.flush()
    return statement.with_for_update().execution_options(populate_existing=True)


class OrganizationService:
    """Age sobre a organização já declarada na sessão."""

    def __init__(self, db: Session, institution_id: str) -> None:
        self.db = db
        self.institution_id = institution_id

    def get(self, *, lock: bool = False) -> InstitutionModel:
        statement = select(InstitutionModel).where(InstitutionModel.id == self.institution_id)
        institution = self.db.scalar(_locked(self.db, statement) if lock else statement)
        if institution is None:
            raise OrganizationError("organization_not_found", "Organização não encontrada.")
        return institution

    # Uso e limites -------------------------------------------------------------------------

    def usage(self) -> dict[str, int]:
        """Contado na hora: não há número guardado que possa ficar diferente do que existe."""

        stored = self.db.scalar(
            select(func.coalesce(func.sum(PatientDocumentFileModel.byte_size), 0))
            .where(PatientDocumentFileModel.institution_id == self.institution_id)
        )
        return {
            Limit.USERS.value: self._count(
                select(func.count(UserModel.id)).where(
                    UserModel.institution_id == self.institution_id, UserModel.is_active
                )
            ),
            Limit.PATIENTS.value: self._count(
                select(func.count(PatientModel.id)).where(
                    PatientModel.institution_id == self.institution_id
                )
            ),
            # Arredonda para cima: 1 byte já ocupa.
            Limit.DOCUMENT_STORAGE_MB.value: -(-int(stored or 0) // 1_000_000),
        }

    def _count(self, statement: Any) -> int:
        return int(self.db.scalar(statement) or 0)

    def reserve(self, limit: Limit, amount: int = 1) -> None:
        """Trava o cadastro da organização: dois pedidos simultâneos não passam juntos do limite."""

        institution = self.get(lock=True)
        maximum = effective_limits(institution.plan, institution.limit_overrides).get(limit.value)
        if maximum is None:
            return
        self.db.flush()
        if self.usage()[limit.value] + amount > maximum:
            raise OrganizationError(
                "plan_limit_reached",
                f"O plano da organização permite até {maximum} ({limit.value}).",
            )

    def keep_an_administrator(self, leaving: UserModel) -> None:
        """Chame antes de tirar a administração de alguém. A trava serializa saídas simultâneas."""

        self.get(lock=True)
        if not leaving.is_active or Capability.USER_MANAGE not in (leaving.capabilities or []):
            return
        others = self.db.scalars(
            select(UserModel.capabilities).where(
                UserModel.institution_id == self.institution_id,
                UserModel.is_active,
                UserModel.id != leaving.id,
            )
        )
        if not any(Capability.USER_MANAGE in (capabilities or []) for capabilities in others):
            raise OrganizationError(
                "last_administrator",
                "A organização precisa de outra pessoa na administração antes desta mudança.",
            )

    # Convites ------------------------------------------------------------------------------

    def invitations(self) -> list[InstitutionInvitationModel]:
        return list(
            self.db.scalars(
                select(InstitutionInvitationModel)
                .where(InstitutionInvitationModel.institution_id == self.institution_id)
                .order_by(InstitutionInvitationModel.created_at.desc())
                .limit(200)
            )
        )

    def invite(
        self,
        *,
        name: str,
        email: str,
        role: UserRole,
        capabilities: list[str] | None,
        specialty_codes: list[str],
        actor: UserModel | None,
    ) -> tuple[InstitutionInvitationModel, str]:
        """Devolve o código uma única vez. Convite anterior para o mesmo e-mail deixa de valer."""

        profession = ROLE_PROFESSION[role]
        chosen = (
            sorted(allowed_capabilities(profession, specialty_codes=specialty_codes))
            if capabilities is None
            else sorted(set(capabilities))
        )
        try:
            validate_professional_profile(
                role=role,
                profession=profession,
                capabilities=chosen,
                specialty_codes=specialty_codes,
            )
        except InvalidProfessionalProfile as exc:
            raise OrganizationError("invalid_profile", str(exc)) from exc
        address = email.strip().casefold()
        if self.db.scalar(
            select(UserModel.id).where(
                UserModel.institution_id == self.institution_id, UserModel.email == address
            )
        ):
            raise OrganizationError(
                "already_member", "Esta pessoa já tem vínculo com a organização."
            )
        now = datetime.now(UTC)
        for pending in self.db.scalars(
            select(InstitutionInvitationModel).where(
                InstitutionInvitationModel.institution_id == self.institution_id,
                InstitutionInvitationModel.email == address,
                InstitutionInvitationModel.accepted_at.is_(None),
                InstitutionInvitationModel.revoked_at.is_(None),
            )
        ):
            pending.revoked_at = now
            self._withdraw_mail(pending)
        token = secrets.token_urlsafe(32)
        invitation = InstitutionInvitationModel(
            id=str(uuid4()),
            institution_id=self.institution_id,
            token_sha256=digest(token),
            name=name.strip(),
            email=address,
            role=role.value,
            capabilities=chosen,
            specialty_codes=specialty_codes,
            created_by_user_id=actor.id if actor else None,
            expires_at=now + INVITATION_VALID_FOR,
        )
        self.db.add(invitation)
        self.db.flush()
        AccountMailer(self.db, self.institution_id).invite(
            AccountMailKind.TEAM_INVITATION,
            address,
            "/invite",
            token,
            reference=invitation.id,
            expires_at=invitation.expires_at,
        )
        self._audit(actor, "organization.invitation.created", invitation.id, {"role": role.value})
        return invitation, token

    def invite_first_administrator(
        self, *, name: str, email: str, actor: UserModel | None = None
    ) -> tuple[InstitutionInvitationModel, str]:
        """Quem opera só convida enquanto ninguém entrou: depois disso já pode haver prontuário."""

        self.get(lock=True)
        if self._count(
            select(func.count(UserModel.id)).where(UserModel.institution_id == self.institution_id)
        ):
            raise OrganizationError(
                "organization_in_use",
                "Já há pessoas nesta organização. A administração dela envia os convites.",
            )
        return self.invite_administrator(name=name, email=email, actor=actor)

    def invite_administrator(
        self, *, name: str, email: str, actor: UserModel | None = None
    ) -> tuple[InstitutionInvitationModel, str]:
        return self.invite(
            name=name,
            email=email,
            role=UserRole.ADMIN,
            capabilities=None,
            specialty_codes=[],
            actor=actor,
        )

    def revoke_invitation(self, invitation_id: str, actor: UserModel) -> None:
        invitation = self.db.scalar(
            select(InstitutionInvitationModel)
            .where(
                InstitutionInvitationModel.id == invitation_id,
                InstitutionInvitationModel.institution_id == self.institution_id,
            )
            .with_for_update()
        )
        if invitation is None or invitation.accepted_at is not None:
            raise OrganizationError("invitation_not_found", "Convite não encontrado ou já aceito.")
        invitation.revoked_at = invitation.revoked_at or datetime.now(UTC)
        self._withdraw_mail(invitation)
        self._audit(actor, "organization.invitation.revoked", invitation.id)

    def _withdraw_mail(self, invitation: InstitutionInvitationModel) -> None:
        AccountMailer(self.db, self.institution_id).withdraw(
            AccountMailKind.TEAM_INVITATION, invitation.id
        )

    def invitation_mail(self, invitations: list[InstitutionInvitationModel]) -> dict[str, str]:
        """Em que pé está o e-mail de cada convite. Sem entrada: não foi por e-mail."""

        return AccountMailer(self.db, self.institution_id).last_states(
            AccountMailKind.TEAM_INVITATION, [item.id for item in invitations]
        )

    # Estado --------------------------------------------------------------------------------

    def change_status(
        self, target: OrganizationStatus, *, reason: str, actor: UserModel | None
    ) -> InstitutionModel:
        institution = self.get(lock=True)
        if operates_platform(institution.id):
            raise OrganizationError(
                "operator_organization", "A organização que opera a plataforma não muda de estado."
            )
        current = OrganizationStatus(institution.status)
        if target not in TRANSITIONS[current]:
            raise OrganizationError(
                "invalid_transition", "Mudança de estado não permitida a partir do estado atual."
            )
        self._leave_billing(institution.id, target)
        now = datetime.now(UTC)
        institution.status_before_deletion = (
            current.value if target is OrganizationStatus.DELETION_REQUESTED else None
        )
        institution.status = target.value
        institution.status_reason = reason.strip()
        institution.status_changed_at = now
        institution.purge_after = (
            now + DELETION_WAIT if target is OrganizationStatus.DELETION_REQUESTED else None
        )
        self._audit(
            actor,
            "organization.status_changed",
            institution.id,
            {"from": current.value, "to": target.value},
        )
        self.db.flush()
        return institution

    def _leave_billing(self, institution_id: str, target: OrganizationStatus) -> None:
        """Fora do estado ativo ninguém contrata, e sair não deixa cobrança correndo."""

        # A assinatura usa este serviço; importar no topo fecharia um círculo.
        from app.services.subscription_service import close_pages

        if target is OrganizationStatus.ACTIVE:
            return
        paid = close_pages(self.db, institution_id)
        if target in {OrganizationStatus.DELETION_REQUESTED, OrganizationStatus.ARCHIVED}:
            refuse_with_subscription(self.db, institution_id, running=paid)

    def cancel_deletion(self, actor: UserModel) -> InstitutionModel:
        institution = self.get(lock=True)
        if institution.status != OrganizationStatus.DELETION_REQUESTED:
            raise OrganizationError("deletion_not_requested", "Não há exclusão pedida.")
        before = institution.status_before_deletion or OrganizationStatus.ACTIVE
        return self.change_status(
            OrganizationStatus(before), reason="Pedido de exclusão desfeito.", actor=actor
        )

    def _audit(
        self, actor: UserModel | None, action: str, resource_id: str, details: dict | None = None
    ) -> None:
        AuditService(self.db).record_action(
            user=actor,
            action=action,
            resource_type="organization",
            resource_id=resource_id,
            details={"organization": self.institution_id, **(details or {})},
        )


class InvitationAcceptance:
    """Quem aceita prova que recebeu o código e, se já houver conta, que é dono dela."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def open(self, token: str, *, lock: bool = False) -> InstitutionInvitationModel:
        hashed = digest(token)
        declare(self.db, token_sha256=hashed)
        statement = select(InstitutionInvitationModel).where(
            InstitutionInvitationModel.token_sha256 == hashed
        )
        invitation = self.db.scalar(_locked(self.db, statement) if lock else statement)
        if (
            invitation is None
            or invitation.accepted_at is not None
            or invitation.revoked_at is not None
            or as_utc(invitation.expires_at) <= datetime.now(UTC)
        ):
            raise OrganizationError("invitation_invalid", "Convite inválido, usado ou expirado.")
        act_for_institution(self.db, invitation.institution_id)
        institution = OrganizationService(self.db, invitation.institution_id).get()
        if access_to(institution) is not Access.FULL:
            raise OrganizationError(
                "organization_unavailable", "A organização não aceita novas pessoas agora."
            )
        return invitation

    def accept(
        self,
        token: str,
        password: str,
        code: str | None,
        new_password: str | None = None,
        mail_proof: str | None = None,
    ) -> UserModel:
        invitation = self.open(token, lock=True)
        declare(self.db, login_email=invitation.email)
        identity = self.db.scalar(
            select(IdentityModel).where(IdentityModel.email == invitation.email)
        )
        if identity is None:
            identity = IdentityModel(
                email=invitation.email, hashed_password=hash_password(password)
            )
            try:
                with self.db.begin_nested():
                    self.db.add(identity)
            except IntegrityError as exc:
                # A mesma pessoa aceitou outro convite neste instante. A senha de lá é a que vale.
                raise OrganizationError(
                    "account_just_created",
                    "Este e-mail acabou de ganhar uma conta. Tente de novo com a senha dela.",
                ) from exc
        elif not verify_password(password, identity.hashed_password):
            raise OrganizationError(
                "wrong_password", "Este e-mail já tem conta. Use a senha dela para aceitar."
            )
        elif identity.password_set_by_other and not new_password:
            # Quem escolheu a senha entraria também aqui. Ela precisa ser trocada pela pessoa.
            raise OrganizationError(
                "new_password_required",
                "Sua senha foi criada por outra pessoa. Escolha uma nova para continuar.",
            )
        elif identity.mfa_enabled:
            # Os códigos ficam atrás da política da identidade, então ela é declarada antes.
            declare(self.db, identity_id=identity.id)
            if not AccountSecurityService(self.db).accept_code(identity, code):
                raise OrganizationError(
                    "mfa_invalid" if code else "mfa_required",
                    "Informe o código do aplicativo autenticador.",
                )
        confirm_identity_by_mail(identity, token, mail_proof)
        organization = OrganizationService(self.db, invitation.institution_id)
        organization.reserve(Limit.USERS)
        role = UserRole(invitation.role)
        member = UserModel(
            identity=identity,
            name=invitation.name,
            email=invitation.email,
            role=role.value,
            profession=ROLE_PROFESSION[role].value,
            capabilities=list(invitation.capabilities),
            capability_policy_version="explicit-v1",
            specialty_code=next(iter(invitation.specialty_codes), None),
            specialty_codes=list(invitation.specialty_codes),
            institution_id=invitation.institution_id,
            credential_verification_status="demo_unverified",
        )
        self.db.add(member)
        self.db.flush()
        invitation.accepted_at = datetime.now(UTC)
        invitation.accepted_by_user_id = member.id
        if identity.password_set_by_other:
            declare(self.db, identity_id=identity.id)
            AccountSecurityService(self.db).change_password(member, new_password or "")
        AuditService(self.db).record_action(
            user=member,
            action="organization.invitation.accepted",
            resource_type="organization",
            resource_id=invitation.id,
            details={"role": member.role},
        )
        self.db.flush()
        return member


def create_organization(
    db: Session,
    *,
    id: str,
    name: str,
    kind: str,
    plan: str,
    admin_name: str,
    admin_email: str,
    actor: UserModel | None,
    modules: dict[str, bool] | None = None,
    limits: dict[str, int | None] | None = None,
    country: str = "BR",
    timezone: str | None = None,
    locale: str | None = None,
    trial_ends_on: date | None = None,
) -> tuple[InstitutionModel, InstitutionInvitationModel, str]:
    """Cadastro e convite da administração nascem juntos ou não nascem."""

    validate_plan(plan, modules or {}, limits or {})
    profile = profile_of(country)
    try:
        with db.begin_nested():
            institution = InstitutionModel(
                id=id,
                name=name.strip(),
                kind=str(kind),
                plan=plan,
                module_overrides=modules or {},
                limit_overrides=limits or {},
                country=profile.country,
                timezone=timezone or profile.timezone,
                locale=locale or profile.locale,
                trial_ends_on=trial_ends_on,
            )
            db.add(institution)
            db.flush()
    except IntegrityError as exc:
        raise OrganizationError(
            "organization_exists", "Já existe uma organização com este identificador."
        ) from exc
    with acting_for(db, id):
        invitation, token = OrganizationService(db, id).invite_first_administrator(
            name=admin_name,
            email=admin_email,
            actor=actor if actor and actor.institution_id == id else None,
        )
    return institution, invitation, token


def validate_plan(plan: str, modules: dict[str, bool], limits: dict[str, int | None]) -> None:
    if plan not in PLANS:
        raise OrganizationError("unknown_plan", "Plano desconhecido.")
    if unknown := set(modules) - set(Module):
        raise OrganizationError("unknown_module", f"Módulo desconhecido: {sorted(unknown)[0]}.")
    if unknown := set(limits) - set(Limit):
        raise OrganizationError("unknown_limit", f"Limite desconhecido: {sorted(unknown)[0]}.")
    if any(value is not None and value < 0 for value in limits.values()):
        raise OrganizationError("invalid_limit", "Limite não pode ser negativo.")
    asked = {name for name, enabled in modules.items() if enabled}
    if missing := asked - effective_modules(plan, modules):
        raise OrganizationError(
            "module_dependency", f"O módulo {sorted(missing)[0]} exige outro que está desligado."
        )
