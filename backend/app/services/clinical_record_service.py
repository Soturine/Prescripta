"""Prontuário por profissão.

Assinar congela: respostas, versão do formulário e identificação de quem assinou entram em um hash,
e o que vier depois é adendo. "Assinatura" aqui é o registro interno de autoria e data; não é
certificado digital nem assinatura com validade legal.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.clinic_models import ClinicEncounterModel
from app.database.models import PatientClinicalDocumentModel, PatientModel, UserModel
from app.database.record_models import (
    ClinicalRecordAddendumModel,
    ClinicalRecordAttachmentModel,
    ClinicalRecordModel,
    RecordTemplateModel,
    RecordTemplateVersionModel,
)
from app.domain.clinic import as_utc
from app.domain.user import Capability, Profession
from app.schemas.clinical_record_schema import (
    AddendumCreate,
    CustodyTransfer,
    PackExport,
    PackTemplate,
    RecordClass,
    RecordCreate,
    RecordDraft,
    RecordForm,
    RetentionUpdate,
    TemplateBase,
    TemplateCreate,
    TemplatePack,
)
from app.services.audit_service import AuditService
from app.services.canonical_json import canonical_sha256
from app.services.object_authorization import ObjectAuthorizationService
from app.services.record_form import FormAnswerError, check_answers, hidden_from
from app.services.record_starters import starters

OWN_PAGE = 100
RESTRICTED, CHART = RecordClass.RESTRICTED.value, RecordClass.CHART.value


class RecordError(ValueError):
    def __init__(self, code: str, message: str, fields: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.fields = fields


def _not_found() -> RecordError:
    return RecordError("record_not_found", "Registro não encontrado.")


def _record_sha256(record: ClinicalRecordModel) -> str:
    return canonical_sha256(
        {
            "schema": "prescripta-clinical-record-v1",
            "patient_id": record.patient_id,
            "encounter_id": record.encounter_id,
            "record_class": record.record_class,
            # Calculado de novo: um formulário trocado depois também precisa aparecer.
            "form_sha256": canonical_sha256(record.template_version.form),
            "answers": record.answers,
            "absences": record.absences,
            "documents": sorted(item.document_id for item in record.attachments),
            "author": [
                record.author_user_id,
                record.author_name,
                record.author_profession,
                record.author_credential,
            ],
            "signed_at": as_utc(record.signed_at).isoformat() if record.signed_at else None,
        }
    )


def _addendum_sha256(item: ClinicalRecordAddendumModel) -> str:
    return canonical_sha256(
        {
            "record_id": item.record_id,
            "kind": item.kind,
            "field_key": item.field_key,
            "text": item.text,
            "reason": item.reason,
            "author": [item.author_user_id, item.author_name],
            "created_at": as_utc(item.created_at).isoformat(),
        }
    )


def _credential(user: UserModel) -> str | None:
    parts = (user.credential_type, user.credential_code_demo, user.credential_region)
    return " ".join(part for part in parts if part) or None


def _keeps_records(user: UserModel) -> bool:
    return user.is_active and Capability.RECORD_RESTRICTED in (user.capabilities or [])


class ClinicalRecordService:
    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user
        self.access = ObjectAuthorizationService(db)

    # Modelos ------------------------------------------------------------------------------

    def templates(self) -> list[RecordTemplateModel]:
        """Quem administra vê tudo; quem atende vê o que pode usar agora."""

        found = self.db.scalars(
            select(RecordTemplateModel)
            .where(RecordTemplateModel.institution_id == self.user.institution_id)
            .order_by(RecordTemplateModel.title)
        ).all()
        if self._can(Capability.RECORD_TEMPLATE_MANAGE):
            return list(found)
        return [item for item in found if self._usable(item)]

    def create_template(self, payload: TemplateCreate) -> RecordTemplateModel:
        template = self._new_template(payload)
        self._save_draft(template, payload.form)
        self._audit("record_template.created", "record_template", template.id)
        return template

    def create_from_starter(self, key: str) -> RecordTemplateModel:
        chosen = next((item for item in starters(self.user.institution.locale) if item.key == key),
                      None)  # fmt: skip
        if chosen is None:
            raise RecordError("template_not_found", "Modelo pronto não encontrado.")
        template = self._new_template(chosen)
        self._save_draft(template, chosen.form)
        self._publish(template)
        self._audit("record_template.created", "record_template", template.id, {"starter": key})
        return template

    def add_pack(self, pack: TemplatePack) -> list[RecordTemplateModel]:
        """Entra como rascunho: ninguém usa um modelo de fora antes de alguém daqui publicar."""

        added = []
        with self.db.begin_nested():
            for item in pack.templates:
                template = self._new_template(TemplateBase(**item.model_dump(exclude={"form"})))
                self._save_draft(template, item.form)
                added.append(template)
        self._audit(
            "record_template.pack_added",
            "record_template",
            added[0].id,
            {"pack": pack.id, "version": pack.version, "templates": [item.id for item in added]},
        )
        return added

    def export_pack(self, request: PackExport) -> TemplatePack:
        templates = [self._template(item) for item in dict.fromkeys(request.template_ids)]
        if any(template.published is None for template in templates):
            raise RecordError("not_published", "Só modelo publicado sai em um pacote.")
        return TemplatePack(
            format="prescripta.pack/1",
            templates=[
                PackTemplate(
                    title=item.title,
                    profession=item.profession,
                    record_class=item.record_class,
                    form=item.published.form,
                )
                for item in templates
            ],
            **request.model_dump(exclude={"template_ids"}),
        )

    def save_template_draft(
        self, template_id: int, form: RecordForm, based_on: str
    ) -> RecordTemplateModel:
        template = self._template(template_id, lock=True)
        current = template.draft or template.published
        if current is not None and current.form_sha256 != based_on:
            raise RecordError(
                "template_changed", "Outra pessoa mudou este modelo depois que você o abriu."
            )
        self._save_draft(template, form)
        self._audit("record_template.draft_saved", "record_template", template.id)
        return template

    def publish_template(self, template_id: int) -> RecordTemplateModel:
        template = self._template(template_id, lock=True)
        if template.draft is None:
            raise RecordError("nothing_to_publish", "Não há rascunho para publicar.")
        version = self._publish(template)
        self._audit(
            "record_template.published", "record_template", template.id, {"version": version.number}
        )
        return template

    def set_template_active(self, template_id: int, active: bool) -> RecordTemplateModel:
        template = self._template(template_id, lock=True)
        template.active = active
        action = "record_template.restored" if active else "record_template.archived"
        self._audit(action, "record_template", template.id)
        return template

    def set_retention(self, template_id: int, payload: RetentionUpdate) -> RecordTemplateModel:
        template = self._template(template_id, lock=True)
        before = template.retention_years
        template.retention_years = payload.retention_years
        template.retention_basis = payload.retention_basis
        self._audit(
            "record_template.retention_changed",
            "record_template",
            template.id,
            {"from": before, "to": payload.retention_years},
        )
        return template

    def _new_template(self, payload: TemplateBase) -> RecordTemplateModel:
        if payload.record_class == RESTRICTED and payload.profession != Profession.PSYCHOLOGY:
            raise RecordError(
                "restricted_is_psychology", "Registro restrito existe só para psicologia."
            )
        template = RecordTemplateModel(
            institution_id=self.user.institution_id,
            title=payload.title,
            profession=payload.profession.value if payload.profession else None,
            record_class=payload.record_class.value,
            retention_years=payload.retention_years,
            retention_basis=payload.retention_basis,
            created_by_user_id=self.user.id,
        )
        try:
            with self.db.begin_nested():
                self.db.add(template)
                self.db.flush()
        except IntegrityError as exc:
            raise RecordError("duplicate_title", "Já existe um modelo com este nome.") from exc
        return template

    def _save_draft(self, template: RecordTemplateModel, form: RecordForm) -> None:
        content = form.model_dump(mode="json")
        draft = template.draft
        if draft is None:
            draft = RecordTemplateVersionModel(
                number=len(template.versions) + 1,
                status="draft",
                created_by_user_id=self.user.id,
            )
            draft.form, draft.form_sha256 = content, canonical_sha256(content)
            template.versions.append(draft)
        draft.form, draft.form_sha256 = content, canonical_sha256(content)
        self.db.flush()

    def _publish(self, template: RecordTemplateModel) -> RecordTemplateVersionModel:
        version = template.draft
        version.status, version.published_at = "published", datetime.now(UTC)
        self.db.flush()
        return version

    def _template(self, template_id: int, *, lock: bool = False) -> RecordTemplateModel:
        statement = select(RecordTemplateModel).where(
            RecordTemplateModel.id == template_id,
            RecordTemplateModel.institution_id == self.user.institution_id,
        )
        if lock:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        found = self.db.scalar(statement)
        if found is None:
            raise RecordError("template_not_found", "Modelo não encontrado.")
        return found

    def _usable(self, template: RecordTemplateModel) -> bool:
        return (
            template.active
            and template.published is not None
            and template.profession in {None, self.user.profession}
            and self._can(Capability.RECORD_WRITE)
            and (template.record_class == CHART or self._can(Capability.RECORD_RESTRICTED))
        )

    # Registro -----------------------------------------------------------------------------

    def records(self, patient_id: int) -> list[ClinicalRecordModel]:
        found = [
            record
            for record in self.db.scalars(
                select(ClinicalRecordModel)
                .where(
                    ClinicalRecordModel.patient_id == patient_id,
                    ClinicalRecordModel.institution_id == self.user.institution_id,
                    ClinicalRecordModel.status != "discarded",
                )
                .order_by(ClinicalRecordModel.created_at.desc(), ClinicalRecordModel.id.desc())
            )
        ]
        own = [record for record in found if self._keeps(record)]
        if own:
            related = self.access.can_access_patient(self.user, patient_id)
        else:
            related = self.access.require_patient(self.user, patient_id)
            if not related:
                raise RecordError("patient_not_found", "Paciente não encontrado.")
        return [record for record in found if record in own or (related and self._shared(record))]

    def own(self, status: str, offset: int = 0) -> list[dict[str, Any]]:
        """O que a própria pessoa escreveu ou guarda; rascunho esquecido precisa aparecer."""

        # A mesma regra de `_keeps`, no banco: filtrar depois do limite esconderia registros.
        kept = and_(
            ClinicalRecordModel.record_class == CHART,
            ClinicalRecordModel.author_user_id == self.user.id,
        )
        if self._can(Capability.RECORD_RESTRICTED):
            kept = or_(
                kept,
                and_(
                    ClinicalRecordModel.record_class == RESTRICTED,
                    ClinicalRecordModel.custodian_user_id == self.user.id,
                ),
            )
        rows = self.db.execute(
            select(ClinicalRecordModel, PatientModel.name)
            .join(PatientModel, PatientModel.id == ClinicalRecordModel.patient_id)
            .where(
                ClinicalRecordModel.institution_id == self.user.institution_id,
                ClinicalRecordModel.status == status,
                kept,
            )
            .order_by(ClinicalRecordModel.updated_at.desc(), ClinicalRecordModel.id.desc())
            .offset(offset)
            .limit(OWN_PAGE)
        )
        return [self.summary(record) | {"patient_name": name} for record, name in rows]

    def create(self, patient_id: int, payload: RecordCreate) -> ClinicalRecordModel:
        if payload.encounter_id is not None:
            encounter = self.db.get(ClinicEncounterModel, payload.encounter_id)
            # Quem atendeu registra mesmo depois que o vínculo temporário termina.
            if (
                encounter is None
                or encounter.institution_id != self.user.institution_id
                or encounter.patient_id != patient_id
                or encounter.practitioner_id != self.user.id
            ):
                raise RecordError("encounter_not_found", "Atendimento não encontrado.")
        elif not self.access.require_patient(self.user, patient_id):
            raise RecordError("patient_not_found", "Paciente não encontrado.")
        template = self._template(payload.template_id)
        if not self._usable(template):
            raise RecordError("template_unavailable", "Este modelo não está disponível para você.")
        record = ClinicalRecordModel(
            institution_id=self.user.institution_id,
            patient_id=patient_id,
            encounter_id=payload.encounter_id,
            template=template,
            template_version=template.published,
            record_class=template.record_class,
            author_user_id=self.user.id,
            custodian_user_id=self.user.id,
            author_name=self.user.name,
            author_profession=self.user.profession,
            author_credential=_credential(self.user),
            status="draft",
            answers={},
            absences={},
        )
        try:
            with self.db.begin_nested():
                self.db.add(record)
                self.db.flush()
        except IntegrityError:
            existing = self.db.scalar(
                select(ClinicalRecordModel).where(
                    ClinicalRecordModel.encounter_id == payload.encounter_id,
                    ClinicalRecordModel.template_id == template.id,
                    ClinicalRecordModel.author_user_id == self.user.id,
                    ClinicalRecordModel.status == "draft",
                )
            )
            if existing is None:
                raise
            return existing
        self._audit_record("created", record)
        return record

    def open(self, record_id: int) -> ClinicalRecordModel:
        record = self._readable(record_id)
        self._audit_record("read", record)
        return record

    def save(self, record_id: int, payload: RecordDraft) -> ClinicalRecordModel:
        record = self._own_draft(record_id, payload.expected_version)
        self._check(record, payload.answers, payload.absences, complete=False)
        self._attach(record, payload.document_ids)
        record.answers, record.absences = payload.answers, payload.absences
        record.version += 1
        record.updated_at = datetime.now(UTC)
        self.db.flush()
        return record

    def sign(self, record_id: int, expected_version: int) -> ClinicalRecordModel:
        record = self._own_draft(record_id, expected_version)
        self._check(record, record.answers, record.absences, complete=True)
        record.author_name = self.user.name
        record.author_profession = self.user.profession
        record.author_credential = _credential(self.user)
        record.signed_at = datetime.now(UTC)
        record.content_sha256 = _record_sha256(record)
        record.status = "signed"
        record.version += 1
        self.db.flush()
        self._audit_record("signed", record, {"sha256": record.content_sha256})
        return record

    def discard(self, record_id: int) -> None:
        record = self._own_draft(record_id)
        record.status = "discarded"
        record.version += 1
        self.db.flush()
        self._audit_record("discarded", record)

    def add(self, record_id: int, payload: AddendumCreate) -> ClinicalRecordModel:
        record = self._readable(record_id)
        if record.status != "signed":
            raise RecordError("record_not_signed", "Assine o registro antes de acrescentar algo.")
        if payload.kind == "correction" and record.author_user_id != self.user.id:
            raise RecordError("only_the_author_corrects", "Só quem assinou corrige. Use um adendo.")
        known = {field.key for field in self._form(record).fields} - self.hidden(record)
        if payload.field_key is not None and payload.field_key not in known:
            raise RecordError("unknown_field", "Este campo não faz parte do registro.")
        item = ClinicalRecordAddendumModel(
            record_id=record.id,
            kind=payload.kind,
            field_key=payload.field_key,
            text=payload.text,
            reason=payload.reason,
            author_user_id=self.user.id,
            author_name=self.user.name,
            created_at=datetime.now(UTC),
        )
        item.content_sha256 = _addendum_sha256(item)
        record.addenda.append(item)
        self.db.flush()
        self._audit_record(payload.kind, record)
        return record

    # Guarda do registro restrito ----------------------------------------------------------

    def custody(self) -> list[dict[str, Any]]:
        """Quantos registros restritos cada pessoa guarda. Sem paciente, título ou conteúdo."""

        rows = self.db.execute(
            select(UserModel, func.count(ClinicalRecordModel.id))
            .join(ClinicalRecordModel, ClinicalRecordModel.custodian_user_id == UserModel.id)
            .where(
                ClinicalRecordModel.institution_id == self.user.institution_id,
                ClinicalRecordModel.record_class == RESTRICTED,
                ClinicalRecordModel.status == "signed",
            )
            .group_by(UserModel.id)
            .order_by(UserModel.name)
        )
        return [
            {
                "user_id": user.id,
                "name": user.name,
                "active": _keeps_records(user),
                "records": count,
            }
            for user, count in rows
        ]

    def transfer_custody(self, payload: CustodyTransfer) -> int:
        origin = self._member(payload.from_user_id)
        target = self._member(payload.to_user_id)
        if origin.id != self.user.id:
            if not self._can(Capability.ORGANIZATION_MANAGE):
                raise RecordError("custody_forbidden", "Só quem guarda os registros os transfere.")
            if _keeps_records(origin):
                raise RecordError(
                    "keeper_is_active", "Quem guarda os registros está em atividade e decide."
                )
        if target.id == origin.id or not _keeps_records(target):
            raise RecordError(
                "invalid_keeper", "Escolha outra pessoa da psicologia, em atividade."
            )
        records = self.db.scalars(
            select(ClinicalRecordModel)
            .where(
                ClinicalRecordModel.institution_id == self.user.institution_id,
                ClinicalRecordModel.record_class == RESTRICTED,
                ClinicalRecordModel.custodian_user_id == origin.id,
                ClinicalRecordModel.status == "signed",
            )
            .with_for_update(of=ClinicalRecordModel)
        ).all()
        for record in records:
            record.custodian_user_id = target.id
            self._audit_record(
                "custody_transferred", record, {"from": origin.id, "to": target.id}
            )
        self.db.flush()
        return len(records)

    # Apresentação -------------------------------------------------------------------------

    def hidden(self, record: ClinicalRecordModel) -> set[str]:
        if self._keeps(record):
            return set()
        return hidden_from(self._form(record), self.user.profession)

    def summary(self, record: ClinicalRecordModel) -> dict[str, Any]:
        return {
            "id": record.id,
            "patient_id": record.patient_id,
            "encounter_id": record.encounter_id,
            "title": record.template.title,
            "record_class": record.record_class,
            "status": record.status,
            "author_name": record.author_name,
            "author_profession": record.author_profession,
            "author_is_me": record.author_user_id == self.user.id,
            "created_at": as_utc(record.created_at),
            "signed_at": as_utc(record.signed_at) if record.signed_at else None,
            "addenda": len(self._addenda(record)),
        }

    def detail(self, record: ClinicalRecordModel) -> dict[str, Any]:
        hidden = self.hidden(record)
        form = self._form(record).model_dump(mode="json")
        for section in form["sections"]:
            section["fields"] = [item for item in section["fields"] if item["key"] not in hidden]
        form["sections"] = [section for section in form["sections"] if section["fields"]]
        return self.summary(record) | {
            "patient_name": self.db.scalar(
                select(PatientModel.name).where(PatientModel.id == record.patient_id)
            ),
            "template_id": record.template_id,
            "version": record.version,
            "form": form,
            "template_version": record.template_version.number,
            "answers": {k: v for k, v in record.answers.items() if k not in hidden},
            "absences": {k: v for k, v in record.absences.items() if k not in hidden},
            "hidden_fields": sorted(hidden),
            "document_ids": [item.document_id for item in record.attachments],
            "addenda_list": self._addenda(record),
            "integrity": self._integrity(record),
            "retention_years": record.template.retention_years,
            "retention_basis": record.template.retention_basis,
        }

    @staticmethod
    def _integrity(record: ClinicalRecordModel) -> str:
        if record.status != "signed":
            return "draft"
        intact = record.content_sha256 == _record_sha256(record) and all(
            item.content_sha256 == _addendum_sha256(item) for item in record.addenda
        )
        return "intact" if intact else "broken"

    def _addenda(self, record: ClinicalRecordModel) -> list[ClinicalRecordAddendumModel]:
        hidden = self.hidden(record)
        return [item for item in record.addenda if item.field_key not in hidden]

    # Acesso -------------------------------------------------------------------------------

    def _keeps(self, record: ClinicalRecordModel) -> bool:
        if record.record_class == RESTRICTED:
            return record.custodian_user_id == self.user.id and self._can(
                Capability.RECORD_RESTRICTED
            )
        return record.author_user_id == self.user.id

    @staticmethod
    def _shared(record: ClinicalRecordModel) -> bool:
        return record.record_class == CHART and record.status == "signed"

    def _find(self, record_id: int, *, lock: bool = False) -> ClinicalRecordModel | None:
        statement = select(ClinicalRecordModel).where(
            ClinicalRecordModel.id == record_id,
            ClinicalRecordModel.institution_id == self.user.institution_id,
        )
        if lock:
            statement = statement.with_for_update(of=ClinicalRecordModel).execution_options(
                populate_existing=True
            )
        return self.db.scalar(statement)

    def _denied(self, record_id: int) -> RecordError:
        self.access.record_denied(
            self.user,
            resource_type="clinical_record",
            resource_id=str(record_id),
            capability=Capability.RECORD_READ.value,
        )
        return _not_found()

    def _readable(self, record_id: int) -> ClinicalRecordModel:
        record = self._find(record_id)
        if record is None or record.status == "discarded":
            raise self._denied(record_id)
        if self._keeps(record) or (
            self._shared(record) and self.access.can_access_patient(self.user, record.patient_id)
        ):
            return record
        raise self._denied(record_id)

    def _own_draft(self, record_id: int, expected: int | None = None) -> ClinicalRecordModel:
        record = self._find(record_id, lock=True)
        if (
            record is None
            or record.author_user_id != self.user.id
            or not self._keeps(record)
            or record.status == "discarded"
        ):
            raise self._denied(record_id)
        if record.status == "signed":
            raise RecordError("record_signed", "O registro já foi assinado. Use um adendo.")
        if expected is not None and record.version != expected:
            raise RecordError(
                "record_changed", "Este rascunho mudou em outra janela. Atualize antes de salvar."
            )
        return record

    # Apoio --------------------------------------------------------------------------------

    @staticmethod
    def _form(record: ClinicalRecordModel) -> RecordForm:
        return RecordForm.model_validate(record.template_version.form)

    def _check(
        self,
        record: ClinicalRecordModel,
        answers: dict[str, Any],
        absences: dict[str, str],
        *,
        complete: bool,
    ) -> None:
        try:
            check_answers(self._form(record), answers, absences, complete=complete)
        except FormAnswerError as exc:
            code = "form_incomplete" if complete else "form_invalid"
            raise RecordError(code, str(exc), exc.problems) from exc

    def _attach(self, record: ClinicalRecordModel, document_ids: list[int]) -> None:
        wanted = set(document_ids)
        new = wanted - {item.document_id for item in record.attachments}
        if new:
            found = set(
                self.db.scalars(
                    select(PatientClinicalDocumentModel.id)
                    .join(PatientModel)
                    .where(
                        PatientClinicalDocumentModel.id.in_(new),
                        PatientClinicalDocumentModel.patient_id == record.patient_id,
                        PatientModel.institution_id == self.user.institution_id,
                    )
                )
            )
            if found != new or not self.access.require_patient(self.user, record.patient_id):
                raise RecordError("unknown_document", "Um dos documentos não é deste paciente.")
        record.attachments = [
            *(item for item in record.attachments if item.document_id in wanted),
            *(ClinicalRecordAttachmentModel(document_id=item) for item in sorted(new)),
        ]

    def _member(self, user_id: int) -> UserModel:
        found = self.db.get(UserModel, user_id)
        if found is None or found.institution_id != self.user.institution_id:
            raise RecordError("member_not_found", "Pessoa não encontrada.")
        return found

    def _can(self, capability: Capability) -> bool:
        return capability in (self.user.capabilities or [])

    def _audit_record(
        self, action: str, record: ClinicalRecordModel, details: dict[str, Any] | None = None
    ) -> None:
        about: dict[str, Any] = {"record_class": record.record_class}
        # A administração lê a auditoria e não deve saber quem tem um registro restrito.
        if record.record_class == CHART:
            about["patient_id"] = record.patient_id
        self._audit(
            f"clinical_record.{action}", "clinical_record", record.id, about | (details or {})
        )

    def _audit(
        self,
        action: str,
        resource_type: str,
        resource_id: int,
        details: dict[str, Any] | None = None,
    ) -> None:
        AuditService(self.db, auto_commit=False).record_action(
            user=self.user,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id),
            status="success",
            details=details or {},
        )
