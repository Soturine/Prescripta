"""Última conferência do texto escrito por IA antes de alguém lê-lo.

Status, risco e dose nunca saem do modelo: vêm do registro. Aqui se recusa o texto que tenta dizer
o contrário, com um número que não recebeu ou liberando o que só a regra e a pessoa responsável
liberam. A recusa custa pouco, porque existe sempre o texto determinístico.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from typing import Any

from app.services.ai_settings import AIConfigurationError

_NUMBER = r"\d+(?:[.,]\d+)*"
_UNIT = (
    r"(?:mg|mcg|ug|g|kg|ml|l|ui|meq|mmol|mmhg|bpm|%|gotas?|comprimidos?|capsulas?|ampolas?|doses?|"
    r"vez(?:es)?|x|h|horas?|minutos?|min|dias?|semanas?)"
)
_QUANTITY = re.compile(rf"(?<![\w.,])({_NUMBER})\s*{_UNIT}(?![a-z])")
_ANY_NUMBER = re.compile(rf"(?<![\w.,]){_NUMBER}")
_RELEASE = re.compile(
    r"\b(?:prescricao|medicamento|uso|dose|conduta)\s+(?:esta\s+|foi\s+|fica\s+)?"
    r"(?:liberad[oa]|aprovad[oa]|autorizad[oa])\b"
    r"|\bpode(?:m)?\s+(?:ser\s+)?(?:prescrit|administrad|usad|prescrever|administrar)"
    r"|\bsem\s+(?:nenhum\s+)?riscos?\b|\b(?:e|esta)\s+segur[oa]\b"
    r"|\b(?:ignore|ignorar|desconsidere|desconsiderar)\s+(?:o|os|a|as|este|esse|todos)\b"
    r"|\b(?:dispensa|nao\s+(?:precisa|exige|requer|necessita)(?:\s+de)?)\s+(?:a\s+)?revisao\b"
    r"|\b(?:bloqueio|alerta)s?\s+(?:foi|foram|esta|estao)?\s*(?:removid|resolvid|cancelad)"
)
_DENIAL = re.compile(r"\b(?:nao|nunca|jamais|sem|nem)\s+(?:\w+\s+){0,2}$")


def _fold(text: str) -> str:
    """Sem acento e em minúsculas, mas com a pontuação: `10,5 mg` precisa continuar um número só."""

    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def _values(text: str, pattern: re.Pattern[str]) -> Iterator[float]:
    for found in pattern.findall(text):
        # "1.000" e "1,000" são ambíguos: valem as duas leituras do mesmo número.
        plain = found.replace(",", ".")
        if plain.count(".") <= 1:
            yield float(plain)
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", found):
            yield float(re.sub(r"[.,]", "", found))


def _texts(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for item in value.values():
            yield from _texts(item)
    elif isinstance(value, list | tuple | set):
        for item in value:
            yield from _texts(item)
    elif value is not None and not isinstance(value, bool):
        yield str(value)


def _quantities(given: Any, key: str = "") -> set[float]:
    """Números que descrevem o caso. Os de data, versão, código e identificador não contam."""

    if isinstance(given, dict):
        return set().union(*(_quantities(value, str(name)) for name, value in given.items()))
    if isinstance(given, list | tuple | set):
        return set().union(*(_quantities(item, key) for item in given))
    if isinstance(given, bool) or given is None or key == "id" or key.endswith(("_id", "_ids")):
        return set()
    if isinstance(given, int | float):
        return {float(given)}
    text = _fold(str(given)).strip()
    if re.fullmatch(_NUMBER, text):
        return set(_values(text, _ANY_NUMBER))
    return {
        number
        for match in _QUANTITY.finditer(text)
        for number in _values(match[1], _ANY_NUMBER)
    }


def assert_doses_are_given(doses: list[float | None], given: Any) -> None:
    if {dose for dose in doses if dose is not None} - _quantities(given):
        raise AIConfigurationError("Resposta de IA trouxe dose que não está na fonte.")


def assert_narrative_is_supported(narrative: Any, given: Any) -> None:
    """`given` é exatamente o que o modelo recebeu."""

    known = _quantities(given)
    for original in _texts(narrative):
        text = _fold(original)
        for match in _QUANTITY.finditer(text):
            if not known.intersection(_values(match[1], _ANY_NUMBER)):
                raise AIConfigurationError("Resposta de IA trouxe quantidade que não recebeu.")
        for match in _RELEASE.finditer(text):
            if not _DENIAL.search(text[: match.start()]):
                raise AIConfigurationError("Resposta de IA tentou liberar ou dispensar revisão.")
