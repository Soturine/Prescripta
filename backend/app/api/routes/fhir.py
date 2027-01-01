"""FHIR R4 para outro sistema: ler o que a pessoa da conexão pode ler e enviar para revisão."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.connection_auth import Caller, connection_with
from app.database.connection_models import ApiConnectionModel
from app.database.models import PatientModel
from app.database.session import DbSession
from app.domain.connection import ConnectionScope
from app.domain.organization import Module
from app.integrations.adapters.fhir.fhir_bundle_importer import FhirBundleImporter
from app.integrations.adapters.fhir.fhir_exporter import (
    FHIR_JSON,
    Resource,
    capability_statement,
    list_notice,
    list_resources,
    outcome,
    patient_resource,
    searchset,
)
from app.integrations.services.integration_service import IntegrationService
from app.services.audit_service import AuditService
from app.services.canonical_json import canonical_sha256
from app.services.object_authorization import ObjectAuthorizationService

ISSUES = {400: "invalid", 401: "login", 403: "forbidden", 404: "not-found", 409: "conflict"}


class FhirResponse(JSONResponse):
    media_type = FHIR_JSON


def _refusal(code: int, text: str, headers: Any = None) -> FhirResponse:
    issue = ISSUES.get(code, "processing")
    return FhirResponse(outcome("error", issue, text), status_code=code, headers=headers)


class FhirRoute(APIRoute):
    """Neste endereço, recusa também é FHIR: `OperationOutcome` em vez do formato da API."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Any]]:
        handler = super().get_route_handler()

        async def answered(request: Request) -> Any:
            try:
                return await handler(request)
            except HTTPException as exc:
                detail = exc.detail
                text = detail["message"] if isinstance(detail, dict) else str(detail)
                return _refusal(exc.status_code, text, exc.headers)
            except RequestValidationError as exc:
                fields = {str(error["loc"][-1]) for error in exc.errors()}
                return _refusal(400, f"Parâmetro inválido: {', '.join(sorted(fields))}.")

        return answered


router = APIRouter(
    prefix="/fhir/r4", tags=["fhir"], route_class=FhirRoute, default_response_class=FhirResponse
)


def _reads(scope: ConnectionScope) -> Any:
    return Depends(connection_with(scope, Module.RECORDS))


Count = Annotated[int, Query(alias="_count", ge=1, le=100)]
PatientReference = Annotated[
    str, Query(alias="patient", pattern=r"^(Patient/)?[0-9]{1,9}$", description="Patient/12 ou 12")
]


def _base(request: Request) -> str:
    # O endereço público vem da configuração; o cabeçalho Host quem escreve é o cliente.
    root = settings.public_url.rstrip("/") or str(request.base_url).rstrip("/")
    return f"{root}{settings.api_prefix}/fhir/r4"


def _reachable(caller: Caller, db: Session) -> Any:
    return select(PatientModel).where(
        ObjectAuthorizationService(db).patient_scope(caller.user, emergency=False)
    )


def _patient(caller: Caller, db: Session, patient_id: int) -> PatientModel:
    patient = db.scalar(_reachable(caller, db).where(PatientModel.id == patient_id))
    if patient is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Paciente não encontrado nesta conexão.")
    return patient


def _disclosed(caller: Caller, db: Session, kind: str, patients: list[int]) -> None:
    """Toda leitura sai na trilha, com a conexão e os pacientes que saíram."""

    AuditService(db).record_action(
        user=caller.user,
        action="connection.read",
        resource_type="api_connection",
        resource_id=str(caller.connection_id),
        details={"kind": kind, "patient_ids": patients},
    )


@router.get("/metadata")
def read_metadata(request: Request) -> Resource:
    return capability_statement(_base(request))


@router.get("/Patient")
def search_patients(
    request: Request,
    db: DbSession,
    caller: Annotated[Caller, _reads(ConnectionScope.PATIENT)],
    count: Count = 20,
    after: Annotated[int, Query(ge=0, description="Vem pronto no link `next`.")] = 0,
    patient_id: Annotated[int | None, Query(alias="_id", ge=1)] = None,
) -> Resource:
    statement = _reachable(caller, db).where(PatientModel.id > after).order_by(PatientModel.id)
    if patient_id is not None:
        statement = statement.where(PatientModel.id == patient_id)
    found = list(db.scalars(statement.limit(count + 1)))
    page = found[:count]
    base = _base(request)
    only = f"&_id={patient_id}" if patient_id is not None else ""
    links = {"self": f"{base}/Patient?_count={count}&after={after}{only}"}
    if len(found) > count:
        links["next"] = f"{base}/Patient?_count={count}&after={page[-1].id}{only}"
    _disclosed(caller, db, "Patient", [item.id for item in page])
    return searchset(base, [patient_resource(item) for item in page], links=links)


@router.get("/Patient/{patient_id}")
def read_patient(
    patient_id: int, db: DbSession, caller: Annotated[Caller, _reads(ConnectionScope.PATIENT)]
) -> Resource:
    patient = _patient(caller, db, patient_id)
    _disclosed(caller, db, "Patient", [patient.id])
    return patient_resource(patient)


def _list(kind: str, reference: str, request: Request, db: Session, caller: Caller) -> Resource:
    patient = _patient(caller, db, int(reference.removeprefix("Patient/")))
    _disclosed(caller, db, kind, [patient.id])
    base = _base(request)
    items = list_resources(kind, patient)
    return searchset(
        base,
        items,
        links={"self": f"{base}/{kind}?patient=Patient/{patient.id}"},
        total=len(items),
        notice=list_notice(kind, patient),
    )


@router.get("/AllergyIntolerance")
def search_allergies(
    request: Request,
    db: DbSession,
    caller: Annotated[Caller, _reads(ConnectionScope.ALLERGY)],
    patient: PatientReference,
) -> Resource:
    return _list("AllergyIntolerance", patient, request, db, caller)


@router.get("/Condition")
def search_conditions(
    request: Request,
    db: DbSession,
    caller: Annotated[Caller, _reads(ConnectionScope.CONDITION)],
    patient: PatientReference,
) -> Resource:
    return _list("Condition", patient, request, db, caller)


@router.get("/MedicationStatement")
def search_medications(
    request: Request,
    db: DbSession,
    caller: Annotated[Caller, _reads(ConnectionScope.MEDICATION)],
    patient: PatientReference,
) -> Resource:
    return _list("MedicationStatement", patient, request, db, caller)


@router.post("/Bundle", status_code=status.HTTP_202_ACCEPTED)
def send_bundle(
    bundle: Annotated[Resource, Body()],
    db: DbSession,
    caller: Annotated[Caller, _reads(ConnectionScope.IMPORT)],
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=120)],
    patient: Annotated[
        str | None,
        Query(pattern=r"^(Patient/)?[0-9]{1,9}$", description="Paciente daqui, quando já se sabe."),
    ] = None,
) -> Resource:
    """Nada entra no prontuário por aqui: fica esperando uma pessoa revisar item a item."""

    connection = db.get(ApiConnectionModel, caller.connection_id)
    target = _patient(caller, db, int(patient.removeprefix("Patient/"))).id if patient else None
    try:
        batch = IntegrationService(db).create_import_batch(
            source_system=connection.name,
            source_type="fhir_bundle",
            records=FhirBundleImporter().import_bundle(bundle),
            user=caller.user,
            patient_id=target,
            consent_confirmed=True,
            authorized_by=f"Conexão {connection.id}, aprovada pela administração",
            purpose=connection.purpose,
            idempotency_key=f"connection:{connection.id}:{key}",
            source_hash=canonical_sha256([bundle, target]),
        )
    except ValueError as exc:
        conflict = str(exc).startswith("Idempotency")
        raise HTTPException(409 if conflict else 400, str(exc)) from exc
    return outcome("information", "informational", f"Recebido para revisão: lote {batch.id}.")
