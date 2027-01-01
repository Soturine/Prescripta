"""Contratos do prontuário por profissão: formulário, registro, adendo e guarda."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.domain.user import Profession

Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,59}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


def _without_null(value: Any) -> Any:
    """U+0000 vem em texto copiado de alguns PDFs, não se vê e o PostgreSQL não guarda."""

    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, list):
        return [_without_null(item) for item in value]
    if isinstance(value, dict):
        return {key: _without_null(item) for key, item in value.items()}
    return value


Text = Annotated[
    str,
    BeforeValidator(_without_null),
    StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000),
]
Reason = Annotated[
    str,
    BeforeValidator(_without_null),
    StringConstraints(strip_whitespace=True, min_length=3, max_length=300),
]


class FieldType(StrEnum):
    TEXT = "text"
    LONG_TEXT = "long_text"
    NUMBER = "number"
    DATE = "date"
    YES_NO = "yes_no"
    CHOICE = "choice"
    MULTI_CHOICE = "multi_choice"


class Absence(StrEnum):
    """Por que não há resposta. Nenhum destes motivos equivale a "não"."""

    NOT_ASKED = "not_asked"
    UNKNOWN = "unknown"
    DECLINED = "declined"


class RecordClass(StrEnum):
    # Prontuário: a pessoa atendida tem direito a cópia e a equipe com vínculo pode ler.
    CHART = "chart"
    # Registro documental da psicologia: só quem tem a guarda lê.
    RESTRICTED = "restricted"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FieldOption(_Strict):
    value: Key
    label: Label


class ShowIf(_Strict):
    field: Key
    is_any_of: list[bool | Key] = Field(min_length=1, max_length=30)


class FormField(_Strict):
    key: Key
    label: Label
    type: FieldType
    help: str | None = Field(default=None, max_length=300)
    required: bool = False
    options: list[FieldOption] = Field(default_factory=list, max_length=60)
    unit: str | None = Field(default=None, max_length=20)
    minimum: float | None = Field(default=None, allow_inf_nan=False)
    maximum: float | None = Field(default=None, allow_inf_nan=False)
    show_if: ShowIf | None = None
    # Vazio: todos que podem ler o registro.
    visible_to: list[Profession] = Field(default_factory=list)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        values = [option.value for option in self.options]
        chooses = self.type in {FieldType.CHOICE, FieldType.MULTI_CHOICE}
        if chooses != bool(values) or len(set(values)) != len(values):
            raise ValueError("Só campo de escolha tem opções, e elas não se repetem.")
        limits = [self.minimum, self.maximum]
        if self.type != FieldType.NUMBER and any(x is not None for x in (*limits, self.unit)):
            raise ValueError("Só campo numérico tem limites e unidade.")
        if None not in limits and self.minimum > self.maximum:
            raise ValueError("O mínimo não pode passar do máximo.")
        return self


class FormSection(_Strict):
    key: Key
    title: Label
    fields: list[FormField] = Field(min_length=1, max_length=60)


class RecordForm(_Strict):
    """Definição sem código: só tipos conhecidos e condição sobre uma resposta anterior."""

    sections: list[FormSection] = Field(min_length=1, max_length=30)

    @property
    def fields(self) -> list[FormField]:
        return [field for section in self.sections for field in section.fields]

    @model_validator(mode="after")
    def coherent(self) -> Self:
        sections = [section.key for section in self.sections]
        if len(set(sections)) != len(sections):
            raise ValueError("Duas seções têm a mesma chave.")
        seen: dict[str, FormField] = {}
        for field in self.fields:
            if field.key in seen:
                raise ValueError(f"O campo {field.key} aparece duas vezes.")
            if field.show_if is not None:
                origin = seen.get(field.show_if.field)
                if origin is None:
                    raise ValueError(f"A condição de {field.key} precisa citar um campo anterior.")
                accepted: set[bool | str] = {option.value for option in origin.options}
                if origin.type == FieldType.YES_NO:
                    accepted = {True, False}
                if not set(field.show_if.is_any_of) <= accepted:
                    raise ValueError(f"A condição de {field.key} cita um valor impossível.")
            seen[field.key] = field
        if len(seen) > 200:
            raise ValueError("O formulário passa de 200 campos.")
        return self


class TemplateBase(_Strict):
    title: Label
    # Nulo: qualquer profissão que registra atendimento.
    profession: Profession | None = None
    record_class: RecordClass = RecordClass.CHART
    # A regra de guarda é da organização. Nulo significa que ela ainda não decidiu.
    retention_years: int | None = Field(default=None, ge=1, le=100)
    retention_basis: str | None = Field(default=None, max_length=200)


class TemplateCreate(TemplateBase):
    form: RecordForm


class TemplateFromStarter(_Strict):
    starter: Key


class TemplateDraft(_Strict):
    form: RecordForm
    # Hash da versão que a pessoa abriu para editar; se outra pessoa gravou depois, a API recusa.
    based_on: str = Field(min_length=64, max_length=64)


class PackTemplate(_Strict):
    """Sem prazo de guarda: quem decide é a organização que recebe."""

    title: Label
    profession: Profession | None = None
    record_class: RecordClass = RecordClass.CHART
    form: RecordForm


class PackAbout(_Strict):
    id: str = Field(pattern=r"^[a-z0-9-]+(\.[a-z0-9-]+)+$", max_length=120)
    version: str = Field(pattern=r"^\d{1,4}\.\d{1,4}\.\d{1,4}$")
    name: Label
    publisher: Label
    license: str = Field(min_length=1, max_length=60)
    locale: Literal["pt-BR", "en-US", "es-ES"]
    description: str | None = Field(default=None, max_length=600)


class TemplatePack(PackAbout):
    """Modelos em um arquivo, sem código. Campo desconhecido é recusado, não ignorado."""

    format: Literal["prescripta.pack/1"]
    templates: list[PackTemplate] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def distinct(self) -> Self:
        titles = [template.title for template in self.templates]
        if len(set(titles)) != len(titles):
            raise ValueError("Dois modelos do pacote têm o mesmo nome.")
        return self


class PackExport(PackAbout):
    template_ids: list[int] = Field(min_length=1, max_length=40)


class RetentionUpdate(_Strict):
    retention_years: int | None = Field(ge=1, le=100)
    retention_basis: str | None = Field(default=None, max_length=200)


class TemplateVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    number: int
    status: Literal["draft", "published"]
    form: RecordForm
    form_sha256: str
    published_at: datetime | None


class TemplateRead(TemplateBase):
    model_config = ConfigDict(from_attributes=True, extra="ignore")

    id: int
    active: bool
    published: TemplateVersionRead | None
    draft: TemplateVersionRead | None


class StarterRead(TemplateBase):
    key: Key
    form: RecordForm


class RecordCreate(_Strict):
    template_id: int
    encounter_id: int | None = None


class RecordDraft(_Strict):
    answers: Annotated[dict[Key, Any], BeforeValidator(_without_null)] = Field(max_length=200)
    absences: dict[Key, str] = Field(default_factory=dict, max_length=200)
    document_ids: list[int] = Field(default_factory=list, max_length=20)
    expected_version: int = Field(ge=1)


class RecordSign(_Strict):
    expected_version: int = Field(ge=1)


class AddendumCreate(_Strict):
    kind: Literal["addendum", "correction"]
    field_key: Key | None = None
    text: Text
    reason: Reason | None = None

    @model_validator(mode="after")
    def explained(self) -> Self:
        if self.kind == "correction" and self.reason is None:
            raise ValueError("A correção precisa dizer o motivo.")
        return self


class CustodyTransfer(_Strict):
    from_user_id: int
    to_user_id: int
    reason: Reason


class AddendumRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    field_key: str | None
    text: str
    reason: str | None
    author_name: str
    created_at: datetime


class RecordSummary(BaseModel):
    id: int
    patient_id: int
    encounter_id: int | None
    title: str
    record_class: RecordClass
    status: Literal["draft", "signed", "discarded"]
    author_name: str
    author_profession: Profession
    author_is_me: bool
    created_at: datetime
    signed_at: datetime | None
    addenda: int


class OwnRecordRead(RecordSummary):
    patient_name: str


class RecordFormRead(BaseModel):
    """O que quem lê pode ver. Fica vazio quando todos os campos são reservados."""

    sections: list[FormSection]


class RecordRead(RecordSummary):
    patient_name: str
    template_id: int
    version: int
    form: RecordFormRead
    template_version: int
    answers: dict[str, Any]
    absences: dict[str, str]
    # Campo que existe e que quem lê não pode ver. Diferente de campo sem resposta.
    hidden_fields: list[str]
    document_ids: list[int]
    addenda_list: list[AddendumRead]
    integrity: Literal["draft", "intact", "broken"]
    retention_years: int | None
    retention_basis: str | None


class CustodyRead(BaseModel):
    user_id: int
    name: str
    # Continua na organização e ainda pode ler o que guarda.
    active: bool
    records: int


class CustodyTransferred(BaseModel):
    moved: int
