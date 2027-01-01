from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.auth import BearerToken, CurrentUser
from app.core.config import is_local_environment, settings
from app.core.security import (
    burn_password_check,
    create_access_token,
    decode_access_token,
    verify_password,
)
from app.database.models import UserModel
from app.database.seed import DEMO_USERS
from app.database.session import DbSession
from app.database.tenancy import act_for_institution
from app.domain.account_mail import TokenPurpose
from app.domain.messaging import Channel
from app.domain.organization import Access, OrganizationError
from app.repositories.user_repository import UserRepository
from app.schemas.auth_schema import (
    DemoAccount,
    LoginRequest,
    MailedToken,
    MfaCode,
    MfaEnrollment,
    MfaStatus,
    PasswordAndCode,
    PasswordChange,
    PasswordConfirmation,
    PasswordForgotten,
    PasswordReset,
    ProviderEntered,
    ProviderLink,
    ProviderReturn,
    ProviderStarted,
    RecoveryCodes,
    SignInOptions,
    TokenResponse,
)
from app.schemas.organization_schema import (
    InvitationAccept,
    InvitationPreview,
    InvitationToken,
    MembershipRead,
    OrganizationSwitch,
    SessionUserRead,
)
from app.schemas.user_schema import UserRead
from app.services.account_mail import AccountTokens
from app.services.account_security import AccountSecurityService
from app.services.audit_service import AuditService
from app.services.auth_throttle import LoginThrottle
from app.services.identity_provider import (
    STATE_SECONDS,
    IdentityProvider,
    LinkedLogins,
    Trip,
    provider_name,
    returning,
    seal_trip,
)
from app.services.message_channels import channel_state, mail_is_on
from app.services.organization_service import (
    InvitationAcceptance,
    OrganizationService,
    access_to,
    describe,
)
from app.services.session_revocation import SessionRevocationService

router = APIRouter(prefix="/auth", tags=["auth"])

PROVIDER_COOKIE = "prescripta_provider"
PROVIDER_PATH = f"{settings.api_prefix}/auth/provider"
ProviderCookie = Annotated[str | None, Cookie(alias=PROVIDER_COOKIE)]


def _reject_if_locked(throttle: LoginThrottle, email: str) -> None:
    if throttle.locked(email):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas. Aguarde antes de tentar novamente.",
            headers={"Retry-After": "900"},
        )


def _open_session(response: Response, user: UserModel) -> str:
    token = create_access_token(
        str(user.id),
        session_version=user.session_version,
        identity_version=user.identity.session_version,
    )
    response.set_cookie(
        key="prescripta_session",
        value=token,
        httponly=True,
        secure=not is_local_environment(settings.environment),
        samesite="lax",
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )
    return token


def _usable(user: UserModel) -> bool:
    return user.is_active and access_to(user.institution) is not Access.CLOSED


def session_user(user: UserModel) -> SessionUserRead:
    person = UserRead.model_validate(user).model_dump()
    return SessionUserRead(
        **person,
        organization=describe(user.institution),
        email_confirmed=user.identity.email_confirmed_at is not None,
    )


def _enter(db: Session, response: Response, user: UserModel) -> TokenResponse:
    act_for_institution(db, user.institution_id)
    LoginThrottle(db).success(user.email, user_id=user.id, user_role=user.role)
    return TokenResponse(
        access_token=_open_session(response, user),
        user=session_user(user),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: DbSession, response: Response) -> TokenResponse:
    throttle = LoginThrottle(db)
    _reject_if_locked(throttle, payload.email)
    repository = UserRepository(db)
    identity = repository.identity(payload.email)
    if identity is None:
        # Mesmo custo de uma senha errada: a duração não revela quais e-mails existem.
        burn_password_check(payload.password)
    memberships = repository.memberships(identity) if identity else []
    # A tentativa aparece na auditoria de uma organização da conta, sem revelar as outras.
    home = memberships[0].institution_id if memberships else None
    if identity is None or not verify_password(payload.password, identity.hashed_password):
        act_for_institution(db, home or "")
        throttle.failure(payload.email, reason="invalid_credentials", institution_id=home)
        # A tentativa negada é a operação inteira deste command e precisa ser
        # durável antes que o HTTPException encerre a dependency generator.
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha inválidos.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = next(filter(_usable, memberships), None)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuário inativo.",
        )
    act_for_institution(db, user.institution_id)
    if identity.mfa_enabled and not AccountSecurityService(db).accept_code(user, payload.mfa_code):
        if payload.mfa_code:
            throttle.failure(
                payload.email, reason="invalid_mfa", institution_id=user.institution_id
            )
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "mfa_invalid" if payload.mfa_code else "mfa_required",
                "message": "Informe o código do aplicativo autenticador.",
            },
        )
    return _enter(db, response, user)


# Por e-mail ------------------------------------------------------------------------------------


@router.get("/options", response_model=SignInOptions)
def sign_in_options() -> SignInOptions:
    return SignInOptions(
        mail=channel_state(Channel.EMAIL),
        password_recovery=mail_is_on(),
        provider=provider_name(),
    )


@router.post("/password/forgotten", status_code=status.HTTP_204_NO_CONTENT)
def forgot_password(payload: PasswordForgotten, db: DbSession) -> None:
    """Não diz se a conta existe: quem pede recebe sempre a mesma resposta."""

    if not mail_is_on():
        raise OrganizationError("mail_off", "Esta instalação não envia e-mail.")
    repository = UserRepository(db)
    identity = repository.identity(payload.email)
    memberships = repository.memberships(identity) if identity else []
    user = next(filter(_usable, memberships), None)
    if user is not None:
        act_for_institution(db, user.institution_id)
        AccountTokens(db).ask(user, TokenPurpose.PASSWORD)


@router.post("/password/reset", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(payload: PasswordReset, db: DbSession) -> None:
    AccountTokens(db).reset_password(payload.token, payload.new_password)


@router.post("/email/confirmation", status_code=status.HTTP_204_NO_CONTENT)
def ask_to_confirm_email(current_user: CurrentUser, db: DbSession) -> None:
    if current_user.identity.email_confirmed_at is not None:
        raise OrganizationError("already_confirmed", "Este e-mail já foi confirmado.")
    AccountTokens(db).ask(current_user, TokenPurpose.EMAIL)


@router.post("/email/confirm", status_code=status.HTTP_204_NO_CONTENT)
def confirm_email(payload: MailedToken, db: DbSession) -> None:
    AccountTokens(db).confirm_email(payload.token)


# Conta externa ---------------------------------------------------------------------------------


def _remember(response: Response, trip: Trip) -> None:
    response.set_cookie(
        PROVIDER_COOKIE,
        seal_trip(trip),
        max_age=STATE_SECONDS,
        path=PROVIDER_PATH,
        httponly=True,
        secure=not is_local_environment(settings.environment),
        samesite="lax",
    )


@router.post("/provider/start", response_model=ProviderStarted)
def start_provider(response: Response) -> ProviderStarted:
    url, trip = IdentityProvider().start("enter")
    _remember(response, trip)
    return ProviderStarted(authorize_url=url)


@router.post("/provider/finish", response_model=ProviderEntered)
def finish_provider(
    payload: ProviderReturn, db: DbSession, response: Response, sealed: ProviderCookie = None
) -> ProviderEntered:
    login = IdentityProvider().finish(returning(sealed, "enter", payload.state), payload.code)
    user = _owner_of(db, login)
    if user.identity.mfa_enabled:
        _remember(response, Trip(purpose="mfa", login=login))
        return ProviderEntered(mfa_required=True)
    response.delete_cookie(PROVIDER_COOKIE, path=PROVIDER_PATH)
    return ProviderEntered(session=_enter(db, response, user))


@router.post("/provider/mfa", response_model=ProviderEntered)
def finish_provider_mfa(
    payload: MfaCode, db: DbSession, response: Response, sealed: ProviderCookie = None
) -> ProviderEntered:
    """O provedor já disse quem é. Falta o segundo fator, que continua sendo o desta conta."""

    user = _owner_of(db, returning(sealed, "mfa").login)
    throttle = LoginThrottle(db)
    _reject_if_locked(throttle, user.email)
    if not AccountSecurityService(db).accept_code(user, payload.code):
        throttle.failure(user.email, reason="invalid_mfa", institution_id=user.institution_id)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "mfa_invalid", "message": "Código incorreto ou expirado."},
        )
    response.delete_cookie(PROVIDER_COOKIE, path=PROVIDER_PATH)
    return ProviderEntered(session=_enter(db, response, user))


def _owner_of(db: Session, login: str) -> UserModel:
    identity = LinkedLogins(db).owner(login)
    user = next(filter(_usable, UserRepository(db).memberships(identity)), None)
    if user is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Usuário inativo.")
    act_for_institution(db, user.institution_id)
    return user


@router.get("/provider/link", response_model=ProviderLink)
def read_provider_link(current_user: CurrentUser, db: DbSession) -> ProviderLink:
    found = LinkedLogins(db).of(current_user) if provider_name() else None
    return ProviderLink(
        provider=provider_name(),
        linked=found is not None,
        linked_at=found.created_at if found else None,
        last_used_at=found.last_used_at if found else None,
    )


@router.post("/provider/link/start", response_model=ProviderStarted)
def start_provider_link(
    payload: PasswordConfirmation, current_user: CurrentUser, db: DbSession, response: Response
) -> ProviderStarted:
    confirm_identity(db, current_user, payload.password)
    url, trip = IdentityProvider().start("link", current_user.id)
    _remember(response, trip)
    return ProviderStarted(authorize_url=url)


@router.post("/provider/link/finish", status_code=status.HTTP_204_NO_CONTENT)
def finish_provider_link(
    payload: ProviderReturn,
    current_user: CurrentUser,
    db: DbSession,
    response: Response,
    sealed: ProviderCookie = None,
) -> None:
    trip = returning(sealed, "link", payload.state, current_user.id)
    LinkedLogins(db).link(current_user, IdentityProvider().finish(trip, payload.code))
    response.delete_cookie(PROVIDER_COOKIE, path=PROVIDER_PATH)


@router.post("/provider/link/remove", status_code=status.HTTP_204_NO_CONTENT)
def remove_provider_link(
    payload: PasswordConfirmation, current_user: CurrentUser, db: DbSession
) -> None:
    confirm_identity(db, current_user, payload.password)
    LinkedLogins(db).remove(current_user)


# Organizações da pessoa ------------------------------------------------------------------------


@router.get("/memberships", response_model=list[MembershipRead])
def list_memberships(current_user: CurrentUser, db: DbSession) -> list[MembershipRead]:
    return [
        MembershipRead(
            institution_id=member.institution_id,
            institution_name=member.institution.name,
            role=member.role,
            current=member.id == current_user.id,
        )
        for member in UserRepository(db).memberships(current_user.identity)
        if _usable(member)
    ]


@router.post("/switch", response_model=TokenResponse)
def switch_organization(
    payload: OrganizationSwitch,
    current_user: CurrentUser,
    db: DbSession,
    response: Response,
    credentials: BearerToken,
    session_cookie: Annotated[str | None, Cookie(alias="prescripta_session")] = None,
) -> TokenResponse:
    """Abre uma sessão no outro vínculo da mesma pessoa e encerra a atual."""

    target = next(
        (
            member
            for member in UserRepository(db).memberships(current_user.identity)
            if member.institution_id == payload.institution_id and _usable(member)
        ),
        None,
    )
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Organização não encontrada."
        )
    AuditService(db).record_action(
        user=current_user,
        action="auth.organization_left",
        resource_type="authentication",
        resource_id=str(current_user.id),
        details={},
    )
    _revoke(db, session_cookie, credentials.credentials if credentials else None)
    db.flush()
    return _enter(db, response, target)


@router.post("/invitations/preview", response_model=InvitationPreview)
def preview_invitation(payload: InvitationToken, db: DbSession) -> InvitationPreview:
    invitation = InvitationAcceptance(db).open(payload.token)
    institution = OrganizationService(db, invitation.institution_id).get()
    return InvitationPreview(
        institution_name=institution.name,
        name=invitation.name,
        email=invitation.email,
        role=invitation.role,
        expires_at=invitation.expires_at,
    )


@router.post("/invitations/accept", response_model=TokenResponse)
def accept_invitation(
    payload: InvitationAccept, db: DbSession, response: Response
) -> TokenResponse:
    acceptance, throttle = InvitationAcceptance(db), LoginThrottle(db)
    invitation = acceptance.open(payload.token)
    email, institution_id = invitation.email, invitation.institution_id
    _reject_if_locked(throttle, email)
    try:
        member = acceptance.accept(
            payload.token,
            payload.password,
            payload.mfa_code,
            payload.new_password,
            payload.mail_proof,
        )
    except OrganizationError as exc:
        if exc.code in {"wrong_password", "mfa_invalid"}:
            throttle.failure(
                email, reason=f"invitation_{exc.code}", institution_id=institution_id
            )
            db.commit()
        raise
    return _enter(db, response, member)


@router.get("/demo-accounts", response_model=list[DemoAccount])
def demo_accounts() -> list[DemoAccount]:
    """Contas sintéticas do seed local, uma por papel. Vazio em qualquer outro ambiente."""

    if not (settings.auto_seed and is_local_environment(settings.environment)):
        return []
    first_by_role = {role: (email, password) for _, email, password, role, _ in DEMO_USERS[::-1]}
    return [
        DemoAccount(email=email, password=password, role=role)
        for role, (email, password) in reversed(first_by_role.items())
    ]


def _revoke(db: Session, *tokens: str | None) -> None:
    """Revoga no servidor cada token apresentado, até o próprio `exp`.

    Apagar o cookie sozinho deixaria válido um JWT copiado. Token ausente ou inválido é ignorado.
    """

    revocation = SessionRevocationService(db)
    for token in set(tokens) - {None}:
        try:
            revocation.revoke(decode_access_token(token))
        except ValueError:
            continue


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    db: DbSession,
    credentials: BearerToken,
    session_cookie: Annotated[str | None, Cookie(alias="prescripta_session")] = None,
) -> Response:
    _revoke(db, session_cookie, credentials.credentials if credentials is not None else None)
    response.delete_cookie("prescripta_session", path="/", httponly=True, samesite="lax")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=SessionUserRead)
def me(current_user: CurrentUser) -> SessionUserRead:
    return session_user(current_user)


# Segundo fator e sessões. Falha aqui responde 403/422, nunca 401: a sessão continua válida e o
# navegador não deve encerrá-la por causa de um código digitado errado.


def confirm_identity(
    db: Session, user: UserModel, password: str, code: str | None = None, *, need_code: bool = False
) -> None:
    throttle = LoginThrottle(db)
    _reject_if_locked(throttle, user.email)
    accepted = verify_password(password, user.identity.hashed_password) and (
        not need_code or AccountSecurityService(db).accept_code(user, code)
    )
    if not accepted:
        throttle.failure(
            user.email, reason="invalid_reauthentication", institution_id=user.institution_id
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "reauthentication_failed", "message": "Senha ou código incorreto."},
        )


@router.get("/mfa", response_model=MfaStatus)
def mfa_status(current_user: CurrentUser, db: DbSession) -> MfaStatus:
    return MfaStatus(
        enabled=current_user.mfa_enabled,
        recovery_codes_remaining=AccountSecurityService(db).remaining(current_user),
    )


def _require_mfa(user: UserModel, enabled: bool) -> None:
    if user.mfa_enabled is not enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "mfa_state", "message": "O segundo fator já está neste estado."},
        )


@router.post("/mfa/enrollment", response_model=MfaEnrollment)
def start_mfa_enrollment(
    payload: PasswordConfirmation, current_user: CurrentUser, db: DbSession, response: Response
) -> MfaEnrollment:
    _require_mfa(current_user, False)
    confirm_identity(db, current_user, payload.password)
    secret, uri = AccountSecurityService(db).start_enrollment(current_user)
    response.headers["Cache-Control"] = "no-store"
    return MfaEnrollment(secret=secret, otpauth_uri=uri)


@router.post("/mfa/enrollment/confirm", response_model=RecoveryCodes)
def confirm_mfa_enrollment(
    payload: MfaCode, current_user: CurrentUser, db: DbSession, response: Response
) -> RecoveryCodes:
    _require_mfa(current_user, False)
    service, throttle = AccountSecurityService(db), LoginThrottle(db)
    _reject_if_locked(throttle, current_user.email)
    if not service.accept_code(current_user, payload.code, recovery=False):
        throttle.failure(
            current_user.email,
            reason="invalid_mfa_enrollment",
            institution_id=current_user.institution_id,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "mfa_invalid", "message": "Código incorreto ou expirado."},
        )
    codes = service.enable(current_user)
    service.end_sessions(current_user)
    _open_session(response, current_user)
    response.headers["Cache-Control"] = "no-store"
    return RecoveryCodes(recovery_codes=codes)


@router.post("/mfa/recovery-codes", response_model=RecoveryCodes)
def renew_recovery_codes(
    payload: PasswordAndCode, current_user: CurrentUser, db: DbSession, response: Response
) -> RecoveryCodes:
    _require_mfa(current_user, True)
    confirm_identity(db, current_user, payload.password, payload.code, need_code=True)
    codes = AccountSecurityService(db).issue_recovery_codes(current_user)
    AuditService(db).record_action(
        user=current_user,
        action="auth.mfa_recovery_codes_renewed",
        resource_type="user",
        resource_id=str(current_user.id),
        details={},
    )
    response.headers["Cache-Control"] = "no-store"
    return RecoveryCodes(recovery_codes=codes)


@router.post("/mfa/disable", status_code=status.HTTP_204_NO_CONTENT)
def disable_mfa(
    payload: PasswordAndCode, current_user: CurrentUser, db: DbSession, response: Response
) -> None:
    _require_mfa(current_user, True)
    confirm_identity(db, current_user, payload.password, payload.code, need_code=True)
    AccountSecurityService(db).disable(current_user, actor=current_user)
    _open_session(response, current_user)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: PasswordChange, current_user: CurrentUser, db: DbSession, response: Response
) -> None:
    confirm_identity(
        db, current_user, payload.password, payload.code, need_code=current_user.mfa_enabled
    )
    AccountSecurityService(db).change_password(current_user, payload.new_password)
    _open_session(response, current_user)


@router.post("/sessions/end-others", status_code=status.HTTP_204_NO_CONTENT)
def end_other_sessions(current_user: CurrentUser, db: DbSession, response: Response) -> None:
    AccountSecurityService(db).end_sessions(current_user)
    AuditService(db).record_action(
        user=current_user,
        action="auth.sessions_ended",
        resource_type="user",
        resource_id=str(current_user.id),
        details={},
    )
    _open_session(response, current_user)
