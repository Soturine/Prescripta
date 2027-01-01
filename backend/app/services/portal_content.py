"""O que atravessa entre a clínica e o paciente: liberações, arquivos, pedidos e termos.

Nada do prontuário aparece no portal por padrão. Uma pessoa da equipe libera uma coisa de cada vez,
só o que ela mesma pode ler, e o que vier depois não é liberado junto.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import secrets
import zipfile
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import verify_password
from app.database.models import (
    PatientClinicalDocumentModel,
    PatientModel,
    UserModel,
)
from app.database.portal_models import (
    PortalAccountModel,
    PortalLinkModel,
    PortalRequestModel,
    PortalSessionModel,
    PortalShareModel,
    PortalTermDecisionModel,
    PortalTermModel,
    PortalUploadModel,
)
from app.database.record_models import ClinicalRecordModel
from app.domain.instant import as_utc
from app.domain.messaging import MessageKind
from app.domain.organization import Limit, Module
from app.domain.portal import (
    DOWNLOAD_VALID_FOR,
    WAITING_QUESTIONS,
    WAITING_UPLOADS,
    PortalError,
    Relation,
    Scope,
    ShareKind,
    TermKind,
)
from app.domain.user import Capability
from app.schemas.clinical_record_schema import RecordClass, RecordForm
from app.schemas.patient_history_schema import PatientClinicalDocumentUpload
from app.schemas.portal_schema import (
    PortalAudience,
    PortalRequestAnswer,
    PortalRequestCreate,
    PortalShareCreate,
    PortalTermPublish,
    PortalUploadAccept,
    PortalUploadCreate,
)
from app.services.clinical_document_ingestion import DocumentIngestionError, ingest_pdf
from app.services.clinical_record_service import ClinicalRecordService
from app.services.message_outbox import MessageOutbox
from app.services.object_authorization import ObjectAuthorizationService
from app.services.organization_service import OrganizationService, modules_of
from app.services.patient_history_service import (
    DuplicateClinicalDocumentError,
    PatientHistoryService,
)
from app.services.portal_access import audit_portal, current_links, end_of, link_to
from app.services.portal_self import PortalSelf
from app.services.record_form import hidden_from

UPLOAD_SOURCE = "Portal do paciente"
EXPORTED_APPOINTMENT = (
    "status", "starts_at", "timezone", "service_name", "practitioner_name", "location_name"
)


def _not_found() -> PortalError:
    return PortalError("not_found", "Não encontrado.")


# Registro liberado -------------------------------------------------------------------------------


def _reserved(record: ClinicalRecordModel) -> tuple[RecordForm, set[str]]:
    """Campo reservado a uma profissão nunca sai: a pessoa atendida não é uma profissão."""

    form = RecordForm.model_validate(record.template_version.form)
    return form, hidden_from(form, "")


def withheld_labels(record: ClinicalRecordModel) -> list[str]:
    form, hidden = _reserved(record)
    return [field.label for field in form.fields if field.key in hidden]


def released_record(record: ClinicalRecordModel, released_at: datetime) -> dict[str, Any]:
    form, hidden = _reserved(record)
    content = form.model_dump(mode="json")
    for section in content["sections"]:
        section["fields"] = [item for item in section["fields"] if item["key"] not in hidden]
        for item in section["fields"]:
            # Quem pode ler cada campo é assunto da equipe.
            item.pop("visible_to", None)
    content["sections"] = [item for item in content["sections"] if item["fields"]]
    return {
        "form": content,
        "answers": {key: value for key, value in record.answers.items() if key not in hidden},
        "absences": {key: value for key, value in record.absences.items() if key not in hidden},
        "author_name": record.author_name,
        "author_profession": record.author_profession,
        "author_credential": record.author_credential,
        "signed_at": record.signed_at,
        "addenda": [
            {
                "kind": item.kind,
                "field_key": item.field_key,
                "text": item.text,
                "author_name": item.author_name,
                "created_at": item.created_at,
            }
            for item in record.addenda
            if item.field_key not in hidden and as_utc(item.created_at) <= released_at
        ],
    }


def newer_addenda(record: ClinicalRecordModel, released_at: datetime) -> int:
    _form, hidden = _reserved(record)
    return sum(
        item.field_key not in hidden and as_utc(item.created_at) > released_at
        for item in record.addenda
    )


def _open_share(now: datetime) -> Any:
    return and_(
        PortalShareModel.revoked_at.is_(None),
        or_(PortalShareModel.valid_until.is_(None), PortalShareModel.valid_until > now),
    )


# Equipe ------------------------------------------------------------------------------------------


class PortalSharing:
    """Quem atende libera e recebe arquivos, sempre dentro do que já pode ler."""

    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user
        self.institution_id = user.institution_id
        self.access = ObjectAuthorizationService(db)

    def shares(self, patient_id: int) -> list[dict[str, Any]]:
        self._patient(patient_id)
        found = self.db.scalars(
            select(PortalShareModel)
            .where(
                PortalShareModel.patient_id == patient_id,
                PortalShareModel.institution_id == self.institution_id,
                _open_share(datetime.now(UTC)),
            )
            .order_by(PortalShareModel.id.desc())
        )
        seen = [share for share in found if self._may_see(share)]
        links = current_links(self.db, self.institution_id, patient_id)
        wanted = [share.record_id for share in seen if share.record_id]
        records = {
            record.id: record
            for record in self.db.scalars(
                select(ClinicalRecordModel).where(ClinicalRecordModel.id.in_(wanted))
            )
        }
        return [self._described(share, links, records.get(share.record_id)) for share in seen]

    def share(self, payload: PortalShareCreate) -> PortalShareModel:
        self._patient(payload.patient_id)
        now = datetime.now(UTC)
        if payload.replaces is not None:
            self.revoke(payload.replaces, of_patient=payload.patient_id)
        valid_until = end_of(payload.valid_until, self.user.institution)
        if valid_until is not None and valid_until <= now:
            raise PortalError("end_in_the_past", "Escolha uma data a partir de hoje.")
        share = PortalShareModel(
            institution_id=self.institution_id,
            patient_id=payload.patient_id,
            title=payload.title or "",
            with_representatives=payload.with_representatives,
            shared_by_user_id=self.user.id,
            shared_by_name=self.user.name,
            created_at=now,
            valid_until=valid_until,
        )
        if payload.document_id is not None:
            document = self.db.get(PatientClinicalDocumentModel, payload.document_id)
            if document is None or document.patient_id != payload.patient_id:
                raise _not_found()
            if document.file is None and not document.raw_text.strip():
                raise PortalError("nothing_to_share", "Este documento não tem conteúdo.")
            share.kind, share.document_id = ShareKind.DOCUMENT.value, document.id
            share.title = share.title or document.title
        elif payload.record_id is not None:
            record = self._record(payload.record_id, payload.patient_id)
            share.kind, share.record_id = ShareKind.RECORD.value, record.id
            share.title = share.title or record.template.title
        else:
            share.kind, share.text = ShareKind.GUIDANCE.value, payload.text.strip()
        try:
            with self.db.begin_nested():
                self._close_expired(share, now)
                self.db.add(share)
                self.db.flush()
        except IntegrityError as exc:
            raise PortalError("already_shared", "Isto já está liberado no portal.") from exc
        self._audit("portal.share.created", "portal_share", share)
        MessageOutbox(self.db, self.institution_id).notify(
            MessageKind.CONTENT_RELEASED,
            share.patient_id,
            str(share.id),
            only_self=not share.with_representatives,
        )
        return share

    def audience(self, patient_id: int, record_id: int | None) -> PortalAudience:
        self._patient(patient_id)
        links = [
            link
            for link in current_links(self.db, self.institution_id, patient_id)
            if Scope.DOCUMENTS in link.scopes
        ]
        record = self._record(record_id, patient_id) if record_id is not None else None
        return PortalAudience(
            patient=[item.account.name for item in links if item.relation == Relation.SELF],
            others=[item.account.name for item in links if item.relation != Relation.SELF],
            withheld_fields=withheld_labels(record) if record else [],
        )

    def released(self, patient_id: int) -> list[dict[str, Any]]:
        """Para quem administra o portal: o suficiente para retirar, sem título nem conteúdo."""

        patient = self.db.get(PatientModel, patient_id)
        if patient is None or patient.institution_id != self.institution_id:
            raise PortalError("patient_not_found", "Paciente não encontrado.")
        found = self.db.scalars(
            select(PortalShareModel)
            .where(
                PortalShareModel.patient_id == patient_id,
                PortalShareModel.institution_id == self.institution_id,
                _open_share(datetime.now(UTC)),
            )
            .order_by(PortalShareModel.id.desc())
        )
        names = ("id", "kind", "shared_by_name", "created_at")
        links = current_links(self.db, self.institution_id, patient_id)
        return [
            {name: getattr(share, name) for name in names} | {"viewers": _viewers(share, links)}
            for share in found
        ]

    def revoke(self, share_id: int, *, of_patient: int | None = None) -> None:
        """Quem liberou e quem cuida dos acessos retiram mesmo sem abrir mais o prontuário."""

        share = self.db.scalar(
            select(PortalShareModel)
            .where(
                PortalShareModel.id == share_id,
                PortalShareModel.institution_id == self.institution_id,
                PortalShareModel.revoked_at.is_(None),
            )
            .with_for_update()
        )
        if share is None or of_patient not in (None, share.patient_id):
            raise _not_found()
        manages = Capability.PORTAL_MANAGE in (self.user.capabilities or [])
        if not manages and share.shared_by_user_id != self.user.id:
            self._patient(share.patient_id)
        MessageOutbox(self.db, self.institution_id).withdraw(
            MessageKind.CONTENT_RELEASED, str(share.id)
        )
        share.revoked_at, share.revoked_by_user_id = datetime.now(UTC), self.user.id
        self._audit("portal.share.revoked", "portal_share", share)

    def describe(self, share: PortalShareModel) -> dict[str, Any]:
        record = self.db.get(ClinicalRecordModel, share.record_id) if share.record_id else None
        links = current_links(self.db, self.institution_id, share.patient_id)
        return self._described(share, links, record)

    def _described(
        self,
        share: PortalShareModel,
        links: Iterable[PortalLinkModel],
        record: ClinicalRecordModel | None,
    ) -> dict[str, Any]:
        released_at = as_utc(share.created_at)
        names = ("id", "kind", "title", "document_id", "record_id", "with_representatives",
                 "shared_by_name", "created_at", "valid_until", "first_opened_at")  # fmt: skip
        return {
            **{name: getattr(share, name) for name in names},
            "viewers": _viewers(share, links),
            "withheld_fields": withheld_labels(record) if record else [],
            "newer_addenda": newer_addenda(record, released_at) if record else 0,
        }

    # Arquivos enviados pelo paciente ------------------------------------------------------

    def uploads(self) -> list[dict[str, Any]]:
        """Só os de pacientes que esta pessoa atende."""

        found = self.db.scalars(
            select(PortalUploadModel)
            .join(PatientModel, PatientModel.id == PortalUploadModel.patient_id)
            .where(
                PortalUploadModel.institution_id == self.institution_id,
                PortalUploadModel.status == "waiting",
                self.access.patient_scope(self.user),
            )
            .order_by(PortalUploadModel.id)
        )
        return [self.describe_upload(upload) for upload in found]

    def upload_content(self, upload_id: int) -> bytes:
        upload = self._upload(upload_id)
        self._audit("portal.upload.read", "portal_upload", upload)
        return upload.content or b""

    def accept_upload(self, upload_id: int, payload: PortalUploadAccept) -> PortalUploadModel:
        """Entra pelo mesmo caminho de um documento enviado pela equipe, à espera de revisão."""

        upload = self._upload(upload_id, lock=True, capability=Capability.PATIENT_WRITE)
        try:
            document = PatientHistoryService(self.db).upload_document(
                self.db.get_one(PatientModel, upload.patient_id),
                PatientClinicalDocumentUpload(
                    title=payload.title,
                    document_type=payload.document_type,
                    document_date=payload.document_date,
                    source_system=UPLOAD_SOURCE,
                    content_base64=base64.b64encode(upload.content or b"").decode(),
                ),
                self.user,
            )
        except DuplicateClinicalDocumentError as exc:
            raise PortalError(
                "already_in_chart", "Este arquivo já está no prontuário. Recuse o envio."
            ) from exc
        self._decide(upload, "accepted")
        upload.document_id = document.id
        self._audit("portal.upload.accepted", "portal_upload", upload, document_id=document.id)
        return upload

    def reject_upload(self, upload_id: int, reason: str) -> PortalUploadModel:
        upload = self._upload(upload_id, lock=True)
        self._decide(upload, "rejected")
        upload.reason = reason.strip()
        self._audit("portal.upload.rejected", "portal_upload", upload)
        return upload

    def describe_upload(self, upload: PortalUploadModel) -> dict[str, Any]:
        names = ("id", "title", "note", "pages", "byte_size", "status", "created_at",
                 "reviewed_at", "reason", "patient_id")  # fmt: skip
        return {
            **{name: getattr(upload, name) for name in names},
            "patient_name": upload.patient.name,
            "sent_by": upload.account.name,
        }

    def _decide(self, upload: PortalUploadModel, status: str) -> None:
        upload.status, upload.content = status, None
        upload.reviewed_at, upload.reviewed_by_user_id = datetime.now(UTC), self.user.id
        _tell_sender(self.db, upload, "upload")

    def _upload(
        self,
        upload_id: int,
        *,
        lock: bool = False,
        capability: Capability = Capability.PATIENT_READ,
    ) -> PortalUploadModel:
        statement = select(PortalUploadModel).where(
            PortalUploadModel.id == upload_id,
            PortalUploadModel.institution_id == self.institution_id,
            PortalUploadModel.status == "waiting",
        )
        if lock:
            statement = statement.with_for_update(of=PortalUploadModel).execution_options(
                populate_existing=True
            )
        upload = self.db.scalar(statement)
        if upload is None:
            raise _not_found()
        self._patient(upload.patient_id, capability)
        return upload

    # Apoio --------------------------------------------------------------------------------

    def _patient(
        self, patient_id: int, capability: Capability = Capability.PATIENT_READ
    ) -> None:
        if not self.access.require_patient(self.user, patient_id, capability=capability.value):
            raise PortalError("patient_not_found", "Paciente não encontrado.")

    def _record(self, record_id: int, patient_id: int) -> ClinicalRecordModel:
        if Module.RECORDS not in modules_of(self.user.institution):
            raise _not_found()
        service = ClinicalRecordService(self.db, self.user)
        record = service.open(record_id)
        if record.patient_id != patient_id:
            raise _not_found()
        if record.record_class != RecordClass.CHART.value:
            raise PortalError(
                "restricted_never_leaves",
                "Registro restrito da psicologia não é liberado no portal. "
                "Escreva uma orientação ou um documento próprio para a pessoa.",
            )
        if record.status != "signed":
            raise PortalError("record_not_signed", "Assine o registro antes de liberar.")
        if service.detail(record)["integrity"] != "intact":
            raise PortalError(
                "record_broken", "O conteúdo não confere com a assinatura e não pode sair."
            )
        return record

    def _may_see(self, share: PortalShareModel) -> bool:
        """O título de um registro também é conteúdo: quem não lê prontuário não o vê."""

        return share.record_id is None or self.access.has_capability(
            self.user, Capability.RECORD_READ
        )

    def _close_expired(self, share: PortalShareModel, now: datetime) -> None:
        """Uma liberação vencida não impede liberar de novo."""

        self.db.execute(
            update(PortalShareModel)
            .where(
                PortalShareModel.patient_id == share.patient_id,
                PortalShareModel.revoked_at.is_(None),
                PortalShareModel.valid_until <= now,
            )
            .values(revoked_at=now)
        )

    def _audit(self, action: str, kind: str, item: Any, **details: object) -> None:
        audit_portal(
            self.db,
            action,
            kind,
            item.id,
            user=self.user,
            patient_id=item.patient_id,
            **details,
        )


def _tell_sender(db: Session, item: PortalUploadModel | PortalRequestModel, what: str) -> None:
    MessageOutbox(db, item.institution_id).notify_account(
        MessageKind.CLINIC_ANSWERED, item.account, item.patient_id, f"{what}:{item.id}"
    )


def _viewers(share: PortalShareModel, links: Iterable[PortalLinkModel]) -> list[str]:
    return [
        link.account.name
        for link in links
        if Scope.DOCUMENTS in link.scopes and _reaches(share, link)
    ]


def _reaches(share: PortalShareModel, link: PortalLinkModel) -> bool:
    return share.with_representatives or link.relation == Relation.SELF


class PortalDesk:
    """Pedidos sobre dados e termos. Quem administra o portal distribui; quem recebe responde."""

    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user
        self.institution_id = user.institution_id
        self.manages = Capability.PORTAL_MANAGE in (user.capabilities or [])

    def requests(self, *, answered: bool) -> list[dict[str, Any]]:
        state = PortalRequestModel.answered_at
        statement = select(PortalRequestModel).where(
            PortalRequestModel.institution_id == self.institution_id,
            state.is_not(None) if answered else state.is_(None),
        )
        if not self.manages:
            statement = statement.where(PortalRequestModel.assigned_user_id == self.user.id)
        order = PortalRequestModel.id.desc() if answered else PortalRequestModel.id
        return [
            self.describe(item) for item in self.db.scalars(statement.order_by(order).limit(200))
        ]

    def assign(self, request_id: int, user_id: int) -> PortalRequestModel:
        item = self._request(request_id)
        person = self.db.get(UserModel, user_id)
        if (
            person is None
            or person.institution_id != self.institution_id
            or not person.is_active
            or not {Capability.PORTAL_MANAGE, Capability.PORTAL_SHARE}
            & set(person.capabilities or [])
        ):
            raise PortalError("unknown_person", "Escolha alguém da equipe que use o portal.")
        item.assigned_user_id = person.id
        self._audit("portal.request.assigned", item, to=person.id)
        self.db.flush()
        self.db.refresh(item, ["assigned"])
        return item

    def answer(self, request_id: int, payload: PortalRequestAnswer) -> PortalRequestModel:
        item = self._request(request_id)
        item.outcome, item.answer = payload.outcome.value, payload.answer.strip()
        item.answered_at, item.answered_by = datetime.now(UTC), self.user
        self._audit("portal.request.answered", item, outcome=item.outcome)
        _tell_sender(self.db, item, "request")
        self.db.flush()
        return item

    def describe(self, item: PortalRequestModel) -> dict[str, Any]:
        return describe_request(item) | {
            "patient_id": item.patient_id,
            "patient_name": item.patient.name,
            "sent_by": item.account.name,
            "assigned_user_id": item.assigned_user_id,
        }

    def _request(self, request_id: int) -> PortalRequestModel:
        item = self.db.scalar(
            select(PortalRequestModel)
            .where(
                PortalRequestModel.id == request_id,
                PortalRequestModel.institution_id == self.institution_id,
            )
            .with_for_update(of=PortalRequestModel)
            .execution_options(populate_existing=True)
        )
        if item is None or not (self.manages or item.assigned_user_id == self.user.id):
            raise _not_found()
        if item.answered_at is not None:
            raise PortalError("already_answered", "Este pedido já foi respondido.")
        return item

    # Termos -------------------------------------------------------------------------------

    def terms(self) -> list[dict[str, Any]]:
        found = self.db.scalars(
            select(PortalTermModel)
            .where(PortalTermModel.institution_id == self.institution_id)
            .order_by(PortalTermModel.id.desc())
        ).all()
        latest = _latest_decisions(self.db, (term.id for term in found))
        return [
            {
                **_term(term),
                "retired_at": term.retired_at,
                "accepted": sum(item.accepted for item in latest if item.term_id == term.id),
                "declined": sum(not item.accepted for item in latest if item.term_id == term.id),
            }
            for term in found
        ]

    def publish_term(self, payload: PortalTermPublish) -> PortalTermModel:
        # Trava o cadastro: duas publicações ao mesmo tempo não ficam as duas em vigor.
        OrganizationService(self.db, self.institution_id).get(lock=True)
        now = datetime.now(UTC)
        older = self.db.get(PortalTermModel, payload.replaces) if payload.replaces else None
        if payload.replaces is not None:
            if older is None or older.institution_id != self.institution_id or older.retired_at:
                raise PortalError(
                    "term_changed", "Outra versão já foi publicada. Leia a atual antes de trocar."
                )
            if older.kind != payload.kind:
                raise PortalError(
                    "kind_is_fixed", "Um aviso não vira consentimento. Crie outro termo."
                )
            older.retired_at = now
        term = PortalTermModel(
            institution_id=self.institution_id,
            key=older.key if older else secrets.token_hex(16),
            version=older.version + 1 if older else 1,
            published_by_user_id=self.user.id,
            published_at=now,
            **payload.model_dump(mode="json", exclude={"replaces"}),
        )
        self.db.add(term)
        self.db.flush()
        self._audit_term("portal.term.published", term)
        return term

    def answers(self, term_id: int) -> list[dict[str, Any]]:
        """O que cada pessoa respondeu por último, da resposta mais nova para a mais antiga."""

        self._term_of_mine(term_id)
        latest = sorted(_latest_decisions(self.db, (term_id,)), key=lambda item: -item.id)[:500]
        return [
            {
                "name": self.db.get_one(PortalAccountModel, item.account_id).name,
                "accepted": item.accepted,
                "created_at": item.created_at,
            }
            for item in latest
        ]

    def _term_of_mine(self, term_id: int) -> PortalTermModel:
        term = self.db.get(PortalTermModel, term_id)
        if term is None or term.institution_id != self.institution_id:
            raise _not_found()
        return term

    def retire_term(self, term_id: int) -> None:
        term = self._term_of_mine(term_id)
        if term.retired_at:
            raise _not_found()
        term.retired_at = datetime.now(UTC)
        self._audit_term("portal.term.retired", term)

    def _audit_term(self, action: str, term: PortalTermModel) -> None:
        audit_portal(
            self.db,
            action,
            "portal_term",
            term.id,
            user=self.user,
            key=term.key,
            version=term.version,
        )

    def _audit(self, action: str, item: PortalRequestModel, **details: object) -> None:
        audit_portal(
            self.db,
            action,
            "portal_request",
            item.id,
            user=self.user,
            patient_id=item.patient_id,
            **details,
        )


def describe_request(item: PortalRequestModel) -> dict[str, Any]:
    names = ("id", "kind", "text", "created_at", "outcome", "answer", "answered_at")
    return {
        **{name: getattr(item, name) for name in names},
        "responsible": item.assigned.name if item.assigned else None,
        "answered_by": item.answered_by.name if item.answered_by else None,
    }


def _term(term: PortalTermModel) -> dict[str, Any]:
    names = ("id", "version", "kind", "title", "purpose", "body", "published_at")
    return {name: getattr(term, name) for name in names}


def _latest_decisions(
    db: Session, term_ids: Iterable[int], account_id: int | None = None
) -> list[PortalTermDecisionModel]:
    newest = (
        select(func.max(PortalTermDecisionModel.id))
        .where(PortalTermDecisionModel.term_id.in_(list(term_ids)))
        .group_by(PortalTermDecisionModel.account_id, PortalTermDecisionModel.term_id)
    )
    if account_id is not None:
        newest = newest.where(PortalTermDecisionModel.account_id == account_id)
    return list(
        db.scalars(select(PortalTermDecisionModel).where(PortalTermDecisionModel.id.in_(newest)))
    )


# Paciente ----------------------------------------------------------------------------------------


class PortalContent:
    """O que a pessoa abre, envia e pede. Sempre pelo vínculo, nunca pelo número do paciente."""

    def __init__(self, db: Session, account: PortalAccountModel) -> None:
        self.db = db
        self.account = account
        self.institution_id = account.institution_id

    # Termos -------------------------------------------------------------------------------

    def terms(self) -> list[dict[str, Any]]:
        found = self.db.scalars(
            select(PortalTermModel)
            .where(
                PortalTermModel.institution_id == self.institution_id,
                PortalTermModel.retired_at.is_(None),
            )
            .order_by(PortalTermModel.kind.desc(), PortalTermModel.id)
        ).all()
        latest = {
            item.term_id: item
            for item in _latest_decisions(self.db, (term.id for term in found), self.account.id)
        }
        return [
            {
                **_term(term),
                "accepted": latest[term.id].accepted if term.id in latest else None,
                "decided_at": latest[term.id].created_at if term.id in latest else None,
            }
            for term in found
        ]

    def pending_notices(self) -> int:
        return sum(
            item["kind"] == TermKind.NOTICE and not item["accepted"] for item in self.terms()
        )

    def decide(self, term_id: int, accepted: bool) -> None:
        term = next((item for item in self.terms() if item["id"] == term_id), None)
        if term is None:
            raise PortalError("term_changed", "Este texto mudou. Leia a versão atual.")
        if term["kind"] == TermKind.NOTICE and not accepted:
            raise PortalError(
                "notice_is_required", "Sem ler o aviso, o portal não abre. Fale com a clínica."
            )
        if term["accepted"] == accepted:
            return
        self.db.add(
            PortalTermDecisionModel(
                institution_id=self.institution_id,
                account_id=self.account.id,
                term_id=term_id,
                accepted=accepted,
            )
        )
        self._audit(
            "portal.term.accepted" if accepted else "portal.term.declined",
            "portal_term",
            term_id,
            version=term["version"],
        )

    # Liberados ----------------------------------------------------------------------------

    def shares(self, patient_id: int) -> list[dict[str, Any]]:
        link = link_to(self.db, self.account, patient_id, Scope.DOCUMENTS)
        found = self.db.scalars(
            select(PortalShareModel)
            .where(PortalShareModel.patient_id == patient_id, _open_share(datetime.now(UTC)))
            .order_by(PortalShareModel.id.desc())
        )
        return [self._item(share) for share in found if _reaches(share, link)]

    def open(self, share_id: int, session: PortalSessionModel) -> dict[str, Any]:
        share = self._share(share_id)
        document = self._document(share)
        record = self.db.get(ClinicalRecordModel, share.record_id) if share.record_id else None
        released_at = as_utc(share.created_at)
        share.first_opened_at = share.first_opened_at or datetime.now(UTC)
        self._audit(
            "portal.share.opened", "portal_share", share.id, patient_id=share.patient_id
        )
        has_file = document is not None and document.file is not None
        return {
            **self._item(share),
            "text": share.text if document is None else (None if has_file else document.raw_text),
            "patient_id": share.patient_id,
            "record": released_record(record, released_at) if record else None,
            "outdated": bool(record and newer_addenda(record, released_at)),
            "download_code": download_code(share.id, session.id) if has_file else None,
        }

    def file(self, share_id: int, code: str, session: PortalSessionModel) -> bytes:
        if not download_allowed(code, share_id, session.id):
            raise PortalError(
                "download_expired", "O endereço do arquivo venceu. Abra o documento de novo."
            )
        share = self._share(share_id)
        document = self._document(share)
        if document is None or document.file is None:
            raise _not_found()
        self._audit(
            "portal.share.downloaded",
            "portal_share",
            share.id,
            patient_id=share.patient_id,
            sha256=document.file.sha256,
        )
        return document.file.content

    def _item(self, share: PortalShareModel) -> dict[str, Any]:
        names = ("id", "kind", "title", "shared_by_name", "created_at", "valid_until")
        return {
            **{name: getattr(share, name) for name in names},
            "opened": share.first_opened_at is not None,
        }

    def _share(self, share_id: int) -> PortalShareModel:
        share = self.db.scalar(
            select(PortalShareModel).where(
                PortalShareModel.id == share_id,
                PortalShareModel.institution_id == self.institution_id,
                _open_share(datetime.now(UTC)),
            )
        )
        if share is None:
            raise _not_found()
        link = link_to(self.db, self.account, share.patient_id, Scope.DOCUMENTS)
        if not _reaches(share, link):
            raise _not_found()
        return share

    def _document(self, share: PortalShareModel) -> PatientClinicalDocumentModel | None:
        return (
            self.db.get(PatientClinicalDocumentModel, share.document_id)
            if share.document_id
            else None
        )

    # Envio --------------------------------------------------------------------------------

    def uploads(self, patient_id: int) -> list[PortalUploadModel]:
        """Cada conta vê só o que ela mesma enviou."""

        link_to(self.db, self.account, patient_id, Scope.DOCUMENTS)
        return self._own(PortalUploadModel, patient_id)

    def upload(self, patient_id: int, payload: PortalUploadCreate) -> PortalUploadModel:
        link_to(self.db, self.account, patient_id, Scope.DOCUMENTS)
        try:
            ingested = ingest_pdf(payload.content_base64)
        except DocumentIngestionError as exc:
            raise PortalError(f"file_{exc.code}", str(exc)) from exc
        size = -(-len(ingested.content) // 1_000_000)
        # Organização antes do paciente, como no envio pela equipe. Na ordem inversa, os dois
        # esperariam um pelo outro.
        OrganizationService(self.db, self.institution_id).reserve(Limit.DOCUMENT_STORAGE_MB, size)
        self._hold(patient_id)
        waiting = [
            item for item in self._own(PortalUploadModel, patient_id) if item.status == "waiting"
        ]
        if any(item.sha256 == ingested.sha256 for item in waiting):
            raise PortalError("already_sent", "Este arquivo já foi enviado e espera a clínica.")
        if len(waiting) >= WAITING_UPLOADS:
            raise PortalError(
                "too_many_uploads", "Há arquivos esperando a clínica. Aguarde antes de enviar mais."
            )
        upload = PortalUploadModel(
            institution_id=self.institution_id,
            patient_id=patient_id,
            account_id=self.account.id,
            title=payload.title,
            note=(payload.note or "").strip() or None,
            byte_size=len(ingested.content),
            pages=ingested.pages_total,
            sha256=ingested.sha256,
            content=ingested.content,
            status="waiting",
        )
        self.db.add(upload)
        self.db.flush()
        self._audit("portal.upload.sent", "portal_upload", upload.id, patient_id=patient_id)
        return upload

    # Pedidos ------------------------------------------------------------------------------

    def requests(self, patient_id: int) -> list[dict[str, Any]]:
        link_to(self.db, self.account, patient_id, Scope.REQUESTS)
        return [describe_request(item) for item in self._own(PortalRequestModel, patient_id)]

    def ask(self, patient_id: int, payload: PortalRequestCreate) -> dict[str, Any]:
        link_to(self.db, self.account, patient_id, Scope.REQUESTS)
        self._hold(patient_id)
        waiting = [
            item
            for item in self._own(PortalRequestModel, patient_id)
            if item.answered_at is None
        ]
        if len(waiting) >= WAITING_QUESTIONS:
            raise PortalError(
                "too_many_questions", "Há pedidos sem resposta. Aguarde antes de enviar outro."
            )
        item = PortalRequestModel(
            institution_id=self.institution_id,
            patient_id=patient_id,
            account_id=self.account.id,
            kind=payload.kind.value,
            text=payload.text.strip(),
        )
        self.db.add(item)
        self.db.flush()
        self._audit(
            "portal.request.sent",
            "portal_request",
            item.id,
            patient_id=patient_id,
            request_kind=item.kind,
        )
        return describe_request(item)

    def profile(self, patient_id: int) -> PatientModel:
        link_to(self.db, self.account, patient_id, Scope.REQUESTS)
        return self.db.get_one(PatientModel, patient_id)

    # Cópia dos dados ----------------------------------------------------------------------

    def export(self, patient_id: int, password: str) -> bytes:
        """Um arquivo com o que esta conta já pode ver, e nada além disso."""

        if not verify_password(password, self.account.hashed_password):
            raise PortalError("wrong_password", "Senha incorreta.")
        scopes = link_to(self.db, self.account, patient_id, Scope.REQUESTS).scopes
        profile = self.profile(patient_id)
        data: dict[str, Any] = {
            "format": "prescripta-portal-export-v1",
            "exported_at": datetime.now(UTC),
            "profile": {
                name: getattr(profile, name) for name in ("name", "birth_date", "phone", "email")
            },
            "requests": self.requests(patient_id),
            "terms": [
                {key: item[key] for key in ("title", "version", "accepted", "decided_at")}
                for item in self.terms()
            ],
        }
        if Scope.APPOINTMENTS in scopes:
            data["appointments"] = [
                {key: item[key] for key in EXPORTED_APPOINTMENT}
                for item in PortalSelf(self.db, self.account).appointments(patient_id)
            ]
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            if Scope.DOCUMENTS in scopes:
                data["released"] = [
                    self._exported(item["id"], archive) for item in self.shares(patient_id)
                ]
                data["uploads"] = [
                    {key: getattr(item, key) for key in ("title", "status", "created_at")}
                    for item in self.uploads(patient_id)
                ]
            archive.writestr(
                "dados.json", json.dumps(data, ensure_ascii=False, indent=2, default=_plain)
            )
        self._audit("portal.export.created", "patient", patient_id, patient_id=patient_id)
        return buffer.getvalue()

    def _exported(self, share_id: int, archive: zipfile.ZipFile) -> dict[str, Any]:
        share = self._share(share_id)
        document = self._document(share)
        record = self.db.get(ClinicalRecordModel, share.record_id) if share.record_id else None
        content = self._item(share) | {"text": share.text}
        content.pop("opened")
        if record is not None:
            content["record"] = released_record(record, as_utc(share.created_at))
        if document is not None and document.file is not None:
            content["file"] = f"arquivos/documento-{share.id}.pdf"
            archive.writestr(content["file"], document.file.content)
        elif document is not None:
            content["text"] = document.raw_text
        return content

    # Apoio --------------------------------------------------------------------------------

    def _own(self, model: Any, patient_id: int) -> list[Any]:
        return list(
            self.db.scalars(
                select(model)
                .where(model.patient_id == patient_id, model.account_id == self.account.id)
                .order_by(model.id.desc())
                .limit(200)
            )
        )

    def _hold(self, patient_id: int) -> None:
        """Dois envios ao mesmo tempo não passam juntos do limite."""

        self.db.execute(
            select(PatientModel.id).where(PatientModel.id == patient_id).with_for_update()
        )

    def _audit(self, action: str, kind: str, resource_id: object, **details: object) -> None:
        audit_portal(self.db, action, kind, resource_id, account=self.account, **details)


def _plain(value: Any) -> str:
    return as_utc(value).isoformat() if isinstance(value, datetime) else str(value)


# Endereço temporário do arquivo ------------------------------------------------------------------


def _signature(share_id: int, session_id: int, expires: int) -> str:
    message = f"portal-download|{share_id}|{session_id}|{expires}".encode()
    return hmac.new(settings.secret_key.encode(), message, hashlib.sha256).hexdigest()


def download_code(share_id: int, session_id: int) -> str:
    """Vale poucos minutos e só na sessão que o recebeu: copiado, não abre em outro lugar."""

    expires = int((datetime.now(UTC) + DOWNLOAD_VALID_FOR).timestamp())
    return f"{expires}.{_signature(share_id, session_id, expires)}"


def download_allowed(code: str, share_id: int, session_id: int) -> bool:
    expires, _, given = code.partition(".")
    if not (expires.isascii() and expires.isdecimal() and len(expires) <= 12):
        return False
    return int(expires) > datetime.now(UTC).timestamp() and hmac.compare_digest(
        given.encode(), _signature(share_id, session_id, int(expires)).encode()
    )
