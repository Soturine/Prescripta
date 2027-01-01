"""Prontuário por profissão: modelo de formulário, registro, adendo e anexo."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.models import UserModel
from app.database.session import Base


def _now() -> datetime:
    return datetime.now(UTC)


class RecordTemplateModel(Base):
    __tablename__ = "record_templates"
    __table_args__ = (
        CheckConstraint(
            "record_class IN ('chart', 'restricted')", name="ck_record_template_class"
        ),
        Index(
            "uq_record_template_title", "institution_id", func.lower(text("title")), unique=True
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    profession: Mapped[str | None] = mapped_column(String(40), nullable=True)
    record_class: Mapped[str] = mapped_column(String(20), nullable=False)
    retention_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retention_basis: Mapped[str | None] = mapped_column(String(200), nullable=True)
    active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )

    versions: Mapped[list[RecordTemplateVersionModel]] = relationship(
        back_populates="template",
        order_by="RecordTemplateVersionModel.number",
        lazy="selectin",
    )

    def _last(self, status: str) -> RecordTemplateVersionModel | None:
        return next((item for item in reversed(self.versions) if item.status == status), None)

    @property
    def published(self) -> RecordTemplateVersionModel | None:
        return self._last("published")

    @property
    def draft(self) -> RecordTemplateVersionModel | None:
        return self._last("draft")


class RecordTemplateVersionModel(Base):
    """Publicada, não muda mais: o registro assinado é lido com a versão em que foi escrito."""

    __tablename__ = "record_template_versions"
    __table_args__ = (
        UniqueConstraint("template_id", "number"),
        CheckConstraint("status IN ('draft', 'published')", name="ck_record_template_version"),
        # Dois rascunhos ao mesmo tempo fariam uma edição esconder a outra.
        Index(
            "uq_record_template_draft",
            "template_id",
            unique=True,
            postgresql_where=text("status = 'draft'"),
            sqlite_where=text("status = 'draft'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("record_templates.id"), nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    form: Mapped[dict] = mapped_column(JSON, nullable=False)
    form_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    template: Mapped[RecordTemplateModel] = relationship(back_populates="versions")


class ClinicalRecordModel(Base):
    __tablename__ = "clinical_records"
    __table_args__ = (
        CheckConstraint("record_class IN ('chart', 'restricted')", name="ck_clinical_record_class"),
        CheckConstraint(
            "(status = 'signed') = (signed_at IS NOT NULL AND content_sha256 IS NOT NULL)",
            name="ck_clinical_record_signature",
        ),
        CheckConstraint(
            "status IN ('draft', 'signed', 'discarded')", name="ck_clinical_record_status"
        ),
        Index("ix_clinical_records_patient", "institution_id", "patient_id"),
        Index("ix_clinical_records_author", "author_user_id", "status", "updated_at", "id"),
        # Dois cliques em "Registrar" não abrem dois rascunhos do mesmo atendimento.
        Index(
            "uq_clinical_record_open_draft",
            "encounter_id",
            "template_id",
            "author_user_id",
            unique=True,
            postgresql_where=text("status = 'draft' AND encounter_id IS NOT NULL"),
            sqlite_where=text("status = 'draft' AND encounter_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False)
    encounter_id: Mapped[int | None] = mapped_column(
        ForeignKey("clinic_encounters.id"), nullable=True, index=True
    )
    template_id: Mapped[int] = mapped_column(ForeignKey("record_templates.id"), nullable=False)
    template_version_id: Mapped[int] = mapped_column(
        ForeignKey("record_template_versions.id"), nullable=False
    )
    record_class: Mapped[str] = mapped_column(String(20), nullable=False)
    author_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    # Quem responde pelo registro restrito. Muda por transferência; a autoria não muda.
    custodian_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )
    # Como a pessoa se identificava ao assinar; o cadastro dela pode mudar depois.
    author_name: Mapped[str] = mapped_column(String(160), nullable=False)
    author_profession: Mapped[str] = mapped_column(String(40), nullable=False)
    author_credential: Mapped[str | None] = mapped_column(String(160), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    answers: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    absences: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    content_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)

    template: Mapped[RecordTemplateModel] = relationship(lazy="joined")
    template_version: Mapped[RecordTemplateVersionModel] = relationship(lazy="joined")
    custodian: Mapped[UserModel] = relationship(foreign_keys=[custodian_user_id])
    addenda: Mapped[list[ClinicalRecordAddendumModel]] = relationship(
        order_by="ClinicalRecordAddendumModel.id", lazy="selectin"
    )
    attachments: Mapped[list[ClinicalRecordAttachmentModel]] = relationship(
        order_by="ClinicalRecordAttachmentModel.document_id",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class ClinicalRecordAddendumModel(Base):
    """Acréscimo ou correção. O texto original continua como foi assinado."""

    __tablename__ = "clinical_record_addenda"
    __table_args__ = (
        CheckConstraint("kind IN ('addendum', 'correction')", name="ck_clinical_record_addendum"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    record_id: Mapped[int] = mapped_column(
        ForeignKey("clinical_records.id"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    field_key: Mapped[str | None] = mapped_column(String(60), nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    author_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    author_name: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class ClinicalRecordAttachmentModel(Base):
    __tablename__ = "clinical_record_attachments"
    __table_args__ = (UniqueConstraint("record_id", "document_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    record_id: Mapped[int] = mapped_column(ForeignKey("clinical_records.id"), nullable=False)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("patient_clinical_documents.id"), nullable=False
    )
