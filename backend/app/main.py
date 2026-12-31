import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.pagination import TOTAL_HEADER
from app.api.routes import (
    access,
    ai_tasks,
    audit,
    auth,
    cds,
    clinic,
    clinical_protocols,
    dashboard,
    data_quality,
    evidence,
    exports,
    integrations,
    medication_catalog,
    medications,
    omop,
    patients,
    pharmacy,
    prescriptions,
    protocols,
    reports,
    research,
    research_agents,
    terminology,
    users,
)
from app.api.routes import (
    settings as settings_routes,
)
from app.core.auth import require_capabilities
from app.core.config import is_local_environment, settings, validate_runtime_settings
from app.core.observability import SafeObservabilityMiddleware, metrics_snapshot
from app.core.version import APP_VERSION
from app.database.models import UserModel
from app.database.seed import seed_demo_data
from app.database.session import (
    SessionLocal,
    current_revision,
    engine,
    expected_revision,
    get_db,
    init_db,
)
from app.database.tenancy import bypasses_row_security
from app.domain.user import Capability
from app.services.ai_settings import AIConfigurationError, AISettingsService
from app.services.clinical_snapshot import SnapshotIntegrityError

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    validate_runtime_settings(settings)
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
            seed_demo_data(db)
        finally:
            db.close()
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


app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(access.router, prefix=settings.api_prefix)
app.include_router(patients.router, prefix=settings.api_prefix)
app.include_router(medications.router, prefix=settings.api_prefix)
app.include_router(medication_catalog.router, prefix=settings.api_prefix)
app.include_router(prescriptions.router, prefix=settings.api_prefix)
app.include_router(protocols.router, prefix=settings.api_prefix)
app.include_router(clinical_protocols.router, prefix=settings.api_prefix)
app.include_router(pharmacy.router, prefix=settings.api_prefix)
app.include_router(evidence.router, prefix=settings.api_prefix)
app.include_router(research.router, prefix=settings.api_prefix)
app.include_router(research_agents.router, prefix=settings.api_prefix)
app.include_router(terminology.router, prefix=settings.api_prefix)
app.include_router(omop.router, prefix=settings.api_prefix)
app.include_router(data_quality.router, prefix=settings.api_prefix)
app.include_router(ai_tasks.router, prefix=settings.api_prefix)
app.include_router(cds.router, prefix=settings.api_prefix)
app.include_router(dashboard.router, prefix=settings.api_prefix)
app.include_router(audit.router, prefix=settings.api_prefix)
app.include_router(reports.router, prefix=settings.api_prefix)
app.include_router(exports.router, prefix=settings.api_prefix)
app.include_router(users.router, prefix=settings.api_prefix)
app.include_router(integrations.router, prefix=settings.api_prefix)
app.include_router(clinic.router, prefix=settings.api_prefix)
app.include_router(clinic.public_router, prefix=settings.api_prefix)
app.include_router(settings_routes.router, prefix=settings.api_prefix)


@app.get("/health", tags=["health"])
@app.get(f"{settings.api_prefix}/health", tags=["health"])
def health() -> dict[str, object]:
    return {"status": "ok"}


@app.get("/ready", tags=["health"], responses={503: {"description": "Banco ou schema"}})
@app.get(f"{settings.api_prefix}/ready", tags=["health"], responses={503: {}})
def ready(response: Response) -> dict[str, str]:
    """Pode receber tráfego? Sem autenticação e sem detalhes: só responde sim ou não."""

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            revision = current_revision(connection)
        # Banco local criado pelos modelos não tem revisão registrada.
        unversioned = revision is None and is_local_environment(settings.environment)
        usable = unversioned or revision == expected_revision()
    except SQLAlchemyError:
        usable = False
    if not usable:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ready" if usable else "unavailable"}


@app.get(f"{settings.api_prefix}/metrics", tags=["health"])
def metrics(
    _current_user: Annotated[
        UserModel, Depends(require_capabilities(Capability.SYSTEM_HEALTH_VIEW))
    ],
) -> dict[str, object]:
    return metrics_snapshot()


@app.get(f"{settings.api_prefix}/readiness", tags=["health"])
def readiness(
    db: Annotated[Session, Depends(get_db)],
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
