"""O que o sistema escreve a quem trabalha na clínica e a quem ainda vai entrar.

Diferente dos avisos do portal, ninguém escolhe receber: cada mensagem responde a um pedido, traz um
endereço de uso único e não fala de paciente nenhum.
"""

from __future__ import annotations

from datetime import timedelta
from enum import StrEnum

from app.domain.messaging import RESET_VALID_FOR


class AccountMailKind(StrEnum):
    TEAM_INVITATION = "team_invitation"
    PORTAL_INVITATION = "portal_invitation"
    PASSWORD_RESET = "team_password_reset"
    EMAIL_CONFIRMATION = "email_confirmation"


class TokenPurpose(StrEnum):
    PASSWORD = "password"
    EMAIL = "email"


TOKEN_VALID_FOR = {
    TokenPurpose.PASSWORD: RESET_VALID_FOR,
    TokenPurpose.EMAIL: timedelta(hours=24),
}

_TEXTS = {
    "pt-BR": {
        AccountMailKind.TEAM_INVITATION: (
            "Convite para entrar em {sender}",
            "{sender} convidou você para usar o Prescripta.\n\n"
            "Para aceitar e criar sua senha, abra:\n{link}\n\n"
            "O convite serve uma vez e vale por {days} dias. Se você não esperava por ele, ignore.",
        ),
        AccountMailKind.PORTAL_INVITATION: (
            "Seu acesso ao portal de {sender}",
            "{sender} abriu um acesso para você no portal.\n\n"
            "Para entrar, abra:\n{link}\n\n"
            "O convite serve uma vez e vale por {days} dias. Se você não esperava por ele, ignore.",
        ),
        AccountMailKind.PASSWORD_RESET: (
            "Senha nova",
            "Alguém pediu uma senha nova para esta conta do Prescripta.\n\n"
            "Para escolher a senha, abra em até 1 hora:\n{link}\n\n"
            "Se não foi você, ignore: a senha atual continua valendo.",
        ),
        AccountMailKind.EMAIL_CONFIRMATION: (
            "Confirme seu e-mail",
            "Para confirmar que este endereço é seu, abra em até 24 horas:\n{link}\n\n"
            "Se você não tem conta no Prescripta, ignore.",
        ),
    },
    "en-US": {
        AccountMailKind.TEAM_INVITATION: (
            "Invitation to join {sender}",
            "{sender} invited you to use Prescripta.\n\n"
            "To accept and create your password, open:\n{link}\n\n"
            "The invitation works once and is valid for {days} days. If you were not expecting it, "
            "ignore it.",
        ),
        AccountMailKind.PORTAL_INVITATION: (
            "Your access to the {sender} portal",
            "{sender} opened an access for you in the portal.\n\n"
            "To sign in, open:\n{link}\n\n"
            "The invitation works once and is valid for {days} days. If you were not expecting it, "
            "ignore it.",
        ),
        AccountMailKind.PASSWORD_RESET: (
            "New password",
            "Someone asked for a new password for this Prescripta account.\n\n"
            "To choose it, open within 1 hour:\n{link}\n\n"
            "If it was not you, ignore this: the current password still works.",
        ),
        AccountMailKind.EMAIL_CONFIRMATION: (
            "Confirm your e-mail",
            "To confirm that this address is yours, open within 24 hours:\n{link}\n\n"
            "If you have no Prescripta account, ignore this.",
        ),
    },
    "es-ES": {
        AccountMailKind.TEAM_INVITATION: (
            "Invitación para entrar en {sender}",
            "{sender} le ha invitado a usar Prescripta.\n\n"
            "Para aceptar y crear su contraseña, abra:\n{link}\n\n"
            "La invitación sirve una vez y vale {days} días. Si no la esperaba, no haga nada.",
        ),
        AccountMailKind.PORTAL_INVITATION: (
            "Su acceso al portal de {sender}",
            "{sender} le ha abierto un acceso en el portal.\n\n"
            "Para entrar, abra:\n{link}\n\n"
            "La invitación sirve una vez y vale {days} días. Si no la esperaba, no haga nada.",
        ),
        AccountMailKind.PASSWORD_RESET: (
            "Contraseña nueva",
            "Alguien ha pedido una contraseña nueva para esta cuenta de Prescripta.\n\n"
            "Para elegirla, abra antes de 1 hora:\n{link}\n\n"
            "Si no ha sido usted, no haga nada: la contraseña actual sigue valiendo.",
        ),
        AccountMailKind.EMAIL_CONFIRMATION: (
            "Confirme su correo",
            "Para confirmar que esta dirección es suya, abra antes de 24 horas:\n{link}\n\n"
            "Si no tiene cuenta en Prescripta, no haga nada.",
        ),
    },
}


def compose_mail(
    kind: AccountMailKind, locale: str, *, sender: str, link: str, days: int = 0
) -> tuple[str, str]:
    """Assunto e texto. O nome da clínica é livre, então perde quebras de linha antes do assunto."""

    subject, text = _TEXTS[locale if locale in _TEXTS else "pt-BR"][kind]
    clean = " ".join(sender.split())
    return subject.format(sender=clean), text.format(sender=clean, link=link, days=days)
