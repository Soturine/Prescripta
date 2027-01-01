"""Prontuário por profissão. As regras ficam em `ClinicalRecordService`."""

from collections.abc import Callable
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi import status as http

from app.core.auth import require_any_capability, require_capabilities
from app.database.models import UserModel
from app.database.record_models import RecordTemplateModel
from app.database.session import DbSession
from app.domain.user import Capability
from app.schemas.clinical_record_schema import (
    AddendumCreate,
    CustodyRead,
    CustodyTransfer,
    CustodyTransferred,
    OwnRecordRead,
    PackExport,
    RecordCreate,
    RecordDraft,
    RecordRead,
    RecordSign,
    RecordSummary,
    RetentionUpdate,
    StarterRead,
    TemplateCreate,
    TemplateDraft,
    TemplateFromStarter,
    TemplatePack,
    TemplateRead,
)
from app.services.clinical_record_service import ClinicalRecordService
from app.services.record_starters import starters

router = APIRouter(tags=["clinical-records"])


def _service(dependency: Callable[..., UserModel]) -> Callable[..., ClinicalRecordService]:
    def build(
        db: DbSession, user: Annotated[UserModel, Depends(dependency)]
    ) -> ClinicalRecordService:
        return ClinicalRecordService(db, user)

    return build


def _with(*capabilities: Capability) -> Any:
    return Depends(_service(require_capabilities(*capabilities)))


def _with_any(*capabilities: Capability) -> Any:
    return Depends(_service(require_any_capability(*capabilities)))


Editor = Annotated[ClinicalRecordService, _with(Capability.RECORD_TEMPLATE_MANAGE)]
TemplateReader = Annotated[
    ClinicalRecordService,
    _with_any(Capability.RECORD_TEMPLATE_MANAGE, Capability.RECORD_READ, Capability.RECORD_WRITE),
]
Reader = Annotated[ClinicalRecordService, _with(Capability.RECORD_READ)]
Writer = Annotated[
    ClinicalRecordService, _with(Capability.RECORD_READ, Capability.RECORD_WRITE)
]
Manager = Annotated[ClinicalRecordService, _with(Capability.ORGANIZATION_MANAGE)]
Keeper = Annotated[
    ClinicalRecordService,
    _with_any(Capability.ORGANIZATION_MANAGE, Capability.RECORD_RESTRICTED),
]


@router.get("/record-templates", response_model=list[TemplateRead])
def list_templates(service: TemplateReader) -> list[RecordTemplateModel]:
    return service.templates()


@router.get("/record-templates/starters", response_model=list[StarterRead])
def list_starters(service: Editor) -> list[StarterRead]:
    return starters(service.user.institution.locale)


@router.post(
    "/record-templates", response_model=TemplateRead, status_code=http.HTTP_201_CREATED
)
def create_template(payload: TemplateCreate, service: Editor) -> RecordTemplateModel:
    return service.create_template(payload)


@router.post(
    "/record-templates/from-starter",
    response_model=TemplateRead,
    status_code=http.HTTP_201_CREATED,
)
def create_from_starter(payload: TemplateFromStarter, service: Editor) -> RecordTemplateModel:
    return service.create_from_starter(payload.starter)


@router.post(
    "/record-templates/packs",
    response_model=list[TemplateRead],
    status_code=http.HTTP_201_CREATED,
)
def add_template_pack(payload: TemplatePack, service: Editor) -> list[RecordTemplateModel]:
    return service.add_pack(payload)


@router.post("/record-templates/packs/export", response_model_exclude_defaults=True)
def export_template_pack(payload: PackExport, service: Editor) -> TemplatePack:
    return service.export_pack(payload)


@router.put("/record-templates/{template_id}/draft", response_model=TemplateRead)
def save_template_draft(
    template_id: int, payload: TemplateDraft, service: Editor
) -> RecordTemplateModel:
    return service.save_template_draft(template_id, payload.form, payload.based_on)


@router.post("/record-templates/{template_id}/publish", response_model=TemplateRead)
def publish_template(template_id: int, service: Editor) -> RecordTemplateModel:
    return service.publish_template(template_id)


@router.post("/record-templates/{template_id}/archive", response_model=TemplateRead)
def archive_template(template_id: int, service: Editor) -> RecordTemplateModel:
    return service.set_template_active(template_id, False)


@router.post("/record-templates/{template_id}/restore", response_model=TemplateRead)
def restore_template(template_id: int, service: Editor) -> RecordTemplateModel:
    return service.set_template_active(template_id, True)


@router.put("/record-templates/{template_id}/retention", response_model=TemplateRead)
def change_retention(
    template_id: int, payload: RetentionUpdate, service: Editor
) -> RecordTemplateModel:
    return service.set_retention(template_id, payload)


@router.get("/patients/{patient_id}/records", response_model=list[RecordSummary])
def list_records(patient_id: int, service: Reader) -> list[dict[str, Any]]:
    return [service.summary(record) for record in service.records(patient_id)]


@router.post(
    "/patients/{patient_id}/records",
    response_model=RecordRead,
    status_code=http.HTTP_201_CREATED,
)
def create_record(patient_id: int, payload: RecordCreate, service: Writer) -> dict[str, Any]:
    return service.detail(service.create(patient_id, payload))


@router.get("/records", response_model=list[OwnRecordRead])
def list_own_records(
    service: Reader,
    status: Literal["draft", "signed"] = "draft",
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[dict[str, Any]]:
    return service.own(status, offset)


@router.get("/records/custody", response_model=list[CustodyRead])
def read_custody(service: Manager) -> list[dict[str, Any]]:
    return service.custody()


@router.post("/records/custody/transfer", response_model=CustodyTransferred)
def transfer_custody(payload: CustodyTransfer, service: Keeper) -> dict[str, int]:
    return {"moved": service.transfer_custody(payload)}


@router.get("/records/{record_id}", response_model=RecordRead)
def read_record(record_id: int, service: Reader) -> dict[str, Any]:
    return service.detail(service.open(record_id))


@router.put("/records/{record_id}", response_model=RecordRead)
def save_record(record_id: int, payload: RecordDraft, service: Writer) -> dict[str, Any]:
    return service.detail(service.save(record_id, payload))


@router.post("/records/{record_id}/sign", response_model=RecordRead)
def sign_record(record_id: int, payload: RecordSign, service: Writer) -> dict[str, Any]:
    return service.detail(service.sign(record_id, payload.expected_version))


@router.delete("/records/{record_id}", status_code=http.HTTP_204_NO_CONTENT)
def discard_record(record_id: int, service: Writer) -> None:
    service.discard(record_id)


@router.post(
    "/records/{record_id}/addenda",
    response_model=RecordRead,
    status_code=http.HTTP_201_CREATED,
)
def add_to_record(record_id: int, payload: AddendumCreate, service: Writer) -> dict[str, Any]:
    return service.detail(service.add(record_id, payload))
