"""Portal do paciente: conta, convite, vínculo com cada paciente e sessão."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.models import PatientModel, UserModel
from app.database.session import Base

_RELATIONSHIPS = "relation IN ('self', 'legal_representative', 'authorized')"
# Prazo e base são obrigatórios para quem não é a própria pessoa.
_LIMITED = "relation = 'self' OR (valid_until IS NOT NULL AND basis IS NOT NULL)"


def _now() -> datetime:
    return datetime.now(UTC)


class PortalSettingsModel(Base):
    __tablename__ = "portal_settings"

    institution_id: Mapped[str] = mapped_column(
        ForeignKey("institutions.id"), primary_key=True
    )
    cancel_notice_hours: Mapped[int] = mapped_column(Integer, default=24, nullable=False)
    contact: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Como a clínica assina as mensagens. O nome completo pode revelar a especialidade.
    sender_name: Mapped[str | None] = mapped_column(String(60), nullable=True)


class PortalAccountModel(Base):
    """Quem entra no portal de uma organização. Nunca abre a interface profissional."""

    __tablename__ = "portal_accounts"
    __table_args__ = (UniqueConstraint("institution_id", "email"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(
        ForeignKey("institutions.id"), nullable=False
    )
    # Hash de organização e e-mail: acha a conta na entrada sem declarar a organização antes.
    login_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(220), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(512), nullable=False)
    locale: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    blocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    password_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # A última troca por endereço gerado pela equipe. Não some quando a senha muda de novo: quem
    # tivesse usado o endereço no lugar da pessoa poderia apagar o rastro assim.
    password_reset_by_clinic_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Alguém abriu um endereço que só foi a esta caixa de entrada.
    email_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class PortalLinkModel(Base):
    """O que uma conta alcança de um paciente. Encerrar não apaga: fica o histórico."""

    __tablename__ = "portal_links"
    __table_args__ = (
        CheckConstraint(_RELATIONSHIPS, name="ck_portal_link_relationship"),
        CheckConstraint(_LIMITED, name="ck_portal_link_limits"),
        Index(
            "uq_portal_link_open",
            "account_id",
            "patient_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
            sqlite_where=text("revoked_at IS NULL"),
        ),
        # Uma pessoa, uma conta: a segunda "própria pessoa" seria outra pessoa lendo o prontuário.
        Index(
            "uq_portal_link_self",
            "patient_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL AND relation = 'self'"),
            sqlite_where=text("revoked_at IS NULL AND relation = 'self'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("portal_accounts.id"), nullable=False)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False, index=True)
    relation: Mapped[str] = mapped_column(String(30), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    basis: Mapped[str | None] = mapped_column(String(300), nullable=True)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    account: Mapped[PortalAccountModel] = relationship(lazy="joined")
    patient: Mapped[PatientModel] = relationship(lazy="joined")


class PortalInvitationModel(Base):
    """Convite de uso único. O código só aparece na criação; aqui fica o hash dele."""

    __tablename__ = "portal_invitations"
    __table_args__ = (
        CheckConstraint(_RELATIONSHIPS, name="ck_portal_invitation_relationship"),
        CheckConstraint(_LIMITED, name="ck_portal_invitation_limits"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    token_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(220), nullable=False)
    relation: Mapped[str] = mapped_column(String(30), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    basis: Mapped[str | None] = mapped_column(String(300), nullable=True)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PortalShareModel(Base):
    """O que a clínica liberou. Sem uma linha aberta aqui, nada do prontuário aparece no portal."""

    __tablename__ = "portal_shares"
    __table_args__ = (
        CheckConstraint(
            "(kind = 'document' AND document_id IS NOT NULL AND record_id IS NULL"
            " AND text IS NULL)"
            " OR (kind = 'record' AND record_id IS NOT NULL AND document_id IS NULL"
            " AND text IS NULL)"
            " OR (kind = 'guidance' AND text IS NOT NULL AND document_id IS NULL"
            " AND record_id IS NULL)",
            name="ck_portal_share_content",
        ),
        *(
            Index(
                f"uq_portal_share_{item}",
                f"{item}_id",
                unique=True,
                postgresql_where=text("revoked_at IS NULL"),
                sqlite_where=text("revoked_at IS NULL"),
            )
            for item in ("document", "record")
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("patient_clinical_documents.id"), nullable=True
    )
    record_id: Mapped[int | None] = mapped_column(ForeignKey("clinical_records.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Desligado, só a própria pessoa vê, mesmo que alguém a represente.
    with_representatives: Mapped[bool] = mapped_column(default=False, nullable=False)
    shared_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    shared_by_name: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_opened_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class PortalUploadModel(Base):
    """Arquivo que a pessoa enviou. Só vira documento do prontuário depois de aceito."""

    __tablename__ = "portal_uploads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("portal_accounts.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    pages: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    # Sai daqui quando alguém decide: aceito, está no prontuário; recusado, a clínica não guarda.
    content: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    status: Mapped[str] = mapped_column(String(20), default="waiting", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    reviewed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("patient_clinical_documents.id"), nullable=True
    )

    account: Mapped[PortalAccountModel] = relationship(lazy="joined")
    patient: Mapped[PatientModel] = relationship(lazy="joined")


class PortalRequestModel(Base):
    """Pedido sobre os próprios dados. Uma pessoa responde; nada muda sozinho."""

    __tablename__ = "portal_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("portal_accounts.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    assigned_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(20), nullable=True)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    answered_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    account: Mapped[PortalAccountModel] = relationship(lazy="joined")
    patient: Mapped[PatientModel] = relationship(lazy="joined")
    assigned: Mapped[UserModel | None] = relationship(foreign_keys=[assigned_user_id])
    answered_by: Mapped[UserModel | None] = relationship(foreign_keys=[answered_by_user_id])


class PortalTermModel(Base):
    """Texto que a clínica publica. Texto novo é versão nova; a anterior nunca muda."""

    __tablename__ = "portal_terms"
    __table_args__ = (UniqueConstraint("institution_id", "key", "version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(
        ForeignKey("institutions.id"), nullable=False
    )
    key: Mapped[str] = mapped_column(String(40), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    purpose: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    published_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PortalTermDecisionModel(Base):
    """Cada escolha é uma linha nova: voltar atrás não apaga o que foi dito antes."""

    __tablename__ = "portal_term_decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("portal_accounts.id"), nullable=False, index=True
    )
    term_id: Mapped[int] = mapped_column(ForeignKey("portal_terms.id"), nullable=False)
    accepted: Mapped[bool] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )


class PortalSessionModel(Base):
    """Sessão com código opaco: encerrar no servidor vale na hora, em qualquer aparelho."""

    __tablename__ = "portal_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("portal_accounts.id"), nullable=False, index=True
    )
    token_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    device: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
