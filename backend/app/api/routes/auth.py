from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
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
from app.database.session import get_db
from app.repositories.user_repository import UserRepository
from app.schemas.auth_schema import (
    DemoAccount,
    LoginRequest,
    MfaCode,
    MfaEnrollment,
    MfaStatus,
    PasswordAndCode,
    PasswordConfirmation,
    RecoveryCodes,
    TokenResponse,
)
from app.schemas.user_schema import UserRead
from app.services.account_security import AccountSecurityService
from app.services.audit_service import AuditService
from app.services.auth_throttle import LoginThrottle
from app.services.session_revocation import SessionRevocationService

router = APIRouter(prefix="/auth", tags=["auth"])
DbSession = Annotated[Session, Depends(get_db)]


def _reject_if_locked(throttle: LoginThrottle, email: str) -> None:
    if throttle.locked(email):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas. Aguarde antes de tentar novamente.",
            headers={"Retry-After": "900"},
        )


def _open_session(response: Response, user: UserModel) -> str:
    token = create_access_token(str(user.id), session_version=user.session_version)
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


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: DbSession, response: Response) -> TokenResponse:
    throttle = LoginThrottle(db)
    _reject_if_locked(throttle, payload.email)
    user = UserRepository(db).get_by_email(payload.email)
    if user is None:
        # Mesmo custo de uma senha errada: a duração não revela quais e-mails existem.
        burn_password_check(payload.password)
    if user is None or not verify_password(payload.password, user.hashed_password):
        throttle.failure(payload.email, reason="invalid_credentials")
        # A tentativa negada é a operação inteira deste command e precisa ser
        # durável antes que o HTTPException encerre a dependency generator.
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha invalidos.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuário inativo.",
        )
    if user.mfa_enabled and not AccountSecurityService(db).accept_code(user, payload.mfa_code):
        if payload.mfa_code:
            throttle.failure(payload.email, reason="invalid_mfa")
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "mfa_invalid" if payload.mfa_code else "mfa_required",
                "message": "Informe o código do aplicativo autenticador.",
            },
        )

    throttle.success(payload.email, user_id=user.id, user_role=user.role)
    return TokenResponse(
        access_token=_open_session(response, user),
        user=UserRead.model_validate(user),
    )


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


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    db: DbSession,
    credentials: BearerToken,
    session_cookie: Annotated[str | None, Cookie(alias="prescripta_session")] = None,
) -> Response:
    # Revoga no servidor cada token apresentado (cookie e/ou Bearer) até o próprio `exp`;
    # apagar o cookie sozinho deixava o JWT copiado válido. Token ausente/inválido: idempotente.
    revocation = SessionRevocationService(db)
    for token in {
        session_cookie,
        credentials.credentials if credentials is not None else None,
    } - {None}:
        try:
            revocation.revoke(decode_access_token(token))
        except ValueError:
            continue
    response.delete_cookie("prescripta_session", path="/", httponly=True, samesite="lax")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserRead)
def me(current_user: CurrentUser) -> UserRead:
    return UserRead.model_validate(current_user)


# Segundo fator e sessões. Falha aqui responde 403/422, nunca 401: a sessão continua válida e o
# navegador não deve encerrá-la por causa de um código digitado errado.


def _confirm_identity(
    db: Session, user: UserModel, password: str, code: str | None = None, *, need_code: bool = False
) -> None:
    throttle = LoginThrottle(db)
    _reject_if_locked(throttle, user.email)
    accepted = verify_password(password, user.hashed_password) and (
        not need_code or AccountSecurityService(db).accept_code(user, code)
    )
    if not accepted:
        throttle.failure(user.email, reason="invalid_reauthentication")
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
    _confirm_identity(db, current_user, payload.password)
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
        throttle.failure(current_user.email, reason="invalid_mfa_enrollment")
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
    _confirm_identity(db, current_user, payload.password, payload.code, need_code=True)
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
    _confirm_identity(db, current_user, payload.password, payload.code, need_code=True)
    AccountSecurityService(db).disable(current_user, actor=current_user)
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
