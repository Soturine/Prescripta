from pydantic import BaseModel, ConfigDict, Field

from app.domain.messaging import ChannelState
from app.domain.user import UserRole
from app.schemas.clinic_schema import UtcDatetime
from app.schemas.organization_schema import SessionUserRead


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=220, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=1)
    mfa_code: str | None = Field(
        default=None,
        max_length=24,
        pattern=r"^([0-9]{6}|[A-Za-z2-7]{4}(-?[A-Za-z2-7]{4}){3})$",
        description="Seis dígitos do aplicativo ou um código de recuperação.",
    )


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: SessionUserRead


class ProviderEntered(BaseModel):
    """`session` vem nula enquanto falta o segundo fator desta conta."""

    mfa_required: bool = False
    session: TokenResponse | None = None


class PasswordConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=200)


class MfaCode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(pattern=r"^[0-9]{6}$")


class PasswordAndCode(PasswordConfirmation):
    code: str = Field(min_length=6, max_length=24)


class PasswordChange(PasswordConfirmation):
    new_password: str = Field(min_length=8, max_length=128)
    code: str | None = Field(
        default=None, min_length=6, max_length=24, description="Exigido com segundo fator ativo."
    )


class SignInOptions(BaseModel):
    """O que a tela de entrada pode oferecer nesta instalação."""

    mail: ChannelState = Field(description="Se o e-mail sai de verdade, é simulado ou está off.")
    password_recovery: bool
    provider: str | None = Field(description="Nome da conta externa, ou nulo se não houver.")


class ProviderStarted(BaseModel):
    authorize_url: str


class ProviderReturn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=4000)


class ProviderLink(BaseModel):
    provider: str | None
    linked: bool
    linked_at: UtcDatetime | None = None
    last_used_at: UtcDatetime | None = None


class PasswordForgotten(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=220)


class MailedToken(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=20, max_length=100)


class PasswordReset(MailedToken):
    new_password: str = Field(min_length=8, max_length=128)


class MfaStatus(BaseModel):
    enabled: bool
    recovery_codes_remaining: int


class MfaEnrollment(BaseModel):
    secret: str = Field(description="Mostrado só nesta resposta.")
    otpauth_uri: str


class RecoveryCodes(BaseModel):
    recovery_codes: list[str] = Field(description="Mostrados só nesta resposta.")


class DemoAccount(BaseModel):
    email: str
    password: str
    role: UserRole
