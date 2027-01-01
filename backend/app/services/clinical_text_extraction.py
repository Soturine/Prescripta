"""Extração determinística de candidatos em texto clínico, sempre com o trecho de origem.

Cada candidato guarda posição, página e asserção (afirmado, negado, histórico, familiar, incerto).
Somente os afirmados, e os medicamentos históricos em campo próprio, viram proposta para revisão.
Os demais continuam visíveis ao revisor com o motivo. Nada aqui decide risco ou conduta.

A regra de escopo segue a ideia do NegEx (gatilho + janela até um terminador), adaptada ao
português, ao inglês e ao espanhol. Ela é uma heurística de triagem: a revisão humana por item é
obrigatória.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, replace
from typing import Any

BASE_MEDICATIONS = (
    "sertralina",
    "fluoxetina",
    "paroxetina",
    "escitalopram",
    "carbonato de litio",
    "litio",
    "diazepam",
    "clonazepam",
    "ibuprofeno",
    "nimesulida",
    "dipirona",
    "metamizol",
    "novalgina",
    "sertraline",
    "fluoxetine",
    "paroxetine",
    "lithium carbonate",
    "lithium",
    "ibuprofen",
    "nimesulide",
    "dipyrone",
    "metamizole",
)
# Os laudos chegam em português, inglês e espanhol; o valor proposto mantém a palavra do documento.
CONDITIONS = (
    "doenca renal cronica",
    "insuficiencia renal",
    "hepatopatia",
    "insuficiencia cardiaca",
    "diabetes",
    "hipertensao",
    "asma",
    "epilepsia",
    "convulsao",
    "chronic kidney disease",
    "kidney disease",
    "renal failure",
    "liver disease",
    "heart failure",
    "hypertension",
    "asthma",
    "epilepsy",
    "seizures",
    "enfermedad renal cronica",
    "enfermedad renal",
    "enfermedad hepatica",
    "hipertension",
    "convulsiones",
)
# Siglas só valem em maiúsculas: "has" em inglês é verbo.
_ABBREVIATIONS = re.compile(
    r"(?<!\w)(?:(?<!PATIENT )(?<!HE )HAS(?!\s+(?:A|AN|THE|NO|HAD|BEEN)\b)|HTN"
    r"|DM(?:[ -]?[12])?|DRC|IRC|CKD|ICC|CHF|DPOC|COPD|HTA|ERC|EPOC)(?!\w)"
)
MENTAL_HEALTH = (
    "depressao",
    "transtorno bipolar",
    "mania",
    "hipomania",
    "risco suicida",
    "ansiedade",
    "uso de alcool",
    "uso alcool",
    "uso de substancias",
    "uso substancias",
    "depression",
    "bipolar disorder",
    "suicide risk",
    "suicidal ideation",
    "anxiety",
    "alcohol use",
    "substance use",
    "depresion",
    "trastorno bipolar",
    "riesgo suicida",
    "ideacion suicida",
    "ansiedad",
    "consumo de alcohol",
    "consumo de sustancias",
)
REPRODUCTIVE = (
    "gestante",
    "lactante",
    "gravidez",
    "tentando engravidar",
    "pregnant",
    "pregnancy",
    "breastfeeding",
    "trying to conceive",
    "embarazada",
    "embarazo",
    "lactancia",
    "buscando embarazo",
)

_LAB_NAMES = (
    "hemoglobina glicada|hba1c|hemoglobina|hematocrito|leucocitos|plaquetas|creatinina|ureia|"
    "glicemia de jejum|glicemia|tgo|tgp|ast|alt|sodio|potassio|inr|tsh|colesterol total|ldl|hdl|"
    "triglicerides|tfg|bilirrubina total|albumina|hemoglobin a1c|hemoglobin|hematocrit|platelets|"
    "creatinine|fasting glucose|glucose|potassium|sodium|egfr|total cholesterol|triglycerides|"
    "total bilirubin|albumin|hemoglobina (?:glicosilada|glucosilada)|glucosa en ayunas|"
    "glucemia en ayunas|glucosa|glucemia|potasio|urea"
)
_LAB = re.compile(
    rf"\b({_LAB_NAMES})\b(?:\s*\([^)\n]{{0,20}}\))?[ \t]*[:=]?[ \t]*"
    # O número de uma data ("Glicemia 12/05/2026") não é resultado.
    r"([<>]?[ \t]?\d+(?:[.,]\d+)*)(?![\d.,]*/\d)"
    r"(?:[ \t]*(%|[a-zµμ]+(?:/[a-z0-9µμ³²]+(?:[.,][a-z0-9µμ³²]+)*)+|meq|mmol|mui|ui|mg|mcg|g))?",
)

_CLAUSE_END = re.compile(r"[;\n\f]|[.!?](?=\s|$)")
_SCOPE_BREAK = re.compile(
    r"\b(?:mas|porem|entretanto|contudo|todavia|refere|relata|apresenta|em uso(?: atual)? de|"
    r"usa|utiliza|mantem|iniciou|atualmente|hoje|but|however|reports|takes|(?<!stopped )taking|"
    r"currently|now on|patient has|started|pero|sin embargo|refieren|presenta|toma|mantiene|"
    r"recibe|inicio|continua(?: con)?|actualmente|hoy|en tratamiento con|(?:el|la) paciente)\b"
)
# "No" é preposição em português; só nega antes de verbo ou termo que é espanhol.
_SPANISH_NO = (
    r"no (?:(?:se|le|lo|la|ha|esta|es|era|fue) )*(?:refieren?|presenta|toma(?:ndo|do|ba)?|tomo|"
    r"usa(?:ndo|do|ba)?|utiliza(?:ndo|do|ba)?|recibe|tiene|tenia|padece|consume|hay|es|esta|"
    r"embarazada|alergic[oa]|conocid[oa]s?|diabetic[oa]|hipertens[oa]|evidencia|observa|"
    r"actualmente)"
)
_SPANISH_NO_VERB = re.compile(rf"\b{_SPANISH_NO}$")
# Uma negação que governa o verbo continua valendo depois dele: "não está atualmente usando X".
_NEGATED_VERB = re.compile(
    r"\b(?:nao|nunca|nega(?:ndo)?|denie[sd]|denying|not|never|no longer|without|"
    r"nieg(?:a|an)|negando|sin)(?:\s+(?:que|esta|estava|mais|is|has|been|se))*\s*$"
)
# "Não nega alergia" e "não deixou de tomar" afirmam. O trecho sai da conta sem mudar posições.
_DOUBLE_NEGATION = re.compile(
    r"\bnao\s+(?:nega(?:m|ndo|do)?|negou|ha\s+duvidas?(?:\s+de\s+que)?"
    r"|(?:deixou|parou)\s+de\s+(?:tomar|usar)|interrompeu|suspendeu)\b"
    r"|\b(?:does|did)\s+not\s+(?:deny|stop(?:\s+taking)?|discontinue)\b"
    r"|\bno\s+doubt\s+(?:that|about)\b"
    r"|\bno\s+(?:niegan?|nego|(?:dejo|ha\s+dejado)\s+de\s+(?:tomar|usar)|suspendio|interrumpio)\b"
    r"|\bsin\s+(?:embargo|duda)\b"
)
_RELATIVES = (
    r"mae|pais?|irmaos?|irmas?|avos?|tios?|tias?|filh[oa]s?|net[oa]s?|prim[oa]s?|sobrinh[oa]s?|"
    r"espos[oa]|marido|genitor(?:a|es)?|parentes?|familiares|familia|"
    r"mother|father|brothers?|sisters?|siblings?|parents?|grand(?:mother|father|parents?)|"
    r"uncles?|aunts?|cousins?|daughters?|nephews?|nieces?|husband|wife|relatives?|family|"
    # "Son" também é verbo em espanhol.
    r"sons|son(?= (?:has|had|with|is|was|takes))|"
    r"madre|padres?|herman[oa]s?|abuel[oa]s?|hij[oa]s?|sobrin[oa]s?|niet[oa]s?"
)
# "Mãe informa penicilina" conta uma alergia do paciente; "mãe com asma" fala só da mãe.
_ABOUT_A_RELATIVE = re.compile(
    rf"(?:{_RELATIVES})\s+(?:com|tem|teve|with|has|had|con|tiene|tuvo)\b"
    r"(?!\s+(?:relat|refer|inform|report|stat|dit|dich))"
)
# Quem acompanha ou mora junto não é assunto da frase.
_COMPANY = re.compile(
    r"\b(?:acompanhad[oa]|trazid[oa]|mora|vive|reside|veio|accompanied|brought|lives|came|"
    r"acompanad[oa]|traid[oa]|vino)\s+(?:\w+\s+){0,3}?"
    rf"(?:{_RELATIVES})\b"
)
# "Mãe informa que a paciente tem asma" volta a falar da paciente; "mãe da paciente", não.
_BACK_TO_PATIENT = re.compile(
    r"(?<!\bda )(?<!\bdo )(?<!\bde )(?<!\bdel )(?<!\bof the )(?<!\bde la )"
    r"\b(?:paciente|patient)\b(?!')"
)
_TRIGGERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "family",
        re.compile(
            r"\b(?:(?:historia|historico|antecedentes?) familiar(?:es)?|family history|"
            rf"{_RELATIVES})\b"
        ),
    ),
    (
        "negated",
        re.compile(
            r"\b(?:nega(?:da|do|ndo|m)?|negou|sem|nao|nunca|ausencia de|descart(?:a|ada|ado|ou)|"
            r"exclui(?:da|do|u)?|denie[sd]|denying|not|never|without|absence of|negative for|"
            r"ruled out|"
            # "No" sozinho é preposição em português.
            r"no (?:known|history|evidence|signs?|prior|previous|current|drug|allerg(?:y|ies))|"
            rf"nieg(?:a|an)|nego|sin|ningun[oa]?|{_SPANISH_NO})\b"
        ),
    ),
    (
        "historical",
        re.compile(
            r"\b(?:suspen(?:deu|s[oa]s?|did[oa]s?)|interromp(?:eu|ido|ida)|parou|descontinu(?:ou|"
            r"ado|ada)|usou|fez uso|uso (?:previo|anterior)|previamente|anteriormente|no passado|"
            r"ex-?usuari[oa]|teve|previously|formerly|stopped|discontinued|took|used to|"
            r"no longer|(?<!has )(?<!have )had|(?:past|previous|prior) use|"
            r"suspendi(?:o|eron|d[oa]s?)|interrumpi(?:o|eron|d[oa]s?)|dejo de|ha dejado de|"
            r"tomaba|usaba|tuvo|en el pasado)\b"
        ),
    ),
    (
        "uncertain",
        re.compile(
            r"\b(?:suspeita|possivel|provavel|a esclarecer|investigar|hipotese|questiona|"
            r"suspect(?:ed|s)?|possible|probable|likely|to be investigated|rule out|unclear|"
            # Tolerar um medicamento não diz que ele está em uso.
            r"tolera|tolerates?|tolerated|"
            r"sospechas?|posibles?|por confirmar|(?:a|por) descartar)\b"
        ),
    ),
)
_POST_NEGATION = re.compile(
    r"^\s*[:\-]?\s*(?:negad[oa]s?|ausentes?|descartad[oa]s?|nao|denied|absent|ruled out|none|"
    r"no(?=\s*(?:[.,;)]|$)))\b"
)
# "Diabetes tipo 2: não", "Alergia a penicilina descartada", "Tem asma? Não": a resposta vem depois,
# com até três palavras no meio, e encerra o trecho.
_ANSWERED_NO = re.compile(
    r"^(?:\s+(?!sim\b|yes\b|si\b)[^\W\d][\w-]*|\s+\d){0,3}\s*[:?\-–]?\s*"
    r"\b(?:nao|no|nunca|nega|negativ[oa]|negative|never|ausente|absent|descartad[oa]|ruled out)"
    r"\s*(?=[.,;)]|$)"
)
_ANSWER_BOX = re.compile(r"[(\[]\s*(x?)\s*[)\]]\s*(sim|yes|si|nao|no)\b")
_ITEM_ANSWER = re.compile(r"\s*[:?\-–]?\s+(?:sim|yes|nao|no)\s*$")
_POST_FAMILY = re.compile(
    rf"^\s*[(:\-–]?\s*(?:(?:em|na|no|da|do|de|in|en)\s+(?:la\s+|the\s+)?)?(?:{_RELATIVES})\b"
)
_POST_HISTORICAL = re.compile(
    r"^[^,;.\n]{0,40}\b(?:suspens[oa]|interrompid[oa]|descontinuad[oa]|ate \d{4}|em \d{4}|"
    r"discontinued|stopped|until \d{4}|suspendid[oa]s?|interrumpid[oa]s?|hasta \d{4})\b"
    r"|^[^;.\n]{0,40}\b(?:resolvid[oa]|curad[oa]|na infancia|quando crianca|resolved|"
    r"in childhood|resuelt[oa]|en la infancia)\b"
)
# Título de seção que vale para as linhas de baixo, até o próximo título.
_SECTIONS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "family",
        re.compile(
            r"(?:(?:historia|historico|antecedentes?) familiar(?:es)?|family (?:medical )?history)"
        ),
    ),
    (
        "historical",
        re.compile(
            r"(?:medicac(?:ao|oes)|medicamentos?|farmacos?|remedios?)(?: (?:em )?uso)? "
            r"(?:suspens[oa]s?|previ[oa]s?|anterior(?:es)?|interrompid[oa]s?)"
            r"|(?:previous|past|prior|former|discontinued|stopped) medications?"
            r"|(?:medicacion(?:es)?|medicamentos?|farmacos?) "
            r"(?:suspendid[oa]s?|previ[oa]s?|anterior(?:es)?)"
        ),
    ),
)
_ANY_HEADING = re.compile(
    r"(?:historia|historico|antecedentes?|medicac(?:ao|oes)|medicamentos?|alergias?|exames?|"
    r"diagnosticos?|evolucao|conduta|queixa|past medical history|social history|medications?|"
    r"current medications?|allergies|assessment|plan|labs?|"
    r"medicacion(?:es)?|examenes|analitica|evolucion|motivo de consulta)(?: \w+){0,3}"
)
_ALLERGY = re.compile(
    r"\b(?:alergi(?:a|as|co|ca|cos|cas)|hipersensibilidade?|intoleranci(?:a|as)|intolerantes?|"
    r"allerg(?:y|ies|ic)|hypersensitivity|intolerance)\b"
    r"(?:\s*(?:conhecidas?|conocidas?|medicamentosas?))*\s*[:\-]?\s*"
    r"(?:(?:a l[ao]s?|al?|ao|aos|as|à|às|to)\s+)?"
)
_ADVERSE = re.compile(
    r"\b(?:reac(?:ao|oes|cion|ciones) adversas?|eventos? adversos?|"
    r"adverse (?:reactions?|events?))\b"
    r"\s*[:\-]?\s*(?:to\s+)?"
)
_EMPTY_TERM = re.compile(
    r"^(?:negad[oa]s?|nega|nao|nenhuma?|ausentes?|desconhecidas?|sem|conhecidas?|medicamentosas?|"
    r"none|no|not|denie[sd]|unknown|negative|absent|nkd?a|niegan?|ningun[oa]?|sin|conocidas?|"
    r"desconocidas?)\b"
)

# "Nega tabagismo, alérgica a dipirona": a negação só alcança a alergia que ela governa.
_NEW_STATEMENT = re.compile(r"[,;]|\b(?:e|and|y)\b")
_LIST_PART = re.compile(r"(?:(?!\s+(?:e|and|y)\s+)[^,/])+")
# "a la penicilina, al naproxeno": a preposição de cada item também não faz parte do nome.
_LEADING_AND = re.compile(r"^\s*(?:(?:e|and|y)\s+)?(?:(?:a l[ao]s?|al?|aos?|as|to)\s+)?")
_LIST_ITEM = re.compile(r"^[ \t]*(?:[-*•–·]|\d{1,2}[.)])[ \t]*")
_SHORT_ITEM = re.compile(r"[^\W\d]+(?:[ ,/-]+[^\W\d]+){0,4}\.?")
# O que vem depois do nome conta a reação ou a data: "dipirona (urticária)", "dipirona em 2015".
_ITEM_DETAIL = re.compile(
    r"\s*(?:[:(]|\s[-–]\s|\b(?:em|desde|ha|com|na|no|apos|confirmad[oa]|relatad[oa]|in|since|"
    r"after|with|causing|confirmed|reported|en|hace|con|tras|reportad[oa])\b).*$"
)
_HEADING = re.compile(r"[a-z][^:]{0,60}:")

# Linha que acaba assim não terminou de dizer.
_UNFINISHED = re.compile(
    r"\b(?:ao?s?|as|os|de|da|das|do|dos|com|por|para|em|na|nas|nos|e|ou|que|pela|pelo|foi|esta|"
    r"the|of|to|and|or|with|has|is|was|for|taking|had|al|del|la|las|el|los|en|y|con|su)$"
)
_UNFINISHED_NEGATION = re.compile(
    r"\b(?:nega(?:ndo|m)?|negou|niegan?|sem|sin|nao|nunca|denie[sd]|denying|no|not|never|without)$"
)
_ROW_ANSWER = re.compile(r"\S\s+(?:nao|nunca|no|not|never)$")
_STARTS_HEADING = re.compile(r"[a-z][^:.;]{0,60}:")
# "metformina 850 mg": item novo de uma lista sem marcador.
_DOSED = re.compile(
    r"(?!(?:e[nm]|de|d[ao]|com|con|with|of|[aey])\b)[a-z-]+(?: [a-z-]+)? "
    r"\d+(?:[.,]\d+)? ?(?:mg|mcg|g|ml|ui|gotas|%)"
)

PROPOSED_LIMIT = 200


@dataclass(frozen=True)
class Candidate:
    category: str
    value: str
    assertion: str
    start: int
    end: int
    page: int
    excerpt: str
    # Trecho do texto que decidiu o item: a negação antes dele, a resposta depois.
    scope: tuple[int, int]


class Spans:
    """Trechos unidos e ordenados: cada consulta é uma busca, não uma varredura do documento."""

    def __init__(self, spans: Iterable[tuple[int, int]]) -> None:
        self._starts: list[int] = []
        self._ends: list[int] = []
        for start, end in sorted(spans):
            if self._ends and start <= self._ends[-1]:
                self._ends[-1] = max(self._ends[-1], end)
            else:
                self._starts.append(start)
                self._ends.append(end)

    def touches(self, start: int, end: int) -> bool:
        index = bisect_left(self._starts, end) - 1
        return index >= 0 and self._ends[index] > start


def fold(text: str) -> str:
    """Minúsculas sem acento preservando o comprimento, para que as posições valham no original."""

    result = []
    for char in text:
        base = unicodedata.normalize("NFD", char)[0].lower()
        result.append(base if len(base) == 1 else char)
    return "".join(result)


def _continues(line: str, following: str, originals: tuple[str, str], widest: int) -> bool:
    """A frase segue na linha de baixo? `originals` traz as duas com maiúsculas e acentos."""

    line, following = line.strip(), following.strip()
    if not line or not following or line[-1] in ".:;!?":
        return False
    if _LIST_ITEM.match(following) or _STARTS_HEADING.match(following):
        return False
    lower = originals[1].lstrip()[:1].islower()
    # Em texto todo em maiúsculas a letra não distingue título de continuação.
    heading = _ANY_HEADING.fullmatch(following) and not lower and not all(
        original.isupper() for original in originals
    )
    last = re.split(r"[.;!?]\s", line)[-1]
    # "Alergias: não" e "Diabetes   Não" já responderam; "Refere dor. Nega" ainda não disse o quê.
    if _UNFINISHED_NEGATION.search(line):
        answered = ":" in last or (_ROW_ANSWER.search(last) and not lower)
        return not answered and not heading
    if heading:
        return False
    if _UNFINISHED.search(line):
        return True
    if _ANY_HEADING.fullmatch(following):
        return False
    return (
        lower
        and len(line.split()) >= 3
        and len(line) + len(following.split()[0]) >= widest
        and not _SCOPE_BREAK.match(following)
        and not _DOSED.match(following)
    )


def _join_wrapped(folded: str, text: str) -> str:
    """Troca por espaço a quebra que só existe pela largura da coluna, sem mudar posições.

    Sem isto, "Nega" no fim de uma linha não alcança a alergia escrita na linha seguinte.
    """

    pieces = []
    for block in re.finditer(r"(?:[^\n\f]*\S[^\n\f]*(?:\n|$)?)+|[\s\S]", folded):
        lines = block.group().split("\n")
        widest = max(len(line.strip()) for line in lines)
        position, joined = block.start(), lines[0]
        for line, following in zip(lines, lines[1:], strict=False):
            position += len(line) + 1
            originals = (
                text[position - len(line) - 1 : position - 1],
                text[position : position + len(following)],
            )
            joined += " " if _continues(line, following, originals, widest) else "\n"
            joined += following
        pieces.append(joined)
    return "".join(pieces)


def _clauses(folded: str) -> list[tuple[int, int]]:
    spans, start = [], 0
    for match in _CLAUSE_END.finditer(folded):
        spans.append((start, match.start()))
        start = match.end()
    spans.append((start, len(folded)))
    # Texto só com pontuação não tem frase; o trecho inteiro serve de contexto.
    return [(a, b) for a, b in spans if folded[a:b].strip()] or [(0, len(folded))]


def _clause_of(clauses: list[tuple[int, int]], position: int) -> tuple[int, int]:
    low, high = 0, len(clauses) - 1
    while low < high:
        middle = (low + high + 1) // 2
        if clauses[middle][0] <= position:
            low = middle
        else:
            high = middle - 1
    return clauses[low]


def _lines_below(folded: str, start: int) -> Iterator[tuple[int, int, bool]]:
    """Linhas de uma lista abaixo do título: param em outro título ou em outra afirmação.

    O PDF costuma ter linha em branco entre o título e a lista, e entre um item e outro. Depois de
    um branco só continua o que ainda parece item: marcador ou poucas palavras sem número.
    """

    after_blank = listed = False
    while start < len(folded):
        stop = re.compile(r"[\n\f]|$").search(folded, start).start()
        line = folded[start:stop]
        item = _LIST_ITEM.match(line)
        if not line.strip():
            if folded[stop : stop + 1] == "\f":
                return
            after_blank, start = True, stop + 1
            continue
        if not item and (
            _HEADING.match(line.strip())
            or _ANY_HEADING.fullmatch(line.strip())
            or _SCOPE_BREAK.search(line)
            or (after_blank and (listed or not _SHORT_ITEM.fullmatch(line.strip())))
        ):
            return
        yield start + (item.end() if item else 0), stop, item is not None
        after_blank, listed = False, True
        start = stop + 1


def _reaction_assertion(folded: str, clause: tuple[int, int], start: int, end: int) -> str:
    """Reação com data ("urticária em 2019") continua valendo: ela não vira coisa do passado."""

    # Aqui o próprio "alérgico" vem depois do "no" espanhol e fica fora do trecho anterior.
    if re.search(r"\bno $", folded[clause[0] : start]) and folded.startswith("alergic", start):
        return "negated"
    assertion = _assertion(folded, clause, start, end, ("historical",))
    if assertion != "negated" or _answer(folded, end) == "negated":
        return assertion
    # "Nega diabetes e alergia a X" nega as duas; "nega diabetes, é alérgica a X", só a primeira.
    names_it = not folded.startswith(("alergic", "allergic", "intolerant"), start)
    if names_it and re.search(r"\b(?:e|and|y|ou|or|nem|ni|nor)\s+$", folded[clause[0] : start]):
        return assertion
    # Sem acento, "não é alérgico" parece ter a conjunção "e".
    breaks = [
        item
        for item in _NEW_STATEMENT.finditer(folded, clause[0], start)
        if not re.search(r"\b(?:nao|nunca)\s+$", folded[clause[0] : item.start()])
    ]
    governed = (breaks[-1].end() if breaks else clause[0], clause[1])
    return _assertion(folded, governed, start, end, ("historical",))


def _answer(folded: str, end: int) -> str | None:
    """Resposta escrita depois do termo, na mesma linha, como em formulário e tabela."""

    while end and folded[end - 1] == " ":
        end -= 1
    tail = re.split(r"[\n\f]", folded[end : end + 120], maxsplit=1)[0]
    if boxes := _ANSWER_BOX.findall(tail):
        marked = {word in {"nao", "no"} for box, word in boxes if box}
        # Nada marcado, ou os dois: o papel não respondeu.
        return "uncertain" if len(marked) != 1 else "negated" if marked.pop() else None
    return "negated" if _ANSWERED_NO.search(tail) else None


def _assertion(
    folded: str,
    clause: tuple[int, int],
    start: int,
    end: int,
    ignored: tuple[str, ...] = (),
) -> str:
    before = folded[clause[0] : start]
    breaks = list(_SCOPE_BREAK.finditer(before))
    scoped = before[breaks[-1].start() :] if breaks else before
    # Em "não toma A, toma B" o segundo verbo começa outra afirmação.
    governing = breaks[-2:]
    if len(governing) == 2:
        between = before[governing[0].end() : governing[1].start()]
        governing = governing[1:] if re.search(r"[,;]", between) else governing
    # "nao usa X" / "nega que usa X": o gatilho antes do verbo ainda governa o termo.
    if any(
        _NEGATED_VERB.search(before[: item.start()])
        or _SPANISH_NO_VERB.search(before[: item.end()])
        for item in governing
    ):
        return "negated"
    subject = _COMPANY.sub(" ", _BACK_TO_PATIENT.split(before)[-1])
    for name, pattern in _TRIGGERS:
        if name in ignored:
            continue
        if pattern.search(subject if name == "family" else scoped):
            return name
    if _NO_AT_LIST.search(before):
        return "negated"
    if answer := _answer(folded, end):
        return answer
    after = folded[end : clause[1]]
    if _POST_FAMILY.search(after):
        return "family"
    if _POST_NEGATION.search(after):
        return "negated"
    if "historical" not in ignored and _POST_HISTORICAL.search(after):
        return "historical"
    return "affirmed"


def _section_labels(folded: str) -> list[tuple[int, int, str]]:
    """Trechos governados por um título como "História familiar" ou "Medicações suspensas:"."""

    spans, label, start = [], None, 0
    for match in re.finditer(r"[^\n\f]+", folded):
        line = match.group().strip()
        title = line.rstrip(":").strip()
        kind = next((name for name, pattern in _SECTIONS if pattern.fullmatch(title)), None)
        if not kind and not (_HEADING.match(line) or _ANY_HEADING.fullmatch(title)):
            continue
        if label:
            spans.append((start, match.start(), label))
        label, start = kind, match.end()
    if label:
        spans.append((start, len(folded), label))
    return spans


# "No" abre negação em inglês e espanhol só quando vem logo antes do termo: "no momento" não nega.
_DENIED_TERMS = "|".join(
    re.escape(term)
    for term in sorted({*CONDITIONS, *MENTAL_HEALTH, *REPRODUCTIVE}, key=len, reverse=True)
)
_NO_AT_LIST = re.compile(
    rf"(?:^|[^\w])no (?:(?:{_DENIED_TERMS})(?:,| or| and| ni| o)+ )*$"
)


def _term_pattern(terms: Iterable[str]) -> re.Pattern[str] | None:
    unique = sorted({fold(term).strip() for term in terms if len(term.strip()) >= 3}, key=len)
    if not unique:
        return None
    body = "|".join(re.escape(term) for term in reversed(unique))
    return re.compile(rf"(?<![a-z0-9])(?:{body})(?![a-z0-9])")


def _single_spaced(text: str) -> tuple[str, list[int]]:
    """Texto sem espaço repetido nem recuo, e a posição original de cada caractere."""

    kept = [
        index
        for index, char in enumerate(text)
        if char not in " \t\xa0" or (index and text[index - 1] not in " \t\xa0\n\f")
    ]
    return "".join(" " if text[i] in "\t\xa0" else text[i] for i in kept), kept


def extract_candidates(text: str, medication_terms: Iterable[str] = ()) -> list[Candidate]:
    """Itens encontrados, com a posição no texto recebido."""

    # "Uso   prévio", comum em texto justificado e em imagem, precisa valer como "uso prévio".
    spaced, places = _single_spaced(text)
    return [
        replace(
            item,
            start=places[item.start],
            end=places[item.end - 1] + 1,
            scope=(places[item.scope[0]], places[item.scope[1] - 1] + 1),
        )
        for item in _extract(spaced, medication_terms)
    ]


def _extract(text: str, medication_terms: Iterable[str]) -> list[Candidate]:
    joined = _join_wrapped(fold(text), text)
    folded = _DOUBLE_NEGATION.sub(lambda match: " " * len(match.group()), joined)
    clauses = _clauses(folded)
    sections = _section_labels(folded)
    section_starts = [start for start, _end, _label in sections]
    page_breaks = [match.start() for match in re.finditer("\f", folded)]
    found: list[Candidate] = []
    allergy_spans: list[tuple[int, int]] = []
    reaction_spans: list[tuple[int, int]] = []

    def add(category: str, value: str, start: int, end: int, assertion: str | None = None) -> None:
        clause = _clause_of(clauses, start)
        left, right = max(clause[0], start - 90), min(clause[1], end + 90)
        state = assertion or _assertion(folded, clause, start, end)
        if state == "affirmed" and category not in {"lab_results", "observations"}:
            index = bisect_right(section_starts, start) - 1
            if index >= 0 and start < sections[index][1]:
                state = sections[index][2]
        found.append(
            Candidate(
                category=category,
                value=value,
                assertion=state,
                start=start,
                end=end,
                page=bisect_left(page_breaks, start) + 1,
                excerpt=" ".join(text[left:right].split()),
                scope=(left, right),
            )
        )

    medicines = _term_pattern((*BASE_MEDICATIONS, *medication_terms))

    def add_allergies_below(heading: int, start: int) -> None:
        for line_start, line_end, bulleted in _lines_below(folded, start):
            # "penicilina. Consulta de rotina": o ponto encerra a lista que começou no título.
            sentence = _CLAUSE_END.search(folded, line_start, line_end)
            line_stop = sentence.start() if sentence else line_end
            allergy_spans.append((line_start, line_stop))
            for part in _LIST_PART.finditer(folded[line_start:line_stop]):
                raw = _LEADING_AND.sub(lambda gap: " " * len(gap.group()), part.group())
                offset = line_start + part.start() + len(raw) - len(raw.lstrip())
                term = _ITEM_DETAIL.sub("", _ITEM_ANSWER.sub("", raw.strip())).strip(" .")
                # "Mãe com diabetes" logo abaixo da lista fala de outra pessoa, não de uma alergia.
                if not term or _EMPTY_TERM.search(term):
                    continue
                if _ABOUT_A_RELATIVE.match(raw.strip()) and not (
                    medicines and medicines.search(raw)
                ):
                    continue
                end = offset + len(term)
                add(
                    "allergies",
                    text[offset:end][:180],
                    offset,
                    end,
                    _assertion(
                        folded, (line_start, line_stop), offset, end, ("historical",)
                    ),
                )
            if not bulleted and folded[line_stop + 1 : line_end].strip():
                return

    def add_listed(category: str, pattern: re.Pattern[str]) -> None:
        for match in pattern.finditer(folded):
            clause = _clause_of(clauses, match.start())
            stop = clause[1]
            scope_break = _SCOPE_BREAK.search(folded, match.end(), stop)
            if scope_break:
                stop = scope_break.start()
            if category == "allergies":
                allergy_spans.append((match.start(), stop))
                if stop < len(folded) and folded[stop] in "\n\f" and not (
                    folded[match.end() : stop].strip()
                ):
                    add_allergies_below(match.start(), stop + 1)
            else:
                reaction_spans.append((match.start(), stop))
            for part in _LIST_PART.finditer(folded[match.end() : stop]):
                raw = _LEADING_AND.sub(lambda gap: " " * len(gap.group()), part.group())
                term = raw.lstrip(" :-")
                start = match.end() + part.end() - len(term)
                if category == "allergies":
                    term = _ITEM_DETAIL.sub("", _ITEM_ANSWER.sub("", term))
                value = " ".join(text[start : start + len(term)].split()).strip(" :-")
                if not value or _EMPTY_TERM.search(term.strip()):
                    continue
                add(
                    category,
                    value[:180],
                    start,
                    start + len(term.rstrip()),
                    _reaction_assertion(folded, clause, match.start(), match.end()),
                )

    add_listed("allergies", _ALLERGY)
    add_listed("adverse_reactions", _ADVERSE)
    inside_allergy, inside_reaction = Spans(allergy_spans), Spans(reaction_spans)
    for category, terms in (
        ("medications", (*BASE_MEDICATIONS, *medication_terms)),
        ("conditions", CONDITIONS),
        ("mental_health_factors", MENTAL_HEALTH),
        ("reproductive_factors", REPRODUCTIVE),
    ):
        pattern = _term_pattern(terms)
        for match in pattern.finditer(folded) if pattern else ():
            if category == "medications" and inside_allergy.touches(*match.span()):
                continue
            # O remédio citado na reação foi usado; se ainda é usado, o texto não diz.
            unclear = category == "medications" and inside_reaction.touches(*match.span())
            add(
                category,
                match.group(),
                match.start(),
                match.end(),
                "uncertain" if unclear else None,
            )
    for match in _ABBREVIATIONS.finditer(text):
        add("conditions", match.group(), match.start(), match.end())
    for match in _LAB.finditer(folded):
        # Preserva valor e unidade exatamente como no documento; nenhuma conversão é feita aqui.
        value = " ".join(text[match.start() : match.end()].split())
        add("lab_results", value, match.start(), match.end(), "affirmed")
    _add_unrecognized_lines(text, found, add)
    return sorted(found, key=lambda item: (item.start, item.category))


def _add_unrecognized_lines(text: str, found: list[Candidate], add) -> None:
    """Linha sem termo reconhecido vira observação literal, exceto título e pontuação solta."""

    covered = Spans((item.start, item.end) for item in found)
    for match in re.finditer(r"[^\n\f]+", text):
        line = match.group().strip()
        if line.endswith(":") or not any(char.isalnum() for char in line):
            continue
        if covered.touches(*match.span()):
            continue
        clean = " ".join(line.split())
        start = match.start() + len(match.group()) - len(match.group().lstrip())
        value = clean if len(clean) <= 180 else clean[:179] + "…"
        add("observations", value, start, start + len(line), "affirmed")


def build_proposal(candidates: list[Candidate]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Agrupa os candidatos propostos por campo e informa tudo que ficou de fora."""

    proposal: dict[str, list[str]] = {}
    omitted: dict[str, int] = {}

    def propose(field: str, value: str) -> None:
        values = proposal.setdefault(field, [])
        if fold(value) in {fold(item) for item in values}:
            return
        if len(values) >= PROPOSED_LIMIT:
            omitted[field] = omitted.get(field, 0) + 1
            return
        values.append(value)

    for item in candidates:
        if item.assertion == "affirmed":
            propose(item.category, item.value)
        elif item.assertion == "historical" and item.category == "medications":
            propose("past_medications", item.value)
    # O mesmo medicamento pode aparecer como atual e como passado; o conflito é do revisor.
    not_proposed: dict[str, int] = {}
    for item in candidates:
        proposed = item.assertion == "affirmed" or (
            item.assertion == "historical" and item.category == "medications"
        )
        if not proposed:
            not_proposed[item.assertion] = not_proposed.get(item.assertion, 0) + 1
    return proposal, {"omitted_over_limit": omitted, "not_proposed": not_proposed}


def as_records(candidates: list[Candidate], limit: int = 1000) -> list[dict[str, Any]]:
    # Observações são as linhas que sobraram: se faltar espaço, elas cedem lugar aos fatos.
    ordered = sorted(candidates, key=lambda item: item.category == "observations")
    return [asdict(item) for item in ordered[:limit]]


def ground_external_items(
    text: str, proposal: dict[str, Any], candidates: list[Candidate]
) -> tuple[dict[str, Any], dict[str, int]]:
    """Mantém só itens de IA que existem no texto e não contradizem uma negação já reconhecida."""

    folded = " ".join(fold(text).split())
    blocked = {
        (item.category, fold(item.value))
        for item in candidates
        if item.assertion in {"negated", "family"}
    } - {(item.category, fold(item.value)) for item in candidates if item.assertion == "affirmed"}
    grounded: dict[str, Any] = {}
    rejected = {"not_in_source": 0, "contradicts_negation": 0}
    for field, values in proposal.items():
        if not isinstance(values, list):
            grounded[field] = values
            continue
        kept = []
        for value in values:
            key = " ".join(fold(value).split())
            if key not in folded:
                rejected["not_in_source"] += 1
            elif (field, key) in blocked:
                rejected["contradicts_negation"] += 1
            else:
                kept.append(value)
        grounded[field] = kept
    return grounded, rejected


def segment(text: str, size: int = 9000, overlap: int = 600) -> list[str]:
    """Divide sem descartar nada, preferindo quebra de linha; a sobreposição preserva contexto."""

    if len(text) <= size:
        return [text]
    segments, start = [], 0
    while True:
        end = min(len(text), start + size)
        if end < len(text):
            newline = text.rfind("\n", start + size // 2, end)
            end = newline if newline > 0 else end
        segments.append(text[start:end])
        if end >= len(text):
            return segments
        start = max(start + 1, end - overlap)
