import gc
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from hmac import compare_digest
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.pagination import TOTAL_HEADER
from app.api.routes import (
    access,
    ai_tasks,
    audit,
    auth,
    billing,
    calendar,
    cds,
    cds_hooks,
    clinic,
    clinical_protocols,
    clinical_records,
    connections,
    dashboard,
    data_quality,
    evidence,
    exports,
    fhir,
    finance,
    integrations,
    medication_catalog,
    medications,
    messages,
    omop,
    organization,
    patients,
    pharmacy,
    platform,
    portal,
    prescriptions,
    protocols,
    reports,
    research,
    research_agents,
    stock,
    terminology,
    users,
)
from app.api.routes import (
    settings as settings_routes,
)
from app.core.auth import require_capabilities, require_module
from app.core.config import is_local_environment, settings, validate_runtime_settings
from app.core.observability import (
    ReadableErrorMiddleware,
    SafeObservabilityMiddleware,
    metrics_snapshot,
    prometheus_text,
    show_own_log,
)
from app.core.version import APP_VERSION
from app.database.models import UserModel
from app.database.seed import seed_demo_data
from app.database.session import (
    DbSession,
    SessionLocal,
    current_revision,
    engine,
    expected_revision,
    init_db,
)
from app.database.tenancy import bypasses_row_security
from app.domain.billing import BillingError
from app.domain.connection import ConnectionProblem
from app.domain.finance import FinanceError
from app.domain.organization import Module, OrganizationError
from app.domain.portal import PortalError
from app.domain.stock import StockError
from app.domain.user import Capability
from app.integrations.services.smart_launch import SmartProblem
from app.services.ai_settings import AIConfigurationError, AISettingsService
from app.services.billing_providers import ProviderUnavailable
from app.services.clinical_record_service import RecordError
from app.services.clinical_snapshot import SnapshotIntegrityError
from app.services.identity_provider import ProviderProblem

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    validate_runtime_settings(settings)
    show_own_log()
    init_db()
    with engine.connect() as connection:
        if bypasses_row_security(connection):
            logger.warning(
                "O banco conecta como dono das tabelas: as políticas por instituição não valem. "
                "Use o usuário criado por `python -m app.cli.database`."
            )
    if settings.auto_seed:
        db = SessionLocal()
        try:
            seed_demo_data(db, settings.demo_locale)
        finally:
            db.close()
    # O que foi carregado até aqui dura o processo inteiro: percorrê-lo a cada limpeza de memória
    # custava pausas de até 0,2 s no meio de um pedido.
    if not gc.get_freeze_count():
        gc.collect()
        gc.freeze()
    yield


app = FastAPI(
    title=settings.app_name,
    version=APP_VERSION,
    description=(
        "API educacional para apoio à prescrição segura com regras determinísticas, "
        "fontes rastreáveis, revisão humana e IA explicativa configurável."
    ),
    lifespan=lifespan,
)

# A última registrada fica por fora: o erro precisa sair por dentro do CORS.
app.add_middleware(ReadableErrorMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[TOTAL_HEADER],
)
app.add_middleware(SafeObservabilityMiddleware)


@app.exception_handler(SnapshotIntegrityError)
def snapshot_integrity_failed(_request: Request, exc: SnapshotIntegrityError) -> JSONResponse:
    detail = {"code": "snapshot_integrity_failed", "message": str(exc)}
    return JSONResponse({"detail": detail}, status_code=status.HTTP_409_CONFLICT)


_ORGANIZATION_ERRORS = {
    "organization_not_found": status.HTTP_404_NOT_FOUND,
    "invitation_not_found": status.HTTP_404_NOT_FOUND,
    "invitation_invalid": status.HTTP_404_NOT_FOUND,
    "wrong_password": status.HTTP_403_FORBIDDEN,
    "mfa_invalid": status.HTTP_403_FORBIDDEN,
    "mfa_required": status.HTTP_403_FORBIDDEN,
    "reset_invalid": status.HTTP_404_NOT_FOUND,
    "same_password": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "unknown_plan": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "unknown_module": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "unknown_limit": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "invalid_profile": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "invalid_limit": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "module_dependency": status.HTTP_422_UNPROCESSABLE_CONTENT,
}


@app.exception_handler(OrganizationError)
def organization_rule(_request: Request, exc: OrganizationError) -> JSONResponse:
    return JSONResponse(
        {"detail": {"code": exc.code, "message": str(exc)}},
        status_code=_ORGANIZATION_ERRORS.get(exc.code, status.HTTP_409_CONFLICT),
    )


_RECORD_ERRORS = {
    "record_not_found": status.HTTP_404_NOT_FOUND,
    "patient_not_found": status.HTTP_404_NOT_FOUND,
    "encounter_not_found": status.HTTP_404_NOT_FOUND,
    "template_not_found": status.HTTP_404_NOT_FOUND,
    "member_not_found": status.HTTP_404_NOT_FOUND,
    "only_the_author_corrects": status.HTTP_403_FORBIDDEN,
    "custody_forbidden": status.HTTP_403_FORBIDDEN,
    "form_incomplete": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "form_invalid": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "unknown_field": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "unknown_document": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "invalid_keeper": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "restricted_is_psychology": status.HTTP_422_UNPROCESSABLE_CONTENT,
}


@app.exception_handler(RecordError)
def record_rule(_request: Request, exc: RecordError) -> JSONResponse:
    detail: dict[str, object] = {"code": exc.code, "message": str(exc)}
    if exc.fields:
        detail["fields"] = exc.fields
    return JSONResponse(
        {"detail": detail}, status_code=_RECORD_ERRORS.get(exc.code, status.HTTP_409_CONFLICT)
    )


_PORTAL_ERRORS = {
    "not_found": status.HTTP_404_NOT_FOUND,
    "patient_not_found": status.HTTP_404_NOT_FOUND,
    "access_not_found": status.HTTP_404_NOT_FOUND,
    "invitation_invalid": status.HTTP_404_NOT_FOUND,
    "wrong_password": status.HTTP_403_FORBIDDEN,
    "birth_date_mismatch": status.HTTP_403_FORBIDDEN,
    "birth_date_required": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "same_password": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "self_has_no_limits": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "basis_required": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "scope_required": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "end_required": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "end_in_the_past": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "unknown_person": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "reset_invalid": status.HTTP_404_NOT_FOUND,
    "notice_is_required": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "restricted_never_leaves": status.HTTP_403_FORBIDDEN,
    "channel_off": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "download_expired": status.HTTP_410_GONE,
    "file_size": status.HTTP_413_CONTENT_TOO_LARGE,
    **dict.fromkeys(
        ("file_encoding", "file_type", "file_encrypted", "file_active_content", "file_malformed",
         "file_timeout"),
        status.HTTP_422_UNPROCESSABLE_CONTENT,
    ),
}


@app.exception_handler(PortalError)
def portal_rule(_request: Request, exc: PortalError) -> JSONResponse:
    return JSONResponse(
        {"detail": {"code": exc.code, "message": str(exc)}},
        status_code=_PORTAL_ERRORS.get(exc.code, status.HTTP_409_CONFLICT),
    )


_FINANCE_ERRORS = {
    **dict.fromkeys(
        ("not_found", "patient_not_found", "service_not_found", "appointment_not_found",
         "practitioner_not_found"),
        status.HTTP_404_NOT_FOUND,
    ),
    "price_change_forbidden": status.HTTP_403_FORBIDDEN,
    **dict.fromkeys(
        ("invalid_amount", "invalid_quantity", "invalid_percent", "invalid_period",
         "discount_above_total", "card_data", "due_before_issue", "payer_required",
         "line_incomplete", "line_differs", "another_patient", "reason_required", "future_date",
         "before_original", "already_expired", "statement_format", "statement_columns",
         "statement_date", "statement_amount", "statement_side", "too_many", "day_not_over"),
        status.HTTP_422_UNPROCESSABLE_CONTENT,
    ),
}  # fmt: skip


@app.exception_handler(FinanceError)
def finance_rule(_request: Request, exc: FinanceError) -> JSONResponse:
    where = {"line": exc.line} if exc.line else {}
    return JSONResponse(
        {"detail": {"code": exc.code, "message": str(exc), **where}},
        status_code=_FINANCE_ERRORS.get(exc.code, status.HTTP_409_CONFLICT),
    )


_BILLING_ERRORS = {
    "price_not_found": status.HTTP_404_NOT_FOUND,
    "checkout_not_found": status.HTTP_404_NOT_FOUND,
    "subscription_not_found": status.HTTP_404_NOT_FOUND,
    "payment_declined": status.HTTP_402_PAYMENT_REQUIRED,
    "notice_format": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "unknown_plan": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "another_currency": status.HTTP_422_UNPROCESSABLE_CONTENT,
}


@app.exception_handler(BillingError)
def billing_rule(_request: Request, exc: BillingError) -> JSONResponse:
    return JSONResponse(
        {"detail": {"code": exc.code, "message": str(exc)}},
        status_code=_BILLING_ERRORS.get(exc.code, status.HTTP_409_CONFLICT),
    )


@app.exception_handler(ProviderUnavailable)
def provider_unavailable(_request: Request, _exc: ProviderUnavailable) -> JSONResponse:
    message = "O fornecedor de cobrança não respondeu. Tente de novo em alguns minutos."
    return JSONResponse(
        {"detail": {"code": "provider_unavailable", "message": message}},
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    )


_STOCK_ERRORS = {
    "not_found": status.HTTP_404_NOT_FOUND,
    "already_expired": status.HTTP_422_UNPROCESSABLE_CONTENT,
}


@app.exception_handler(StockError)
def stock_rule(_request: Request, exc: StockError) -> JSONResponse:
    return JSONResponse(
        {"detail": {"code": exc.code, "message": str(exc)}},
        status_code=_STOCK_ERRORS.get(exc.code, status.HTTP_409_CONFLICT),
    )


_CONNECTION_ERRORS = {
    "not_found": status.HTTP_404_NOT_FOUND,
    "scope_above_person": status.HTTP_403_FORBIDDEN,
    "address_invalid": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "address_not_allowed": status.HTTP_422_UNPROCESSABLE_CONTENT,
}


@app.exception_handler(ConnectionProblem)
def connection_rule(_request: Request, exc: ConnectionProblem) -> JSONResponse:
    return JSONResponse(
        {"detail": {"code": exc.code, "message": str(exc)}},
        status_code=_CONNECTION_ERRORS.get(exc.code, status.HTTP_409_CONFLICT),
    )


_PROVIDER_ERRORS = {
    "provider_off": status.HTTP_404_NOT_FOUND,
    "provider_refused": status.HTTP_502_BAD_GATEWAY,
    "login_not_linked": status.HTTP_403_FORBIDDEN,
}
_SMART_ERRORS = {
    "issuer_unknown": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "server_refused": status.HTTP_502_BAD_GATEWAY,
}


@app.exception_handler(ProviderProblem)
def provider_rule(_request: Request, exc: ProviderProblem) -> JSONResponse:
    return JSONResponse(
        {"detail": {"code": exc.code, "message": str(exc)}},
        status_code=_PROVIDER_ERRORS.get(exc.code, status.HTTP_409_CONFLICT),
    )


@app.exception_handler(SmartProblem)
def smart_rule(_request: Request, exc: SmartProblem) -> JSONResponse:
    return JSONResponse(
        {"detail": {"code": exc.code, "message": str(exc)}},
        status_code=_SMART_ERRORS.get(exc.code, status.HTTP_409_CONFLICT),
    )


# Módulo de cada grupo de rotas. Sem módulo, a rota faz parte do núcleo e não se desliga.
_ROUTERS: tuple[tuple[APIRouter, Module | None], ...] = (
    (auth.router, None),
    (access.router, Module.RECORDS),
    (patients.router, Module.RECORDS),
    (clinical_records.router, Module.RECORDS),
    (medications.router, Module.MEDICATION_SAFETY),
    (medication_catalog.router, Module.MEDICATION_SAFETY),
    (prescriptions.router, Module.MEDICATION_SAFETY),
    (protocols.router, Module.MEDICATION_SAFETY),
    (clinical_protocols.router, Module.MEDICATION_SAFETY),
    (pharmacy.router, Module.PHARMACY),
    (evidence.router, Module.EVIDENCE),
    (research.router, Module.RESEARCH),
    (research_agents.router, Module.RESEARCH),
    (terminology.router, Module.RESEARCH),
    (omop.router, Module.RESEARCH),
    (data_quality.router, Module.RESEARCH),
    (ai_tasks.router, Module.AI),
    (cds.router, Module.MEDICATION_SAFETY),
    (dashboard.router, None),
    (audit.router, None),
    (reports.router, Module.RECORDS),
    (exports.router, Module.RECORDS),
    (users.router, None),
    (integrations.router, Module.RECORDS),
    (connections.router, None),
    # Outro sistema não tem sessão: cada rota confere a conexão, o escopo e o módulo.
    (fhir.router, None),
    (cds_hooks.router, None),
    (clinic.router, Module.SCHEDULING),
    (clinic.public_router, None),
    (calendar.router, None),
    (portal.router, Module.PORTAL),
    (finance.router, Module.FINANCE),
    (stock.router, Module.STOCK),
    (messages.router, None),
    # Quem entra aqui não é usuário da clínica: a própria sessão confere o módulo.
    (portal.self_router, None),
    (settings_routes.router, None),
    (organization.router, None),
    (platform.router, None),
    # Contratar não depende do que já foi contratado.
    (billing.router, None),
    (billing.webhook_router, None),
    (billing.platform_router, None),
)
for router, module in _ROUTERS:
    app.include_router(
        router,
        prefix=settings.api_prefix,
        dependencies=[Depends(require_module(module))] if module else [],
    )


@app.get("/health", tags=["health"])
@app.get(f"{settings.api_prefix}/health", tags=["health"])
def health() -> dict[str, object]:
    return {"status": "ok"}


@app.get("/ready", tags=["health"], responses={503: {"description": "Banco ou schema"}})
@app.get(f"{settings.api_prefix}/ready", tags=["health"], responses={503: {}})
def ready(response: Response) -> dict[str, str]:
    """Pode receber tráfego? Sem autenticação e sem detalhes: só responde sim ou não."""

    usable = _usable()
    if not usable:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ready" if usable else "unavailable"}


def _usable() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            revision = current_revision(connection)
        # Banco local criado pelos modelos não tem revisão registrada.
        unversioned = revision is None and is_local_environment(settings.environment)
        return unversioned or revision == expected_revision()
    except SQLAlchemyError:
        return False


@app.get("/metrics", include_in_schema=False)
def metrics_for_monitoring(request: Request) -> PlainTextResponse:
    """Para o Prometheus, por dentro da rede. Fica fora de `/api`, que é o que o proxy publica."""

    given = request.headers.get("authorization", "").removeprefix("Bearer ")
    expected = settings.metrics_token
    if not expected or not compare_digest(given.encode(), expected.encode()):
        # Sem a chave, este endereço não existe.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    return PlainTextResponse(
        prometheus_text(ready=_usable()), media_type="text/plain; version=0.0.4"
    )


@app.get(f"{settings.api_prefix}/metrics", tags=["health"])
def metrics(
    _current_user: Annotated[
        UserModel, Depends(require_capabilities(Capability.SYSTEM_HEALTH_VIEW))
    ],
) -> dict[str, object]:
    return metrics_snapshot()


@app.get(f"{settings.api_prefix}/readiness", tags=["health"])
def readiness(
    db: DbSession,
    _current_user: Annotated[
        UserModel, Depends(require_capabilities(Capability.SYSTEM_HEALTH_VIEW))
    ],
) -> dict[str, object]:
    database_status = "ok"
    ai_provider = settings.ai_provider
    external_ai_enabled = settings.ai_enable_external_calls
    row_security = "unavailable"
    try:
        row_security = {None: "unavailable", True: "bypassed", False: "active"}[
            bypasses_row_security(db.connection())
        ]
        ai_settings = AISettingsService(db).current()
        ai_provider = ai_settings.provider
        external_ai_enabled = ai_settings.enable_external_calls
    except AIConfigurationError:
        database_status = "ok"
    except Exception:  # pragma: no cover - defensive readiness path
        database_status = "error"
    return {
        "status": "ready" if database_status == "ok" else "degraded",
        "app": settings.app_name,
        "version": APP_VERSION,
        "environment": settings.environment,
        "database": database_status,
        "row_security": row_security,
        "ai_provider": ai_provider,
        "external_ai_enabled": external_ai_enabled,
    }
