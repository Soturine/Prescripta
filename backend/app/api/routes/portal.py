"""Portal do paciente. O primeiro roteador é da clínica; o segundo, de quem é atendido.

A sessão do portal é outra: nenhum código daqui abre a interface profissional, e nenhum código de lá
abre esta.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from sqlalchemy.orm import Session

from app.api.routes.clinic import clinic_errors
from app.core.auth import require_any_capability, require_capabilities
from app.core.config import is_local_environment, settings
from app.database.message_models import PortalPreferenceModel
from app.database.models import PatientModel, UserModel
from app.database.portal_models import (
    PortalAccountModel,
    PortalSessionModel,
    PortalSettingsModel,
    PortalUploadModel,
)
from app.database.seed import DEMO_INSTITUTION, PORTAL_ACCOUNT
from app.database.session import DbSession
from app.domain.messaging import MessageStatus
from app.domain.organization import Access
from app.domain.portal import SESSION_VALID_FOR, PortalError
from app.domain.user import Capability
from app.schemas.clinic_schema import ScheduleDate
from app.schemas.portal_schema import (
    PortalAccept,
    PortalAccessRead,
    PortalAppointmentRead,
    PortalAudience,
    PortalBooking,
    PortalBookingOptions,
    PortalChange,
    PortalDemoAccount,
    PortalExport,
    PortalInvitationPreview,
    PortalInvite,
    PortalInviteRead,
    PortalLogin,
    PortalMe,
    PortalMessageRead,
    PortalPasswordChange,
    PortalPasswordForgotten,
    PortalPasswordReset,
    PortalPreferencesRead,
    PortalPreferencesWrite,
    PortalProfile,
    PortalReleased,
    PortalRequestAnswer,
    PortalRequestAssign,
    PortalRequestCreate,
    PortalRequestRead,
    PortalRequestReview,
    PortalSessionRead,
    PortalSettingsRead,
    PortalSettingsWrite,
    PortalShareCreate,
    PortalSharedContent,
    PortalSharedItem,
    PortalShareRead,
    PortalSlotsRead,
    PortalTermAnswer,
    PortalTermDecision,
    PortalTermPublish,
    PortalTermRead,
    PortalTermReview,
    PortalToken,
    PortalUploadAccept,
    PortalUploadCreate,
    PortalUploadRead,
    PortalUploadReject,
    PortalUploadReview,
)
from app.services.auth_throttle import LoginThrottle
from app.services.message_channels import mail_is_on
from app.services.message_outbox import (
    MessageOutbox,
    PasswordReset,
    channels_offered,
    preferences,
    save_preferences,
)
from app.services.organization_service import OrganizationService
from app.services.portal_access import (
    PortalAdministration,
    PortalEntry,
    login_digest,
    portal_settings,
)
from app.services.portal_content import PortalContent, PortalDesk, PortalSharing
from app.services.portal_self import PortalSelf

COOKIE = "prescripta_portal"
COOKIE_PATH = f"{settings.api_prefix}/portal"

router = APIRouter(prefix="/portal-admin", tags=["portal"])
self_router = APIRouter(prefix="/portal", tags=["portal"])

Manager = Annotated[UserModel, Depends(require_capabilities(Capability.PORTAL_MANAGE))]
Sharer = Annotated[UserModel, Depends(require_capabilities(Capability.PORTAL_SHARE))]
Administrator = Annotated[
    UserModel,
    Depends(require_capabilities(Capability.PORTAL_MANAGE, Capability.ORGANIZATION_MANAGE)),
]
# Quem administra o portal vê todos os pedidos; quem atende, os que recebeu.
Answerer = Annotated[
    UserModel,
    Depends(require_any_capability(Capability.PORTAL_MANAGE, Capability.PORTAL_SHARE)),
]


def _pdf(content: bytes, name: str) -> Response:
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            # Nome neutro: o título pode conter informação clínica.
            "Content-Disposition": f'attachment; filename="{name}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "Cache-Control": "no-store",
        },
    )


# Clínica -----------------------------------------------------------------------------------------


@router.get("/patients/{patient_id}/access", response_model=list[PortalAccessRead])
def list_access(patient_id: int, db: DbSession, user: Manager) -> list[dict[str, object]]:
    return PortalAdministration(db, user).access(patient_id)


@router.post(
    "/invitations", response_model=PortalInviteRead, status_code=status.HTTP_201_CREATED
)
def invite(payload: PortalInvite, db: DbSession, user: Manager) -> PortalInviteRead:
    token, expires_at = PortalAdministration(db, user).invite(payload)
    return PortalInviteRead(token=token, expires_at=expires_at, emailed=mail_is_on())


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invitation(invitation_id: int, db: DbSession, user: Manager) -> None:
    PortalAdministration(db, user).revoke_invitation(invitation_id)


@router.delete("/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_link(link_id: int, db: DbSession, user: Manager) -> None:
    PortalAdministration(db, user).revoke_link(link_id)


@router.get("/settings", response_model=PortalSettingsRead)
def read_settings(db: DbSession, user: Manager) -> PortalSettingsModel:
    return portal_settings(db, user.institution_id)


@router.put("/settings", response_model=PortalSettingsRead)
def change_settings(
    payload: PortalSettingsWrite, db: DbSession, user: Administrator
) -> PortalSettingsModel:
    return PortalAdministration(db, user).configure(payload)


@router.get("/patients/{patient_id}/shares", response_model=list[PortalShareRead])
def list_shares(patient_id: int, db: DbSession, user: Sharer) -> list[dict[str, object]]:
    return PortalSharing(db, user).shares(patient_id)


@router.get("/patients/{patient_id}/audience", response_model=PortalAudience)
def preview_release(
    patient_id: int, db: DbSession, user: Sharer, record_id: int | None = None
) -> PortalAudience:
    return PortalSharing(db, user).audience(patient_id, record_id)


@router.get("/patients/{patient_id}/released", response_model=list[PortalReleased])
def list_released(patient_id: int, db: DbSession, user: Manager) -> list[dict[str, object]]:
    return PortalSharing(db, user).released(patient_id)


@router.post("/shares", response_model=PortalShareRead, status_code=status.HTTP_201_CREATED)
def share(payload: PortalShareCreate, db: DbSession, user: Sharer) -> dict[str, object]:
    service = PortalSharing(db, user)
    return service.describe(service.share(payload))


@router.delete("/shares/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_share(share_id: int, db: DbSession, user: Answerer) -> None:
    PortalSharing(db, user).revoke(share_id)


@router.get("/uploads", response_model=list[PortalUploadReview])
def list_waiting_uploads(db: DbSession, user: Sharer) -> list[dict[str, object]]:
    return PortalSharing(db, user).uploads()


@router.get("/uploads/{upload_id}/file", response_class=Response)
def read_upload(upload_id: int, db: DbSession, user: Sharer) -> Response:
    return _pdf(PortalSharing(db, user).upload_content(upload_id), f"envio-{upload_id}")


@router.post("/uploads/{upload_id}/accept", response_model=PortalUploadReview)
def accept_upload(
    upload_id: int, payload: PortalUploadAccept, db: DbSession, user: Sharer
) -> dict[str, object]:
    service = PortalSharing(db, user)
    return service.describe_upload(service.accept_upload(upload_id, payload))


@router.post("/uploads/{upload_id}/reject", response_model=PortalUploadReview)
def reject_upload(
    upload_id: int, payload: PortalUploadReject, db: DbSession, user: Sharer
) -> dict[str, object]:
    service = PortalSharing(db, user)
    return service.describe_upload(service.reject_upload(upload_id, payload.reason))


@router.get("/requests", response_model=list[PortalRequestReview])
def list_requests(
    db: DbSession, user: Answerer, answered: bool = False
) -> list[dict[str, object]]:
    return PortalDesk(db, user).requests(answered=answered)


@router.post("/requests/{request_id}/assign", response_model=PortalRequestReview)
def assign_request(
    request_id: int, payload: PortalRequestAssign, db: DbSession, user: Manager
) -> dict[str, object]:
    desk = PortalDesk(db, user)
    return desk.describe(desk.assign(request_id, payload.user_id))


@router.post("/requests/{request_id}/answer", response_model=PortalRequestReview)
def answer_request(
    request_id: int, payload: PortalRequestAnswer, db: DbSession, user: Answerer
) -> dict[str, object]:
    desk = PortalDesk(db, user)
    return desk.describe(desk.answer(request_id, payload))


@router.get("/terms", response_model=list[PortalTermReview])
def list_terms(db: DbSession, user: Manager) -> list[dict[str, object]]:
    return PortalDesk(db, user).terms()


@router.post(
    "/terms", response_model=list[PortalTermReview], status_code=status.HTTP_201_CREATED
)
def publish_term(
    payload: PortalTermPublish, db: DbSession, user: Administrator
) -> list[dict[str, object]]:
    desk = PortalDesk(db, user)
    desk.publish_term(payload)
    return desk.terms()


@router.get("/terms/{term_id}/decisions", response_model=list[PortalTermAnswer])
def list_term_answers(term_id: int, db: DbSession, user: Manager) -> list[dict[str, object]]:
    return PortalDesk(db, user).answers(term_id)


@router.delete("/terms/{term_id}", status_code=status.HTTP_204_NO_CONTENT)
def retire_term(term_id: int, db: DbSession, user: Administrator) -> None:
    PortalDesk(db, user).retire_term(term_id)


@router.post("/links/{link_id}/password", response_model=PortalToken)
def create_password_link(link_id: int, db: DbSession, user: Manager) -> PortalToken:
    """Para quem perdeu a senha e não recebe e-mail. A pessoa vê no portal que isto aconteceu."""

    return PortalToken(token=PasswordReset(db).issue_at_the_desk(link_id, user))


@router.get("/messages", response_model=list[PortalMessageRead])
def list_messages(
    db: DbSession, user: Manager, status: MessageStatus | None = None
) -> list[dict[str, object]]:
    return MessageOutbox(db, user.institution_id, user).listed(status)


@router.post("/messages/{message_id}/retry", status_code=status.HTTP_204_NO_CONTENT)
def retry_message(message_id: int, db: DbSession, user: Manager) -> None:
    MessageOutbox(db, user.institution_id, user).retry(message_id)


# Entrada do paciente -----------------------------------------------------------------------------


def _throttled(db: Session, key: str) -> LoginThrottle:
    throttle = LoginThrottle(db)
    if throttle.locked(key):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas. Aguarde antes de tentar novamente.",
            headers={"Retry-After": "900"},
        )
    return throttle


def _open(db: Session, request: Request, response: Response, account: PortalAccountModel) -> None:
    token = PortalEntry(db).open_session(account, request.headers.get("user-agent", ""))
    response.set_cookie(
        key=COOKIE,
        value=token,
        httponly=True,
        secure=not is_local_environment(settings.environment),
        samesite="strict",
        max_age=int(SESSION_VALID_FOR.total_seconds()),
        path=COOKIE_PATH,
    )


@self_router.get("/demo-accounts", response_model=list[PortalDemoAccount])
def demo_accounts() -> list[PortalDemoAccount]:
    """Pessoa fictícia do seed local. Vazio em qualquer outro ambiente."""

    if not (settings.auto_seed and is_local_environment(settings.environment)):
        return []
    name, email, password = PORTAL_ACCOUNT
    return [
        PortalDemoAccount(
            institution_id=DEMO_INSTITUTION, name=name, email=email, password=password
        )
    ]


@self_router.post("/invitations/preview", response_model=PortalInvitationPreview)
def preview_invitation(payload: PortalToken, db: DbSession) -> PortalInvitationPreview:
    entry = PortalEntry(db)
    invitation = entry.invitation(payload.token)
    institution = OrganizationService(db, invitation.institution_id).get()
    return PortalInvitationPreview(
        institution_id=institution.id,
        institution_name=institution.name,
        name=invitation.name,
        email=invitation.email,
        relation=invitation.relation,
        has_account=entry.account_for(invitation) is not None,
    )


@self_router.post("/invitations/accept", status_code=status.HTTP_204_NO_CONTENT)
def accept_invitation(
    payload: PortalAccept, db: DbSession, request: Request, response: Response
) -> None:
    entry = PortalEntry(db)
    invitation = entry.invitation(payload.token)
    key = login_digest(invitation.institution_id, invitation.email)
    throttle = _throttled(db, key)
    try:
        account = entry.accept(payload)
    except PortalError as exc:
        if exc.code in {"wrong_password", "birth_date_mismatch"}:
            throttle.failure(
                key,
                reason=f"portal_{exc.code}",
                action="portal.login_failed",
                institution_id=invitation.institution_id,
            )
            db.commit()
        raise
    _open(db, request, response, account)


@self_router.post("/login", status_code=status.HTTP_204_NO_CONTENT)
def login(payload: PortalLogin, db: DbSession, request: Request, response: Response) -> None:
    key = login_digest(payload.institution_id, payload.email)
    throttle = _throttled(db, key)
    account = PortalEntry(db).login(payload.institution_id, payload.email, payload.password)
    if account is None:
        throttle.failure(key, reason="portal_invalid", action="portal.login_failed")
        db.commit()
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail={"code": "portal_login_failed", "message": "E-mail ou senha não conferem."},
        )
    throttle.clear(key)
    _open(db, request, response, account)


@self_router.post("/password/forgotten", status_code=status.HTTP_204_NO_CONTENT)
def forgot_password(payload: PortalPasswordForgotten, db: DbSession) -> None:
    PasswordReset(db).request(payload.institution_id, payload.email)


@self_router.post("/password/reset", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(payload: PortalPasswordReset, db: DbSession) -> None:
    PasswordReset(db).finish(payload.token, payload.new_password)


@dataclass(frozen=True)
class PortalCaller:
    account: PortalAccountModel
    session: PortalSessionModel
    access: Access


def portal_caller(
    request: Request,
    db: DbSession,
    token: Annotated[str | None, Cookie(alias=COOKIE)] = None,
    expected: Annotated[int | None, Header(alias="X-Portal-Account")] = None,
) -> PortalCaller:
    found = PortalEntry(db).resume(token) if token else None
    if found is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail={"code": "portal_session_ended", "message": "Entre de novo para continuar."},
        )
    caller = PortalCaller(*found)
    # Outra pessoa entrou neste navegador: a aba que ficou aberta não lê nem escreve por ela.
    if expected is not None and expected != caller.account.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "account_changed", "message": "Outra conta entrou neste aparelho."},
        )
    changes = request.method not in {"GET", "HEAD", "OPTIONS"}
    # Mesmo com a organização em modo de leitura, a pessoa cuida da própria conta.
    if (
        changes
        and caller.access is not Access.FULL
        and not request.url.path.startswith(f"{COOKIE_PATH}/account")
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={
                "code": "organization_read_only",
                "message": "A clínica não está recebendo pedidos por aqui agora.",
            },
        )
    return caller


Caller = Annotated[PortalCaller, Depends(portal_caller)]


def informed_caller(caller: Caller, db: DbSession) -> PortalCaller:
    """Quem ainda não leu o aviso em vigor cuida da própria conta, mas não abre dados."""

    if PortalContent(db, caller.account).pending_notices():
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={"code": "terms_pending", "message": "Leia o aviso da clínica para continuar."},
        )
    return caller


Informed = Annotated[PortalCaller, Depends(informed_caller)]


@self_router.get("/me", response_model=PortalMe)
def me(caller: Caller, db: DbSession) -> dict[str, object]:
    return {
        **PortalSelf(db, caller.account).me(),
        "read_only": caller.access is not Access.FULL,
        "pending_notices": PortalContent(db, caller.account).pending_notices(),
    }


@self_router.post("/account/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(caller: Caller, db: DbSession, response: Response) -> None:
    PortalSelf(db, caller.account).end_session(caller.session.id)
    response.delete_cookie(COOKIE, path=COOKIE_PATH, httponly=True, samesite="strict")


@self_router.get("/account/sessions", response_model=list[PortalSessionRead])
def list_sessions(caller: Caller, db: DbSession) -> list[PortalSessionRead]:
    return [
        PortalSessionRead(
            id=item.id,
            device=item.device,
            created_at=item.created_at,
            expires_at=item.expires_at,
            current=item.id == caller.session.id,
        )
        for item in PortalSelf(db, caller.account).sessions()
    ]


@self_router.delete("/account/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def end_session(session_id: int, caller: Caller, db: DbSession) -> None:
    PortalSelf(db, caller.account).end_session(session_id)


@contextmanager
def _counting_wrong_passwords(db: Session, caller: PortalCaller) -> Iterator[None]:
    """Quem está com a sessão aberta de outra pessoa não pode adivinhar a senha à vontade."""

    key = login_digest(caller.account.institution_id, caller.account.email)
    throttle = _throttled(db, key)
    try:
        yield
    except PortalError as exc:
        if exc.code == "wrong_password":
            throttle.failure(
                key,
                reason="portal_reauthentication",
                action="portal.login_failed",
                institution_id=caller.account.institution_id,
            )
            db.commit()
        raise


@self_router.post("/account/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(payload: PortalPasswordChange, caller: Caller, db: DbSession) -> None:
    with _counting_wrong_passwords(db, caller):
        PortalSelf(db, caller.account).change_password(
            payload.password, payload.new_password, caller.session
        )


@self_router.get("/account/preferences", response_model=PortalPreferencesRead)
def my_preferences(caller: Caller, db: DbSession) -> PortalPreferencesRead:
    return _preferences(preferences(db, caller.account))


@self_router.put("/account/preferences", response_model=PortalPreferencesRead)
def change_preferences(
    payload: PortalPreferencesWrite, caller: Caller, db: DbSession
) -> PortalPreferencesRead:
    return _preferences(save_preferences(db, caller.account, payload))


def _preferences(chosen: PortalPreferenceModel) -> PortalPreferencesRead:
    return PortalPreferencesRead.model_validate(chosen).model_copy(
        update={"channels": channels_offered()}
    )


@self_router.get("/account/terms", response_model=list[PortalTermRead])
def my_terms(caller: Caller, db: DbSession) -> list[dict[str, object]]:
    return PortalContent(db, caller.account).terms()


@self_router.post("/account/terms/{term_id}", response_model=list[PortalTermRead])
def decide_term(
    term_id: int, payload: PortalTermDecision, caller: Caller, db: DbSession
) -> list[dict[str, object]]:
    content = PortalContent(db, caller.account)
    content.decide(term_id, payload.accepted)
    db.flush()
    return content.terms()


@self_router.post("/account/export/{patient_id}", response_class=Response)
def export_data(
    patient_id: int, payload: PortalExport, caller: Informed, db: DbSession
) -> Response:
    with _counting_wrong_passwords(db, caller):
        content = PortalContent(db, caller.account).export(patient_id, payload.password)
    return Response(
        content=content,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="meus-dados.zip"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


# Agenda do paciente ------------------------------------------------------------------------------


@self_router.get(
    "/patients/{patient_id}/appointments", response_model=list[PortalAppointmentRead]
)
def appointments(patient_id: int, caller: Informed, db: DbSession) -> list[dict[str, object]]:
    return PortalSelf(db, caller.account).appointments(patient_id)


@self_router.get(
    "/patients/{patient_id}/booking-options", response_model=PortalBookingOptions
)
def booking_options(patient_id: int, caller: Informed, db: DbSession) -> dict[str, object]:
    return PortalSelf(db, caller.account).options(patient_id)


@self_router.get("/patients/{patient_id}/slots", response_model=PortalSlotsRead)
def slots(
    patient_id: int,
    service_id: int,
    location_id: int,
    date_from: ScheduleDate,
    caller: Informed,
    db: DbSession,
) -> dict[str, object]:
    with clinic_errors():
        return PortalSelf(db, caller.account).slots(
            patient_id, service_id, location_id, date_from
        )


@self_router.post(
    "/patients/{patient_id}/appointments",
    response_model=PortalAppointmentRead,
    status_code=status.HTTP_201_CREATED,
)
def book(
    patient_id: int, payload: PortalBooking, caller: Informed, db: DbSession
) -> dict[str, object]:
    with clinic_errors():
        return PortalSelf(db, caller.account).book(patient_id, payload)


@self_router.get("/appointments/{appointment_id}/calendar", response_class=Response)
def appointment_calendar(appointment_id: int, caller: Informed, db: DbSession) -> Response:
    return Response(
        content=PortalSelf(db, caller.account).calendar(appointment_id),
        media_type="text/calendar",
        headers={
            "Content-Disposition": 'attachment; filename="compromisso.ics"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@self_router.post("/appointments/{appointment_id}/{action}", response_model=PortalAppointmentRead)
def change_appointment(
    appointment_id: int,
    action: Literal["confirm", "cancel"],
    payload: PortalChange,
    caller: Informed,
    db: DbSession,
) -> dict[str, object]:
    with clinic_errors():
        return PortalSelf(db, caller.account).change(
            appointment_id, action, payload.expected_version
        )


# Conteúdo do paciente ----------------------------------------------------------------------------


@self_router.get("/patients/{patient_id}/shares", response_model=list[PortalSharedItem])
def shared_with_me(patient_id: int, caller: Informed, db: DbSession) -> list[dict[str, object]]:
    return PortalContent(db, caller.account).shares(patient_id)


@self_router.get("/shares/{share_id}", response_model=PortalSharedContent)
def open_share(share_id: int, caller: Informed, db: DbSession) -> dict[str, object]:
    return PortalContent(db, caller.account).open(share_id, caller.session)


@self_router.get("/shares/{share_id}/file", response_class=Response)
def download_share(
    share_id: int,
    code: Annotated[str, Query(max_length=100)],
    caller: Informed,
    db: DbSession,
) -> Response:
    content = PortalContent(db, caller.account).file(share_id, code, caller.session)
    return _pdf(content, f"documento-{share_id}")


@self_router.get("/patients/{patient_id}/uploads", response_model=list[PortalUploadRead])
def my_uploads(patient_id: int, caller: Informed, db: DbSession) -> list[PortalUploadModel]:
    return PortalContent(db, caller.account).uploads(patient_id)


@self_router.post(
    "/patients/{patient_id}/uploads",
    response_model=PortalUploadRead,
    status_code=status.HTTP_201_CREATED,
)
def send_upload(
    patient_id: int, payload: PortalUploadCreate, caller: Informed, db: DbSession
) -> PortalUploadModel:
    return PortalContent(db, caller.account).upload(patient_id, payload)


@self_router.get("/patients/{patient_id}/requests", response_model=list[PortalRequestRead])
def my_requests(patient_id: int, caller: Informed, db: DbSession) -> list[dict[str, object]]:
    return PortalContent(db, caller.account).requests(patient_id)


@self_router.post(
    "/patients/{patient_id}/requests",
    response_model=PortalRequestRead,
    status_code=status.HTTP_201_CREATED,
)
def send_request(
    patient_id: int, payload: PortalRequestCreate, caller: Informed, db: DbSession
) -> dict[str, object]:
    return PortalContent(db, caller.account).ask(patient_id, payload)


@self_router.get("/patients/{patient_id}/profile", response_model=PortalProfile)
def my_profile(patient_id: int, caller: Informed, db: DbSession) -> PatientModel:
    return PortalContent(db, caller.account).profile(patient_id)
