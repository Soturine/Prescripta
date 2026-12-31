from __future__ import annotations

from datetime import datetime
from pathlib import PurePath
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from app.services import scanned_pages


class PatientClinicalDocumentCreate(BaseModel):
    document_type: str = Field(default="clinical_note", max_length=80)
    title: str = Field(min_length=2, max_length=180)
    summary: str | None = None
    source_type: str = Field(default="manual_text", max_length=80)
    source_system: str | None = Field(default=None, max_length=120)
    document_date: datetime | None = None
    raw_text: str = Field(default="", max_length=20000)
    structured_payload: dict[str, Any] = Field(default_factory=dict)
    storage_path: str | None = Field(default=None, max_length=500)

    @field_validator("storage_path")
    @classmethod
    def validate_demo_storage_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        path = PurePath(value)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("Caminho de documento inválido.")
        if path.suffix.lower() not in {".pdf", ".png", ".jpg", ".jpeg", ".txt"}:
            raise ValueError("Extensão de documento não permitida.")
        return value


class PatientClinicalDocumentUpload(BaseModel):
    """Arquivo em base64 para manter título e conteúdo no corpo, fora de URL e log de acesso."""

    document_type: str = Field(default="clinical_note", max_length=80)
    title: str = Field(min_length=2, max_length=180)
    source_system: str | None = Field(default=None, max_length=120)
    document_date: datetime | None = None
    content_base64: str = Field(min_length=8, max_length=14_000_000)


class PatientDocumentFileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    media_type: str
    byte_size: int
    sha256: str
    pages_total: int
    page_manifest: list[dict[str, Any]]


class ScansRead(BaseModel):
    """Páginas digitalizadas à espera de leitura e se este servidor consegue lê-las."""

    pending: list[int]
    available: bool


class PatientClinicalDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    document_type: str
    title: str
    summary: str
    source_type: str
    source_system: str | None
    document_date: datetime | None
    uploaded_at: datetime
    uploaded_by: int | None
    raw_text: str
    structured_payload: dict[str, Any]
    extracted_entities: dict[str, Any]
    confidence: float
    validation_status: str
    review_status: str
    reviewed_by: int | None
    reviewed_at: datetime | None
    file_hash: str | None
    storage_path: str | None
    file: PatientDocumentFileRead | None = None

    @computed_field
    @property
    def scans(self) -> ScansRead:
        manifest = self.file.page_manifest if self.file else []
        return ScansRead(
            pending=[page["number"] for page in manifest if page["status"] == "needs_ocr"],
            available=scanned_pages.available(),
        )


class PatientDocumentExtractionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    document_id: int
    provider: str
    model: str | None
    extracted_entities: dict[str, Any]
    accepted_entities: dict[str, Any] | None = Field(
        default=None, description="Null antes da revisão; objeto vazio quando nada foi aceito."
    )
    rejected_entities: dict[str, Any] = Field(
        default_factory=dict, description="Itens propostos e não aceitos na revisão."
    )
    review_justification: str | None = None
    candidates: list[dict[str, Any]] | None = Field(
        default=None,
        description="Trecho, página e asserção de cada menção; inclui as negadas, não propostas.",
    )
    coverage: dict[str, Any] | None = Field(
        default=None, description="O que foi lido e o que ficou de fora da extração."
    )
    confidence: float
    validation_status: str
    review_status: str
    reviewed_by: int | None
    reviewed_at: datetime | None
    created_at: datetime


class PatientDocumentReviewRequest(BaseModel):
    decision: Literal["accept", "reject"]
    accepted_entities: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Obrigatório em `accept`: subconjunto explícito da proposta. Vazio significa que "
            "nenhum item foi aceito; ausência é erro, nunca aceite automático."
        ),
    )
    justification: str | None = Field(default=None, max_length=1000)


class PatientKnowledgeBundleRead(BaseModel):
    patient_id: int
    patient_reference: str
    generated_at: datetime
    send_identifiable_data: bool = False
    structured_profile: dict[str, Any]
    documents: list[dict[str, Any]] = Field(default_factory=list)
    reviewed_documents: list[dict[str, Any]] = Field(default_factory=list)
    reviewed_entities: dict[str, Any] = Field(default_factory=dict)
    reviewed_extractions: list[dict[str, Any]] = Field(default_factory=list)
    medication_history: list[dict[str, Any]] = Field(default_factory=list)
    timeline: list[dict[str, Any]] = Field(default_factory=list)
    imported_context: list[dict[str, Any]] = Field(default_factory=list)
    imports: list[dict[str, Any]] = Field(default_factory=list)
    protocol_context: list[dict[str, Any]] = Field(default_factory=list)
    protocol_runs: list[dict[str, Any]] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    educational_notice: str = (
        "Bundle minimizado para apoio explicativo; não substitui revisão humana."
    )
