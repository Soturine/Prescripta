from collections.abc import Callable
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decode_access_token
from app.database.models import UserModel
from app.database.session import get_db
from app.database.tenancy import declare
from app.domain.organization import Access, Module
from app.domain.user import Capability
from app.repositories.user_repository import UserRepository
from app.services.organization_service import access_to, modules_of, operates_platform
from app.services.session_revocation import SessionRevocationService

bearer_scheme = HTTPBearer(auto_error=False)
DbSession = Annotated[Session, Depends(get_db)]
BearerToken = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]

# Com a organização em modo de leitura, ainda é preciso cuidar da própria conta, levar os dados
# embora e desfazer o pedido de exclusão.
WRITABLE_WHEN_READ_ONLY = (
    f"{settings.api_prefix}/auth/",
    f"{settings.api_prefix}/organization/export",
    f"{settings.api_prefix}/organization/deletion",
    # Regularizar a assinatura é o que devolve a gravação.
    f"{settings.api_prefix}/subscription/",
)


# Encerrar um acesso protege alguém e nunca pode depender do plano da clínica.
ENDS_ACCESS = tuple(
    f"{settings.api_prefix}/portal-admin/{what}/" for what in ("links", "invitations", "shares")
)


def _check_organization(user: UserModel, request: Request) -> None:
    access = access_to(user.institution)
    if access is Access.CLOSED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "organization_closed", "message": "Esta organização foi encerrada."},
        )
    if (
        access is Access.READ_ONLY
        and request.method not in {"GET", "HEAD", "OPTIONS"}
        and not request.url.path.startswith(WRITABLE_WHEN_READ_ONLY)
        and not (request.method == "DELETE" and request.url.path.startswith(ENDS_ACCESS))
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "organization_read_only",
                "message": "A organização está em modo de leitura. Nada pode ser alterado.",
            },
        )


def get_current_user(
    request: Request,
    credentials: BearerToken,
    db: DbSession,
    session_cookie: Annotated[str | None, Cookie(alias="prescripta_session")] = None,
) -> UserModel:
    token = credentials.credentials if credentials is not None else session_cookie
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais ausentes.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(token)
        user_id = int(payload.get("sub", "0"))
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    if SessionRevocationService(db).is_revoked(str(payload["jti"])):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessão encerrada.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # O token é assinado: a sessão pode ler este vínculo antes de saber a organização.
    declare(db, user_id=user_id)
    user = UserRepository(db).get(user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if (payload.get("sv", 1), payload.get("iv", 1)) != (
        user.session_version,
        user.identity.session_version,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessão encerrada.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuário inativo.",
        )
    db.info["current_user"] = user
    declare(
        db,
        institution_id=user.institution_id,
        user_id=None,
        platform="on" if operates_platform(user.institution_id) else None,
    )
    _check_organization(user, request)
    return user


CurrentUser = Annotated[UserModel, Depends(get_current_user)]


def require_capabilities(
    *required_capabilities: Capability | str,
) -> Callable[[CurrentUser], UserModel]:
    required = {
        capability.value if isinstance(capability, Capability) else capability
        for capability in required_capabilities
    }

    def dependency(current_user: CurrentUser) -> UserModel:
        available = set(current_user.capabilities or [])
        if not required.issubset(available):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Capacidade profissional ou institucional ausente.",
            )
        return current_user

    return dependency


def require_module(module: Module) -> Callable[[CurrentUser], None]:
    """O plano da organização inclui isto? Não substitui a checagem de capacidade da pessoa."""

    def dependency(current_user: CurrentUser) -> None:
        if module not in modules_of(current_user.institution):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "module_disabled",
                    "message": "Este módulo não está ativo na organização.",
                    "module": module.value,
                },
            )

    return dependency


def require_operator(
    *required_capabilities: Capability,
) -> Callable[[CurrentUser], UserModel]:
    """Para o que vale para a instalação inteira: só a organização operadora altera (ADR 022)."""

    check = require_capabilities(*required_capabilities)

    def dependency(current_user: CurrentUser) -> UserModel:
        user = check(current_user)
        if not operates_platform(user.institution_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "operator_only",
                    "message": "Só a organização que opera a instalação altera este conteúdo.",
                },
            )
        return user

    return dependency


def require_any_capability(
    *accepted_capabilities: Capability | str,
) -> Callable[[CurrentUser], UserModel]:
    accepted = {
        capability.value if isinstance(capability, Capability) else capability
        for capability in accepted_capabilities
    }

    def dependency(current_user: CurrentUser) -> UserModel:
        if not accepted.intersection(set(current_user.capabilities or [])):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Capacidade profissional ou institucional ausente.",
            )
        return current_user

    return dependency
