"""Quem entra no portal: convite, conta, vínculo com o paciente e sessão."""

from __future__ import annotations

import secrets
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import burn_password_check, hash_password, verify_password
from app.database.models import InstitutionModel, PatientModel, UserModel
from app.database.portal_models import (
    PortalAccountModel,
    PortalInvitationModel,
    PortalLinkModel,
    PortalSessionModel,
    PortalSettingsModel,
)
from app.database.tenancy import act_for_institution, declare
from app.domain.account_mail import AccountMailKind
from app.domain.instant import as_utc
from app.domain.organization import Access, Module
from app.domain.portal import (
    ALL_SCOPES,
    INVITATION_VALID_FOR,
    SESSION_VALID_FOR,
    PortalError,
    Relation,
    Scope,
    check_link,
    link_is_active,
)
from app.schemas.portal_schema import PortalAccept, PortalInvite, PortalSettingsWrite
from app.services.account_mail import AccountMailer, came_by_mail
from app.services.audit_service import AuditService
from app.services.organization_service import OrganizationService, access_to, digest, modules_of

BIRTH_DATE_TRIES = 5


def login_digest(institution_id: str, email: str) -> str:
    return digest(f"{institution_id}\n{email.strip().casefold()}")


def device_name(user_agent: str) -> str:
    """Só navegador e sistema: o suficiente para a pessoa reconhecer o próprio aparelho."""

    browsers = (("Edg", "Edge"), ("OPR", "Opera"), ("SamsungBrowser", "Samsung Internet"),
                ("Firefox", "Firefox"), ("FxiOS", "Firefox"), ("CriOS", "Chrome"),
                ("Chrome", "Chrome"), ("Safari", "Safari"))  # fmt: skip
    systems = (("Android", "Android"), ("iPhone", "iPhone"), ("iPad", "iPad"),
               ("Windows", "Windows"), ("Mac OS", "macOS"), ("Linux", "Linux"))  # fmt: skip
    found = [
        next((name for mark, name in options if mark in user_agent), None)
        for options in (browsers, systems)
    ]
    return ", ".join(filter(None, found))


def portal_settings(db: Session, institution_id: str) -> PortalSettingsModel:
    return db.get(PortalSettingsModel, institution_id) or PortalSettingsModel(
        institution_id=institution_id, cancel_notice_hours=24, contact=None, sender_name=None
    )


def audit_portal(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: object,
    *,
    user: UserModel | None = None,
    account: PortalAccountModel | None = None,
    **details: object,
) -> None:
    if account is not None:
        details["portal_account_id"] = account.id
    AuditService(db).record_action(
        user=user,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        status="success",
        details=details,
    )


def end_of(day: date | None, institution: InstitutionModel) -> datetime | None:
    """Vale até o fim do dia escolhido, no fuso da clínica."""

    if day is None:
        return None
    zone = ZoneInfo(institution.timezone)
    return datetime.combine(day + timedelta(days=1), time(), tzinfo=zone).astimezone(UTC)


def current_links(db: Session, institution_id: str, patient_id: int) -> list[PortalLinkModel]:
    """Quem alcança este paciente agora: nem encerrado, nem vencido."""

    now = datetime.now(UTC)
    return list(
        db.scalars(
            select(PortalLinkModel)
            .where(
                PortalLinkModel.patient_id == patient_id,
                PortalLinkModel.institution_id == institution_id,
                PortalLinkModel.revoked_at.is_(None),
                or_(PortalLinkModel.valid_until.is_(None), PortalLinkModel.valid_until > now),
            )
            .order_by(PortalLinkModel.id)
        )
    )


class PortalAdministration:
    """Lado da clínica. A recepção convida e encerra; nada aqui mostra conteúdo clínico."""

    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user
        self.institution_id = user.institution_id

    def invite(self, payload: PortalInvite) -> tuple[str, datetime]:
        patient = self._patient(payload.patient_id)
        if patient.birth_date is None:
            raise PortalError(
                "birth_date_required",
                "Cadastre a data de nascimento: ela confirma quem recebeu o convite.",
            )
        now = datetime.now(UTC)
        valid_until = end_of(payload.valid_until, self.user.institution)
        basis = (payload.basis or "").strip() or None
        scopes = ALL_SCOPES if payload.relation is Relation.SELF else frozenset(payload.scopes)
        check_link(payload.relation, scopes, valid_until, basis, now)
        for link in current_links(self.db, self.institution_id, patient.id):
            if link.account.email == payload.email:
                raise PortalError("already_linked", "Esta pessoa já tem acesso a este paciente.")
            if link.relation == payload.relation == Relation.SELF:
                raise PortalError(
                    "self_already_linked",
                    "A própria pessoa já tem uma conta. Encerre aquele acesso antes.",
                )
        for pending in self._invitations(patient.id):
            if pending.email == payload.email:
                pending.revoked_at = now
                self._withdraw_mail(pending)
        token = secrets.token_urlsafe(32)
        invitation = PortalInvitationModel(
            institution_id=self.institution_id,
            token_sha256=digest(token),
            patient_id=patient.id,
            name=payload.name.strip(),
            email=payload.email,
            relation=payload.relation.value,
            scopes=sorted(scopes),
            basis=basis,
            valid_until=valid_until,
            created_by_user_id=self.user.id,
            expires_at=now + INVITATION_VALID_FOR,
        )
        self.db.add(invitation)
        self.db.flush()
        AccountMailer(self.db, self.institution_id).invite(
            AccountMailKind.PORTAL_INVITATION,
            payload.email,
            f"/portal/{self.institution_id}/convite",
            token,
            reference=str(invitation.id),
            expires_at=invitation.expires_at,
        )
        self._audit(
            "portal.invitation.created",
            "portal_invitation",
            invitation.id,
            patient_id=patient.id,
            relation=invitation.relation,
        )
        return token, invitation.expires_at

    def _withdraw_mail(self, invitation: PortalInvitationModel) -> None:
        AccountMailer(self.db, self.institution_id).withdraw(
            AccountMailKind.PORTAL_INVITATION, str(invitation.id)
        )

    def access(self, patient_id: int) -> list[dict[str, object]]:
        self._patient(patient_id)
        shared = ("id", "relation", "scopes", "basis", "valid_until", "created_at")
        return [
            {
                "kind": "link",
                "name": link.account.name,
                "email": link.account.email,
                "blocked": link.account.blocked_at is not None,
                **{key: getattr(link, key) for key in shared},
            }
            for link in current_links(self.db, self.institution_id, patient_id)
        ] + [
            {
                "kind": "invitation",
                "name": invitation.name,
                "email": invitation.email,
                "expires_at": invitation.expires_at,
                **{key: getattr(invitation, key) for key in shared},
            }
            for invitation in self._invitations(patient_id)
        ]

    def revoke_link(self, link_id: int) -> None:
        link = self.db.scalar(
            select(PortalLinkModel)
            .where(
                PortalLinkModel.id == link_id,
                PortalLinkModel.institution_id == self.institution_id,
                PortalLinkModel.revoked_at.is_(None),
            )
            .with_for_update(of=PortalLinkModel)
        )
        if link is None:
            raise PortalError("access_not_found", "Acesso não encontrado ou já encerrado.")
        link.revoked_at, link.revoked_by_user_id = datetime.now(UTC), self.user.id
        self._audit("portal.link.revoked", "portal_link", link.id, patient_id=link.patient_id)

    def revoke_invitation(self, invitation_id: int) -> None:
        invitation = self.db.scalar(
            select(PortalInvitationModel)
            .where(
                PortalInvitationModel.id == invitation_id,
                PortalInvitationModel.institution_id == self.institution_id,
                PortalInvitationModel.accepted_at.is_(None),
                PortalInvitationModel.revoked_at.is_(None),
            )
            .with_for_update()
        )
        if invitation is None:
            raise PortalError("access_not_found", "Convite não encontrado ou já usado.")
        invitation.revoked_at = datetime.now(UTC)
        self._withdraw_mail(invitation)
        self._audit(
            "portal.invitation.revoked",
            "portal_invitation",
            invitation.id,
            patient_id=invitation.patient_id,
        )

    def configure(self, payload: PortalSettingsWrite) -> PortalSettingsModel:
        settings = portal_settings(self.db, self.institution_id)
        settings.cancel_notice_hours = payload.cancel_notice_hours
        settings.contact = (payload.contact or "").strip() or None
        settings.sender_name = (payload.sender_name or "").strip() or None
        self.db.add(settings)
        self.db.flush()
        self._audit("portal.settings.changed", "portal_settings", self.institution_id)
        return settings

    def _patient(self, patient_id: int) -> PatientModel:
        patient = self.db.get(PatientModel, patient_id)
        if patient is None or patient.institution_id != self.institution_id:
            raise PortalError("patient_not_found", "Paciente não encontrado.")
        return patient

    def _invitations(self, patient_id: int) -> list[PortalInvitationModel]:
        return list(
            self.db.scalars(
                select(PortalInvitationModel)
                .where(
                    PortalInvitationModel.patient_id == patient_id,
                    PortalInvitationModel.institution_id == self.institution_id,
                    PortalInvitationModel.accepted_at.is_(None),
                    PortalInvitationModel.revoked_at.is_(None),
                    PortalInvitationModel.expires_at > datetime.now(UTC),
                )
                .order_by(PortalInvitationModel.id)
            )
        )

    def _audit(self, action: str, kind: str, resource_id: object, **details: object) -> None:
        audit_portal(self.db, action, kind, resource_id, user=self.user, **details)


class PortalEntry:
    """Antes de existir sessão. Toda recusa de entrada responde igual."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def invitation(self, token: str, *, lock: bool = False) -> PortalInvitationModel:
        hashed = digest(token)
        declare(self.db, token_sha256=hashed)
        statement = select(PortalInvitationModel).where(
            PortalInvitationModel.token_sha256 == hashed
        )
        if lock:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        invitation = self.db.scalar(statement)
        if (
            invitation is None
            or invitation.accepted_at is not None
            or invitation.revoked_at is not None
            or as_utc(invitation.expires_at) <= datetime.now(UTC)
        ):
            raise PortalError("invitation_invalid", "Convite inválido, usado ou expirado.")
        act_for_institution(self.db, invitation.institution_id)
        if self._institution(invitation.institution_id) is None:
            raise PortalError("invitation_invalid", "Convite inválido, usado ou expirado.")
        return invitation

    def account_for(self, invitation: PortalInvitationModel) -> PortalAccountModel | None:
        return self.db.scalar(
            select(PortalAccountModel).where(
                PortalAccountModel.institution_id == invitation.institution_id,
                PortalAccountModel.email == invitation.email,
            )
        )

    def accept(self, payload: PortalAccept) -> PortalAccountModel:
        """Quem aceita tem o código, sabe a data de nascimento e, se já houver conta, a senha."""

        invitation = self.invitation(payload.token, lock=True)
        clinic = self.db.get_one(InstitutionModel, invitation.institution_id)
        if access_to(clinic) is not Access.FULL:
            raise PortalError(
                "organization_read_only", "A clínica não está abrindo acessos novos agora."
            )
        now = datetime.now(UTC)
        patient = self.db.get_one(PatientModel, invitation.patient_id)
        if patient.birth_date != payload.birth_date:
            invitation.failures += 1
            if invitation.failures >= BIRTH_DATE_TRIES:
                invitation.revoked_at = now
            raise PortalError("birth_date_mismatch", "A data de nascimento não confere.")
        account = self.account_for(invitation)
        if account is None:
            account = PortalAccountModel(
                institution_id=invitation.institution_id,
                login_sha256=login_digest(invitation.institution_id, invitation.email),
                email=invitation.email,
                name=invitation.name,
                hashed_password=hash_password(payload.password),
                locale=payload.locale,
            )
        elif account.blocked_at is not None or not verify_password(
            payload.password, account.hashed_password
        ):
            raise PortalError(
                "wrong_password", "Este e-mail já tem conta no portal. Use a senha dela."
            )
        if came_by_mail(payload.token, payload.mail_proof):
            account.email_confirmed_at = account.email_confirmed_at or now
        link = PortalLinkModel(
            institution_id=invitation.institution_id,
            account=account,
            patient_id=invitation.patient_id,
            relation=invitation.relation,
            scopes=list(invitation.scopes),
            basis=invitation.basis,
            valid_until=invitation.valid_until,
            created_by_user_id=invitation.created_by_user_id,
        )
        try:
            with self.db.begin_nested():
                self._close_expired(invitation, now)
                self.db.add_all([account, link])
                self.db.flush()
        except IntegrityError as exc:
            raise PortalError("already_linked", "Este acesso já existe.") from exc
        invitation.accepted_at = now
        audit_portal(
            self.db,
            "portal.link.accepted",
            "portal_link",
            link.id,
            account=account,
            patient_id=link.patient_id,
            relation=link.relation,
        )
        return account

    def _close_expired(self, invitation: PortalInvitationModel, now: datetime) -> None:
        """Um vínculo vencido não pode impedir o novo."""

        self.db.execute(
            update(PortalLinkModel)
            .where(
                PortalLinkModel.patient_id == invitation.patient_id,
                PortalLinkModel.revoked_at.is_(None),
                PortalLinkModel.valid_until <= now,
            )
            .values(revoked_at=now)
        )

    def find(self, institution_id: str, email: str) -> PortalAccountModel | None:
        """Acha pelo que a pessoa digitou. Só depois de achar a sessão age pela organização."""

        hashed = login_digest(institution_id, email)
        declare(self.db, token_sha256=hashed)
        account = self.db.scalar(
            select(PortalAccountModel).where(PortalAccountModel.login_sha256 == hashed)
        )
        declare(self.db, token_sha256=None)
        if account is None:
            return None
        act_for_institution(self.db, account.institution_id)
        return account if self._institution(account.institution_id) is not None else None

    def login(self, institution_id: str, email: str, password: str) -> PortalAccountModel | None:
        account = self.find(institution_id, email)
        if account is None:
            burn_password_check(password)
            return None
        if not verify_password(password, account.hashed_password) or account.blocked_at:
            return None
        return account

    def open_session(self, account: PortalAccountModel, user_agent: str) -> str:
        token = secrets.token_urlsafe(32)
        self.db.add(
            PortalSessionModel(
                institution_id=account.institution_id,
                account_id=account.id,
                token_sha256=digest(token),
                device=device_name(user_agent),
                expires_at=datetime.now(UTC) + SESSION_VALID_FOR,
            )
        )
        self.db.flush()
        audit_portal(
            self.db, "portal.session.opened", "portal_account", account.id, account=account
        )
        return token

    def resume(self, token: str) -> tuple[PortalAccountModel, PortalSessionModel, Access] | None:
        hashed = digest(token)
        declare(self.db, token_sha256=hashed)
        session = self.db.scalar(
            select(PortalSessionModel).where(PortalSessionModel.token_sha256 == hashed)
        )
        if (
            session is None
            or session.revoked_at is not None
            or as_utc(session.expires_at) <= datetime.now(UTC)
        ):
            return None
        act_for_institution(self.db, session.institution_id)
        declare(self.db, token_sha256=None)
        account = self.db.get(PortalAccountModel, session.account_id)
        institution = self._institution(session.institution_id)
        if account is None or account.blocked_at is not None or institution is None:
            return None
        return account, session, access_to(institution)

    def _institution(self, institution_id: str) -> InstitutionModel | None:
        """Clínica encerrada ou sem o portal não abre a porta, e não explica por quê."""

        institution = OrganizationService(self.db, institution_id).get()
        closed = access_to(institution) is Access.CLOSED
        return None if closed or Module.PORTAL not in modules_of(institution) else institution


def active_links(db: Session, account: PortalAccountModel) -> list[PortalLinkModel]:
    now = datetime.now(UTC)
    return [
        link
        for link in db.scalars(
            select(PortalLinkModel)
            .where(PortalLinkModel.account_id == account.id)
            .order_by(PortalLinkModel.id)
        )
        if link_is_active(link.valid_until, link.revoked_at, now)
    ]


def link_to(
    db: Session, account: PortalAccountModel, patient_id: int, scope: Scope
) -> PortalLinkModel:
    """Paciente de outra pessoa, vínculo vencido e escopo fora do acordo respondem igual."""

    for link in active_links(db, account):
        if link.patient_id == patient_id and scope in link.scopes:
            return link
    raise PortalError("not_found", "Não encontrado.")
