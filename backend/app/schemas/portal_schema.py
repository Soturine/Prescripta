from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.domain.messaging import Channel, ChannelState, MessageKind, MessageStatus
from app.domain.portal import (
    Relation,
    RequestKind,
    RequestOutcome,
    Scope,
    ShareKind,
    TermKind,
)
from app.schemas.clinic_schema import ScheduleDate, ScheduleInstant, StrictModel, UtcDatetime
from app.schemas.organization_schema import Email, Locale, Timezone, Token

PortalEmail = Annotated[Email, AfterValidator(str.casefold)]
NewPassword = Annotated[str, Field(min_length=8, max_length=128)]


# Lado da clínica ---------------------------------------------------------------------------------


class PortalInvite(StrictModel):
    patient_id: int
    name: str = Field(min_length=2, max_length=160)
    email: PortalEmail
    relation: Relation
    scopes: list[Scope] = Field(default_factory=lambda: list(Scope), max_length=len(Scope))
    basis: str | None = Field(default=None, max_length=300)
    valid_until: ScheduleDate | None = None


class PortalInviteRead(BaseModel):
    token: str
    expires_at: UtcDatetime
    emailed: bool = Field(default=False, description="O convite também vai por e-mail.")


class PortalAccessRead(BaseModel):
    """Quem entra por este paciente, ou foi convidado."""

    id: int
    kind: Literal["link", "invitation"]
    name: str
    email: str
    relation: Relation
    scopes: list[Scope]
    basis: str | None
    valid_until: UtcDatetime | None
    created_at: UtcDatetime
    expires_at: UtcDatetime | None = None
    blocked: bool = False


class PortalSettingsWrite(StrictModel):
    cancel_notice_hours: int = Field(ge=0, le=168)
    contact: str | None = Field(default=None, max_length=300)
    sender_name: str | None = Field(default=None, max_length=60)


class PortalSettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cancel_notice_hours: int
    contact: str | None
    sender_name: str | None


# Lado do paciente --------------------------------------------------------------------------------


class PortalToken(StrictModel):
    token: Token


class PortalInvitationPreview(BaseModel):
    institution_id: str
    institution_name: str
    name: str
    email: str
    relation: Relation
    has_account: bool


class PortalAccept(StrictModel):
    token: Token
    mail_proof: str | None = Field(
        default=None, max_length=64, description="Parte do endereço que só vai no e-mail."
    )
    birth_date: date
    password: str = Field(min_length=8, max_length=128)
    locale: Locale = "pt-BR"


class PortalLogin(StrictModel):
    institution_id: str = Field(min_length=1, max_length=100)
    email: PortalEmail
    password: str = Field(min_length=1, max_length=200)


class PortalDemoAccount(BaseModel):
    institution_id: str
    name: str
    email: str
    password: str


class PortalPasswordChange(StrictModel):
    password: str = Field(min_length=1, max_length=200)
    new_password: NewPassword


class PortalPersonRead(BaseModel):
    patient_id: int
    name: str
    relation: Relation
    scopes: list[Scope]
    valid_until: UtcDatetime | None


class PortalMe(BaseModel):
    # Vai de volta em `X-Portal-Account`: uma aba antiga não age pela conta que entrou depois.
    account_id: int
    name: str
    email: str
    locale: str
    institution_id: str
    institution_name: str
    timezone: str
    contact: str | None
    cancel_notice_hours: int
    password_changed_at: UtcDatetime | None
    password_reset_by_clinic_at: UtcDatetime | None
    read_only: bool
    # Avisos publicados que esta conta ainda não leu. Com algum aberto, os dados não abrem.
    pending_notices: int
    people: list[PortalPersonRead]


class PortalSessionRead(BaseModel):
    id: int
    device: str
    created_at: UtcDatetime
    expires_at: UtcDatetime
    current: bool


class PortalAppointmentRead(BaseModel):
    id: int
    status: str
    version: int
    starts_at: UtcDatetime
    ends_at: UtcDatetime
    timezone: str
    location_name: str
    service_name: str
    practitioner_name: str
    can_confirm: bool
    can_cancel: bool
    # Já passou, com ou sem resposta da clínica.
    is_over: bool
    # Sugestão registrada pelo profissional ao encerrar; ninguém marcou nada.
    return_suggested_on: date | None


class PortalChange(StrictModel):
    expected_version: int = Field(ge=1)


class PortalOption(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class PortalServiceOption(PortalOption):
    duration_minutes: int


class PortalBookingOptions(BaseModel):
    services: list[PortalServiceOption]
    locations: list[PortalOption]


class PortalSlotRead(BaseModel):
    starts_at: UtcDatetime
    practitioner_id: int
    practitioner_name: str


class PortalSlotsRead(BaseModel):
    timezone: str
    slots: list[PortalSlotRead]
    # De onde continuar. A lista tem limite, e parar no meio esconderia horários.
    next_from: date


class PortalBooking(StrictModel):
    service_id: int
    location_id: int
    practitioner_id: int
    starts_at: ScheduleInstant


# Conteúdo liberado -------------------------------------------------------------------------------

Title = Annotated[str, Field(min_length=2, max_length=180), AfterValidator(str.strip)]


class PortalShareCreate(StrictModel):
    """Uma coisa por vez: um documento, um registro assinado ou um texto escrito agora."""

    patient_id: int
    document_id: int | None = None
    record_id: int | None = None
    text: str | None = Field(default=None, min_length=1, max_length=10_000)
    title: Title | None = None
    with_representatives: bool = False
    valid_until: ScheduleDate | None = None
    # Liberação que esta substitui, como a de um registro que ganhou complemento.
    replaces: int | None = None

    @model_validator(mode="after")
    def one_thing(self) -> PortalShareCreate:
        given = [self.document_id, self.record_id, self.text]
        if sum(item is not None for item in given) != 1:
            raise ValueError("Escolha um documento, um registro ou escreva uma orientação.")
        if self.text is not None and (not self.text.strip() or self.title is None):
            raise ValueError("A orientação precisa de título e texto.")
        return self


class PortalShareRead(BaseModel):
    """Para a equipe: o que está liberado, quem vê e o que ficou de fora."""

    id: int
    kind: ShareKind
    title: str
    document_id: int | None
    record_id: int | None
    with_representatives: bool
    shared_by_name: str
    created_at: UtcDatetime
    valid_until: UtcDatetime | None
    first_opened_at: UtcDatetime | None
    viewers: list[str]
    withheld_fields: list[str]
    # Complementos escritos depois da liberação: não aparecem até liberar de novo.
    newer_addenda: int


class PortalAudience(BaseModel):
    """Antes de liberar: quem lerá hoje e, para um registro, o que não sai."""

    patient: list[str]
    others: list[str]
    withheld_fields: list[str]


class PortalReleased(BaseModel):
    """Para quem cuida dos acessos retirar algo sem ler. O título pode ter conteúdo clínico."""

    id: int
    kind: ShareKind
    shared_by_name: str
    created_at: UtcDatetime
    viewers: list[str]


class PortalReleasedAddendum(BaseModel):
    kind: str
    field_key: str | None
    text: str
    author_name: str
    created_at: UtcDatetime


class PortalReleasedRecord(BaseModel):
    form: dict[str, Any]
    answers: dict[str, Any]
    absences: dict[str, str]
    author_name: str
    author_profession: str
    author_credential: str | None
    signed_at: UtcDatetime
    addenda: list[PortalReleasedAddendum]


class PortalSharedItem(BaseModel):
    id: int
    kind: ShareKind
    title: str
    shared_by_name: str
    created_at: UtcDatetime
    valid_until: UtcDatetime | None
    opened: bool


class PortalSharedContent(PortalSharedItem):
    patient_id: int
    text: str | None = None
    record: PortalReleasedRecord | None = None
    # Só quando há arquivo: código que vale poucos minutos, nesta sessão.
    download_code: str | None = None
    outdated: bool = False


# Arquivos enviados -------------------------------------------------------------------------------


class PortalUploadCreate(StrictModel):
    title: Title
    note: str | None = Field(default=None, max_length=500)
    content_base64: str = Field(min_length=8, max_length=14_000_000)


class PortalUploadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    note: str | None
    pages: int
    byte_size: int
    status: Literal["waiting", "accepted", "rejected"]
    created_at: UtcDatetime
    reviewed_at: UtcDatetime | None
    reason: str | None


class PortalUploadReview(PortalUploadRead):
    patient_id: int
    patient_name: str
    sent_by: str


class PortalUploadAccept(StrictModel):
    title: Title
    document_type: str = Field(default="clinical_note", min_length=2, max_length=80)
    document_date: datetime | None = None


class PortalUploadReject(StrictModel):
    reason: str = Field(min_length=3, max_length=300)


# Pedidos sobre os dados --------------------------------------------------------------------------


class PortalRequestCreate(StrictModel):
    kind: RequestKind
    text: str = Field(min_length=3, max_length=2000)


class PortalRequestRead(BaseModel):
    id: int
    kind: RequestKind
    text: str
    created_at: UtcDatetime
    responsible: str | None
    outcome: RequestOutcome | None
    answer: str | None
    answered_by: str | None
    answered_at: UtcDatetime | None


class PortalRequestReview(PortalRequestRead):
    patient_id: int
    patient_name: str
    sent_by: str
    assigned_user_id: int | None


class PortalRequestAssign(StrictModel):
    user_id: int


class PortalRequestAnswer(StrictModel):
    outcome: RequestOutcome
    answer: str = Field(min_length=3, max_length=2000)


# Termos ------------------------------------------------------------------------------------------


class PortalTermText(StrictModel):
    kind: TermKind
    title: Title
    purpose: str = Field(min_length=3, max_length=300)
    body: str = Field(min_length=20, max_length=20_000)


class PortalTermPublish(PortalTermText):
    # A versão em vigor que esta substitui. Sem ela, é um texto novo, mesmo com título igual.
    replaces: int | None = None


class PortalTermRead(PortalTermText):
    id: int
    version: int
    published_at: UtcDatetime
    accepted: bool | None = None
    decided_at: UtcDatetime | None = None


class PortalTermReview(PortalTermText):
    id: int
    version: int
    published_at: UtcDatetime
    retired_at: UtcDatetime | None
    accepted: int
    declined: int


class PortalTermAnswer(BaseModel):
    name: str
    accepted: bool
    created_at: UtcDatetime


class PortalTermDecision(StrictModel):
    accepted: bool


class PortalProfile(BaseModel):
    """Cadastro administrativo. Para mudar, a pessoa pede e a clínica confere."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    birth_date: date | None
    phone: str | None
    email: str | None


class PortalExport(StrictModel):
    password: str = Field(min_length=1, max_length=200)


# Mensagens ---------------------------------------------------------------------------------------

Hour = Annotated[int, Field(ge=0, le=23)]


class PortalPreferencesWrite(StrictModel):
    by_email: bool = False
    by_sms: bool = False
    by_whatsapp: bool = False
    # Com código do país: o fornecedor não adivinha.
    phone: str | None = Field(default=None, pattern=r"^\+[1-9][0-9]{7,14}$")
    timezone: Timezone
    quiet_start: Hour
    quiet_end: Hour
    # Idioma dos avisos. Sem valor, fica o da conta.
    locale: Locale | None = None

    @model_validator(mode="after")
    def phone_for_phone_channels(self) -> PortalPreferencesWrite:
        if (self.by_sms or self.by_whatsapp) and self.phone is None:
            raise ValueError("Informe o telefone para receber por SMS ou WhatsApp.")
        return self


class PortalPreferencesRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    by_email: bool
    by_sms: bool
    by_whatsapp: bool
    phone: str | None
    timezone: str
    quiet_start: int
    quiet_end: int
    email_failed_at: UtcDatetime | None
    phone_failed_at: UtcDatetime | None
    channels: dict[str, ChannelState] = Field(
        default_factory=dict,
        description="Por canal: entrega de verdade, simulação local ou desligado.",
    )


class PortalPasswordForgotten(StrictModel):
    institution_id: str = Field(min_length=1, max_length=100)
    email: PortalEmail


class PortalPasswordReset(StrictModel):
    token: Token
    new_password: NewPassword


class PortalMessageRead(BaseModel):
    """Para a equipe: o que saiu e o que parou. Sem o texto e sem o endereço."""

    id: int
    to: str
    kind: MessageKind
    channel: Channel
    status: MessageStatus
    attempts: int
    problem: str | None
    due_at: UtcDatetime
    created_at: UtcDatetime
    sent_at: UtcDatetime | None
    delivered_at: UtcDatetime | None


class MessageReceipt(StrictModel):
    event_id: str = Field(min_length=1, max_length=200)
    message_ref: str = Field(min_length=1, max_length=200)
    status: Literal["delivered", "failed", "invalid_address"]
