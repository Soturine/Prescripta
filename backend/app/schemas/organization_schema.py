from datetime import date, datetime
from typing import Annotated
from zoneinfo import available_timezones

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.domain.country import Country
from app.domain.organization import Access, Module, OrganizationKind, OrganizationStatus
from app.domain.user import UserRole
from app.schemas.user_schema import UserRead


def _known_timezone(value: str) -> str:
    if value not in available_timezones():
        raise ValueError("Fuso horário desconhecido.")
    return value


Email = Annotated[str, Field(min_length=5, max_length=220, pattern=r"^[^@\s]+@[^@\s]+$")]
Name = Annotated[str, Field(min_length=2, max_length=160)]
Reason = Annotated[str, Field(min_length=3, max_length=300)]
Locale = Annotated[str, Field(pattern=r"^(pt-BR|en-US|es-ES)$")]
Timezone = Annotated[str, Field(max_length=64), AfterValidator(_known_timezone)]
# O código sai de `token_urlsafe(32)`.
Token = Annotated[str, Field(min_length=43, max_length=43, pattern=r"^[A-Za-z0-9_-]+$")]
MfaInput = Annotated[
    str, Field(max_length=24, pattern=r"^([0-9]{6}|[A-Za-z2-7]{4}(-?[A-Za-z2-7]{4}){3})$")
]


class OrganizationSwitch(BaseModel):
    institution_id: str = Field(min_length=1, max_length=100)


class MembershipRead(BaseModel):
    institution_id: str
    institution_name: str
    role: UserRole
    current: bool


class OrganizationRead(BaseModel):
    """O que qualquer pessoa da organização precisa para a tela se montar."""

    id: str
    name: str
    kind: OrganizationKind
    status: OrganizationStatus
    access: Access
    country: Country
    has_local_catalog: bool = Field(
        description="Falso: o catálogo de medicamentos e as doses do sistema são de outro país."
    )
    timezone: str
    locale: str
    modules: list[Module]
    operates_platform: bool


class SessionUserRead(UserRead):
    """Quem entrou, com a organização em que está agora."""

    organization: OrganizationRead
    email_confirmed: bool = False


class OrganizationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    kind: OrganizationKind | None = None
    country: Country | None = None
    timezone: Timezone | None = None
    locale: Locale | None = None


class CountryRead(BaseModel):
    country: Country
    locale: Locale
    timezone: Timezone
    currency: str
    identifiers: list[str]
    has_local_catalog: bool


class CountryProfilesRead(BaseModel):
    """Pontos de partida do cadastro. Não são parecer jurídico nem foram revistos por autoridade."""

    version: str
    reviewed: bool = False
    items: list[CountryRead]


class PlanUsageRead(BaseModel):
    plan: str
    modules: list[Module]
    limits: dict[str, int]
    usage: dict[str, int]
    trial_ends_on: date | None
    status: OrganizationStatus
    status_reason: str | None
    purge_after: datetime | None


class InvitationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    email: Email
    role: UserRole
    capabilities: list[str] | None = Field(
        default=None, description="Vazio usa o conjunto padrão da profissão."
    )
    specialty_codes: list[str] = Field(default_factory=list, max_length=10)


class InvitationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: str
    role: UserRole
    created_at: datetime
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    mail: str | None = Field(
        default=None, description="Estado do e-mail do convite. Vazio: entregue só pelo endereço."
    )


class InvitationIssued(BaseModel):
    invitation: InvitationRead
    emailed: bool = Field(default=False, description="O convite também vai por e-mail.")
    token: str = Field(description="Aparece só nesta resposta.")


class InvitationToken(BaseModel):
    token: Token


class InvitationAccept(InvitationToken):
    mail_proof: str | None = Field(
        default=None, max_length=64, description="Parte do endereço que só vai no e-mail."
    )
    password: str = Field(min_length=8, max_length=128)
    mfa_code: MfaInput | None = None
    new_password: str | None = Field(
        default=None,
        min_length=8,
        max_length=128,
        description="Exigida quando a senha atual foi escolhida por quem criou a conta.",
    )


class InvitationPreview(BaseModel):
    institution_name: str
    name: str
    email: str
    role: UserRole
    expires_at: datetime


class ConfirmedRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    mfa_code: MfaInput | None = None


class DeletionRequest(ConfirmedRequest):
    reason: Reason


class PlatformOrganizationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(
        pattern=r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$",
        description="Identificador permanente, em letras minúsculas, números e hífen.",
    )
    name: Name
    kind: OrganizationKind
    plan: str = Field(max_length=40)
    modules: dict[str, bool] = Field(default_factory=dict)
    limits: dict[str, int | None] = Field(default_factory=dict)
    country: Country = Country.BR
    timezone: Timezone | None = Field(default=None, description="Vazio usa o do país.")
    locale: Locale | None = Field(default=None, description="Vazio usa o do país.")
    trial_ends_on: date | None = None
    admin_name: Name
    admin_email: Email


class PlatformOrganizationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan: str = Field(max_length=40)
    modules: dict[str, bool] = Field(default_factory=dict)
    limits: dict[str, int | None] = Field(default_factory=dict)
    trial_ends_on: date | None = None


class PlatformStatusChange(BaseModel):
    status: OrganizationStatus
    reason: Reason


class PlatformOrganizationRead(PlanUsageRead):
    """Cadastro, contrato e contagens. Nunca nomes de pacientes nem conteúdo."""

    id: str
    name: str
    kind: OrganizationKind
    country: Country
    locale: Locale
    timezone: Timezone
    access: Access
    created_at: datetime
    module_overrides: dict[str, bool]
    limit_overrides: dict[str, int | None]


class PlatformOrganizationCreated(BaseModel):
    organization: PlatformOrganizationRead
    admin_invitation: InvitationIssued


class PlatformPage(BaseModel):
    items: list[PlatformOrganizationRead]
    total: int


class AdminInvitationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    email: Email


class PlanRead(BaseModel):
    code: str
    modules: list[Module]
    limits: dict[str, int]


class FirstStepRead(BaseModel):
    code: str
    done: bool
