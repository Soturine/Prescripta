"""O que muda de um país para outro no cadastro. Não é regra clínica nem parecer jurídico.

País não é idioma: uma clínica na Espanha pode trabalhar em inglês. O perfil só dá pontos de partida
e diz quais documentos existem. Nenhum documento é obrigatório.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

# Sobe quando um perfil muda. Nenhum perfil foi revisto por autoridade ou advogado do país.
PROFILES_VERSION = "2026.12"
# De onde vêm o catálogo de medicamentos e os limites de dose que acompanham o sistema.
CATALOG_COUNTRY = "BR"


class Country(StrEnum):
    BR = "BR"
    ES = "ES"
    US = "US"
    # Outro país: funciona, sem documento próprio nem moeda sugerida de lá.
    OTHER = "ZZ"


@dataclass(frozen=True)
class CountryProfile:
    country: Country
    locale: str
    timezone: str
    currency: str
    identifiers: tuple[str, ...]

    @property
    def has_local_catalog(self) -> bool:
        return self.country == CATALOG_COUNTRY


ANYWHERE = (
    "internal_record_number",
    "hospital_record_number",
    "insurance_member_number",
    "external_system_id",
    "passport",
)
PROFILES = {
    profile.country: profile
    for profile in (
        CountryProfile(Country.BR, "pt-BR", "America/Sao_Paulo", "BRL", ("CPF", "CNS", *ANYWHERE)),
        # DNI de quem é espanhol, NIE de quem é estrangeiro, CIP do cartão sanitário da comunidade.
        CountryProfile(
            Country.ES, "es-ES", "Europe/Madrid", "EUR", ("DNI", "NIE", "CIP", *ANYWHERE)
        ),
        CountryProfile(Country.US, "en-US", "America/New_York", "USD", ANYWHERE),
        CountryProfile(Country.OTHER, "en-US", "UTC", "USD", ANYWHERE),
    )
}
IDENTIFIER_TYPES = frozenset(name for item in PROFILES.values() for name in item.identifiers)


def profile_of(country: str) -> CountryProfile:
    return PROFILES[Country(country)]


def _digits(value: str, size: int) -> list[int] | None:
    return [int(char) for char in value] if re.fullmatch(rf"[0-9]{{{size}}}", value) else None


def _cpf(value: str) -> bool:
    digits = _digits(value, 11)
    if digits is None or len(set(digits)) == 1:
        return False
    for size in (9, 10):
        total = sum(digit * (size + 1 - place) for place, digit in enumerate(digits[:size]))
        if digits[size] != total * 10 % 11 % 10:
            return False
    return True


def _cns(value: str) -> bool:
    digits = _digits(value, 15)
    return (
        digits is not None
        and digits[0] in {1, 2, 7, 8, 9}
        and sum(digit * (15 - place) for place, digit in enumerate(digits)) % 11 == 0
    )


def _spanish_letter(number: str) -> str:
    return "TRWAGMYFPDXBNJZSQVHLCKE"[int(number) % 23]


def _dni(value: str) -> bool:
    match = re.fullmatch(r"([0-9]{8})([A-Z])", value)
    return match is not None and _spanish_letter(match[1]) == match[2]


def _nie(value: str) -> bool:
    match = re.fullmatch(r"([XYZ])([0-9]{7})([A-Z])", value)
    return match is not None and _spanish_letter(f"{'XYZ'.index(match[1])}{match[2]}") == match[3]


_CHECKS: dict[str, Callable[[str], bool]] = {"CPF": _cpf, "CNS": _cns, "DNI": _dni, "NIE": _nie}


def is_well_formed(identifier_type: str, value: str) -> bool:
    """Confere o dígito quando o documento tem um. Certo na conta não quer dizer que existe."""

    compact = "".join(char for char in value if char.isalnum()).upper()
    check = _CHECKS.get(identifier_type)
    return bool(compact) if check is None else check(compact)
