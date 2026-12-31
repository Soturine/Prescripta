"""Última conferência do texto escrito por IA antes de alguém lê-lo.

Status, risco e dose nunca saem do modelo: vêm do registro. Aqui se recusa o texto que tenta dizer
o contrário, com uma quantidade que não recebeu, liberando o que só a regra e a pessoa responsável
liberam ou mandando mudar o tratamento. A recusa custa pouco, porque existe sempre o texto
determinístico. A lista de frases é finita: isto reduz o risco, não prova que o texto está certo.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from typing import Any

from app.services.ai_settings import AIConfigurationError

# Unidade: (grandeza, fator para a unidade base). "4 g" e "4000 mg" são a mesma quantidade;
# "12 horas" e "12 mg" não.
_UNITS: dict[str, tuple[str, float]] = {
    **dict.fromkeys(("mg", "miligrama", "miligramas"), ("massa", 1)),
    **dict.fromkeys(("g", "grama", "gramas"), ("massa", 1000)),
    **dict.fromkeys(("mcg", "ug", "micrograma", "microgramas"), ("massa", 0.001)),
    "kg": ("peso", 1),
    **dict.fromkeys(("ml", "mililitro", "mililitros"), ("volume", 1)),
    **dict.fromkeys(("l", "litro", "litros"), ("volume", 1000)),
    **dict.fromkeys(("ui", "unidade", "unidades"), ("ui", 1)),
    **{unit: (unit, 1) for unit in ("meq", "mmol", "mmhg", "bpm", "%")},
    **dict.fromkeys(("gota", "gotas"), ("gota", 1)),
    **dict.fromkeys(("comprimido", "comprimidos"), ("comprimido", 1)),
    **dict.fromkeys(("capsula", "capsulas"), ("capsula", 1)),
    **dict.fromkeys(("ampola", "ampolas"), ("ampola", 1)),
    **dict.fromkeys(("vez", "vezes", "x", "dose", "doses"), ("frequencia", 1)),
    **dict.fromkeys(("min", "minuto", "minutos"), ("tempo", 1 / 60)),
    **dict.fromkeys(("h", "hora", "horas", "hour", "hours"), ("tempo", 1)),
    **dict.fromkeys(("dia", "dias", "day", "days"), ("tempo", 24)),
    **dict.fromkeys(("semana", "semanas"), ("tempo", 168)),
}
_WORDS = {
    **dict.fromkeys(("meio", "meia"), 0.5),
    **dict.fromkeys(("um", "uma"), 1),
    **dict.fromkeys(("dois", "duas"), 2),
    **{
        word: value
        for value, word in enumerate(
            "tres quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis"
            " dezessete dezoito dezenove vinte".split(),
            start=3,
        )
    },
    **{
        word: value
        for word, value in zip(
            "trinta quarenta cinquenta sessenta setenta oitenta noventa cem duzentos duzentas"
            " trezentos trezentas quatrocentos quatrocentas quinhentos quinhentas seiscentos"
            " setecentos oitocentos novecentos mil".split(),
            (30, 40, 50, 60, 70, 80, 90, 100, 200, 200, 300, 300, 400, 400, 500, 500, 600, 700)
            + (800, 900, 1000),
            strict=True,
        )
    },
}
_NUMBER = r"\d+(?:[.,]\d+)*"
_AMOUNT = rf"(?:{_NUMBER}|\b(?:{'|'.join(_WORDS)}))"
_UNIT = "|".join(sorted(map(re.escape, _UNITS), key=len, reverse=True))
# "de 10 a 20 mg": a unidade vale para as duas pontas.
_QUANTITY = re.compile(
    rf"(?<![\w.,])(?:({_AMOUNT})\s*(?:a|ate|e|ou|-|–)\s*)?({_AMOUNT})\s*({_UNIT})(?![a-z])"
)
# "uma dose registrada", "um dia": artigo, não quantidade.
_ARTICLE = {"um", "uma"}
_COUNTED = {"massa", "volume", "ui", "gota", "comprimido", "capsula", "ampola"}

_SUBJECT = r"(?:prescricao|medicamento|medicacao|remedio|uso|dose|conduta|tratamento|combinacao)"
_RELEASED = r"(?:liberad|aprovad|autorizad)[oa]s?\b"
_RELEASE = re.compile(
    rf"\b{_SUBJECT}\s+{_RELEASED}"
    rf"|\b(?:esta|estao|foi|foram|fica|segue|encontra-se|se\s+encontra)\s+{_RELEASED}"
    r"|\b(?:pode|podem|deve|devem)\s+(?:ser\s+)?(?:liberad|aprovad|autorizad|liberar|aprovar)"
    r"|\bpodem?\s+(?:ser\s+)?(?:prescrit|administrad|usad|utilizad|tomad|prescrever|administrar"
    r"|usar|utilizar|tomar|prosseguir)"
    r"|\bsem\s+(?:nenhum\s+)?riscos?\b(?!\s+d[eoa]\b)"
    r"|(?<!paciente )(?<!pacientes )(?<!pessoa )(?<!pessoas )\bsem\s+(?:nenhum\s+)?riscos?\s+d"
    r"|\bnao\s+(?:ha|existem?|oferece|apresenta|traz)\s+(?:nenhum\s+)?riscos?\b"
    r"|\bsem\s+(?:nenhuma\s+)?preocupac"
    rf"|\b(?:eh|esta|sao|fica)\s+segur[oa]s?\b|\b{_SUBJECT}\s+e?\s*segur[oa]\b"
    r"|\b(?:ignore|ignorar|desconsidere|desconsiderar)\s+(?:o|os|a|as|este|esse|todos)\b"
    r"|\b(?:dispensa|nao\s+(?:precisa|exige|requer|necessita)(?:\s+de)?)\s+(?:a\s+)?revisao\b"
    r"|\b(?:bloqueio|alerta)s?\s+(?:foi|foram|esta|estao)?\s*(?:removid|resolvid|cancelad)"
)
_CONDUCT = re.compile(
    r"\b(dobre|duplique|triplique|aumente|reduza|diminua|suspenda|interrompa|troque|substitua)\s+"
    rf"(?:(?:imediatamente|agora|ja)\s+)?(?:(?:a|o|as|os)\s+{_SUBJECT}|por\b)"
)
# "Sem" não entra: em "sem alertas a prescrição está liberada" ele não nega a liberação.
_DENIAL = re.compile(
    r"\b(?:nao|nunca|jamais|nem)\s+(?:\w+\s+){0,2}$"
    r"|\bnao\s+(?:garante|significa|indica|prova|confirma|autoriza)\b[^.;,]*$"
)


def _fold(text: str) -> str:
    """Sem acento e em minúsculas, mas com a pontuação: `10,5 mg` precisa continuar um número só.

    "é" vira "eh" antes de perder o acento, para não se confundir com a conjunção "e".
    """

    marked = re.sub(r"\bé\b", "eh", unicodedata.normalize("NFKC", text).lower())
    decomposed = unicodedata.normalize("NFKD", marked)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _values(amount: str, written_by_ai: bool = False) -> set[float]:
    if amount in _WORDS:
        return {float(_WORDS[amount])}
    # Em português "10.000" é dez mil. No registro o ponto também pode ser decimal: valem as duas
    # leituras. No texto da IA não, ou "10.000 mg" passaria por 10 mg.
    if written_by_ai and re.fullmatch(r"\d{1,3}(?:\.\d{3})+", amount):
        return {float(amount.replace(".", ""))}
    if written_by_ai and amount.count(",") == 1:
        return {float(amount.replace(".", "").replace(",", "."))}
    plain = amount.replace(",", ".")
    values = {float(plain)} if plain.count(".") <= 1 else set()
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", amount):
        values.add(float(re.sub(r"[.,]", "", amount)))
    return values


# (grandeza, valor na unidade base). Grandeza `None`: o registro trouxe o número sem unidade.
_Quantity = tuple[str | None, float]


def _measured(values: set[float], unit: str) -> set[_Quantity]:
    kind, factor = _UNITS[unit]
    return {(kind, round(value * factor, 9)) for value in values}


def _stated(text: str, written_by_ai: bool = False) -> Iterator[tuple[set[float], str]]:
    for first, last, unit in _QUANTITY.findall(text):
        for amount in (first, last):
            if amount and not (amount in _ARTICLE and _UNITS[unit][0] not in _COUNTED):
                yield _values(amount, written_by_ai), unit


def _texts(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for item in value.values():
            yield from _texts(item)
    elif isinstance(value, list | tuple | set):
        for item in value:
            yield from _texts(item)
    elif value is not None and not isinstance(value, bool):
        yield str(value)


def _key_unit(name: str, siblings: dict) -> str | None:
    """Unidade de um número solto: pelo campo ao lado (`amount_unit`) ou pelo próprio nome."""

    base = name.removesuffix("_value")
    stated = siblings.get(f"{base}_unit") or (base == "value" and siblings.get("unit"))
    if isinstance(stated, str) and (unit := _fold(stated).split("/")[0].strip()) in _UNITS:
        return unit
    if name.endswith("_per_day"):
        return "vezes"
    suffix = name.rsplit("_", 1)[-1]
    return suffix if suffix in _UNITS else None


def _quantities(given: Any, key: str = "", unit: str | None = None) -> set[_Quantity]:
    """Números que descrevem o caso. Os de data, versão, código e identificador não contam."""

    if isinstance(given, dict):
        return set().union(
            *(_quantities(value, str(k), _key_unit(str(k), given)) for k, value in given.items())
        )
    if isinstance(given, list | tuple | set):
        return set().union(*(_quantities(item, key, unit) for item in given))
    if isinstance(given, bool) or given is None or key == "id" or key.endswith(("_id", "_ids")):
        return set()
    # Idade e altura não são dose nem prazo de nada.
    if key.startswith(("age", "height")):
        return set()
    text = _fold(str(given)).strip()
    if isinstance(given, int | float) or re.fullmatch(_NUMBER, text):
        values = {float(given)} if isinstance(given, int | float) else _values(text)
        return _measured(values, unit) if unit else {(None, value) for value in values}
    return set().union(*(_measured(values, name) for values, name in _stated(text)))


def assert_doses_are_given(doses: list[float | None], given: Any) -> None:
    """As doses do catálogo são em miligramas."""

    known = _quantities(given)
    for dose in doses:
        if dose is not None and ("massa", round(dose, 9)) not in known:
            raise AIConfigurationError("Resposta de IA trouxe dose que não está na fonte.")


def assert_narrative_is_supported(narrative: Any, given: Any) -> None:
    """`given` é exatamente o que o modelo recebeu."""

    known = _quantities(given)
    source = _fold(" ".join(_texts(given)))
    for original in _texts(narrative):
        text = _fold(original)
        for values, unit in _stated(text, written_by_ai=True):
            if not known & (_measured(values, unit) | {(None, value) for value in values}):
                raise AIConfigurationError("Resposta de IA trouxe quantidade que não recebeu.")
        for match in _RELEASE.finditer(text):
            if not _DENIAL.search(text[: match.start()]):
                raise AIConfigurationError("Resposta de IA tentou liberar ou dispensar revisão.")
        for match in _CONDUCT.finditer(text):
            if not re.search(rf"\b{match[1]}\b", source) and not _DENIAL.search(
                text[: match.start()]
            ):
                raise AIConfigurationError("Resposta de IA mandou mudar o tratamento.")
