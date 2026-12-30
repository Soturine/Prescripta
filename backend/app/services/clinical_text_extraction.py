"""Extração determinística de candidatos em texto clínico, sempre com o trecho de origem.

Cada candidato guarda posição, página e asserção (afirmado, negado, histórico, familiar, incerto).
Somente os afirmados, e os medicamentos históricos em campo próprio, viram proposta para revisão.
Os demais continuam visíveis ao revisor com o motivo. Nada aqui decide risco ou conduta.

A regra de escopo segue a ideia do NegEx (gatilho + janela até um terminador), adaptada ao
português. Ela é uma heurística de triagem: a revisão humana por item é obrigatória.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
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
)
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
)
REPRODUCTIVE = ("gestante", "lactante", "gravidez", "tentando engravidar")

_LAB_NAMES = (
    "hemoglobina glicada|hba1c|hemoglobina|hematocrito|leucocitos|plaquetas|creatinina|ureia|"
    "glicemia de jejum|glicemia|tgo|tgp|ast|alt|sodio|potassio|inr|tsh|colesterol total|ldl|hdl|"
    "triglicerides|tfg|bilirrubina total|albumina"
)
_LAB = re.compile(
    rf"\b({_LAB_NAMES})\b(?:\s*\([^)\n]{{0,20}}\))?[ \t]*[:=]?[ \t]*"
    # O número de uma data ("Glicemia 12/05/2026") não é resultado.
    r"([<>]?[ \t]?\d+(?:[.,]\d+)*)(?![\d.,]*/\d)"
    r"(?:[ \t]*(%|[a-zµμ]+(?:/[a-z0-9.,µμ³²]+)+|meq|mmol|mui|ui|mg|mcg|g))?",
)

_CLAUSE_END = re.compile(r"[;\n\f]|[.!?](?=\s|$)")
_SCOPE_BREAK = re.compile(
    r"\b(?:mas|porem|entretanto|contudo|todavia|refere|relata|apresenta|em uso(?: atual)? de|"
    r"usa|utiliza|mantem|iniciou|atualmente)\b"
)
_TRIGGERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "family",
        re.compile(
            r"\b(?:(?:historia|historico|antecedentes?) familiar(?:es)?|mae|pai|irmaos?|irmas?|"
            r"avos?|tios?|tias?|familiares)\b"
        ),
    ),
    (
        "negated",
        re.compile(
            r"\b(?:nega(?:da|do|ndo|m)?|negou|sem|nao|nunca|ausencia de|descart(?:a|ada|ado|ou)|"
            r"exclui(?:da|do|u)?)\b"
        ),
    ),
    (
        "historical",
        re.compile(
            r"\b(?:suspen(?:deu|so|sa|dido|dida)|interromp(?:eu|ido|ida)|parou|descontinu(?:ou|"
            r"ado|ada)|usou|fez uso|uso previo|previamente|anteriormente|no passado|"
            r"ex-?usuari[oa])\b"
        ),
    ),
    (
        "uncertain",
        re.compile(
            r"\b(?:suspeita|possivel|provavel|a esclarecer|investigar|hipotese|questiona)\b"
        ),
    ),
)
_POST_NEGATION = re.compile(r"^\s*[:\-]?\s*(?:negad[oa]s?|ausentes?|descartad[oa]s?|nao)\b")
_POST_HISTORICAL = re.compile(
    r"^[^,;.\n]{0,40}\b(?:suspens[oa]|interrompid[oa]|descontinuad[oa]|ate \d{4}|em \d{4})\b"
)
_ALLERGY = re.compile(
    r"\b(?:alergi(?:a|as|co|ca|cos|cas)|hipersensibilidade|intoleranci(?:a|as)|intolerantes?)\b"
    r"(?:\s*(?:conhecidas?|medicamentosas?))?\s*[:\-]?\s*(?:(?:a|ao|aos|as|à|às)\s+)?"
)
_ADVERSE = re.compile(r"\b(?:reac(?:ao|oes) adversas?|eventos? adversos?)\b\s*[:\-]?\s*")
_EMPTY_TERM = re.compile(
    r"^(?:negad[oa]s?|nega|nao|nenhuma?|ausentes?|desconhecidas?|sem|conhecidas?|medicamentosas?)\b"
)

# "Nega tabagismo, alérgica a dipirona": a negação só alcança a alergia que ela governa.
_NEW_STATEMENT = re.compile(r"[,;]|\be\b")
_LIST_ITEM = re.compile(r"^[ \t]*(?:[-*•–·]|\d{1,2}[.)])[ \t]*")
_SHORT_ITEM = re.compile(r"[^\W\d]+(?:[ ,/-]+[^\W\d]+){0,4}\.?")
# O que vem depois do nome conta a reação ou a data: "dipirona (urticária)", "dipirona em 2015".
_ITEM_DETAIL = re.compile(
    r"\s*(?:[:(]|\s[-–]\s|\b(?:em|desde|ha|com|na|no)\s).*$"
)
_HEADING = re.compile(r"[a-z][^:]{0,60}:")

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


def fold(text: str) -> str:
    """Minúsculas sem acento preservando o comprimento, para que as posições valham no original."""

    result = []
    for char in text:
        base = unicodedata.normalize("NFD", char)[0].lower()
        result.append(base if len(base) == 1 else char)
    return "".join(result)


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
            or _SCOPE_BREAK.search(line)
            or (after_blank and (listed or not _SHORT_ITEM.fullmatch(line.strip())))
        ):
            return
        yield start + (item.end() if item else 0), stop, item is not None
        after_blank, listed = False, True
        start = stop + 1


def _reaction_assertion(folded: str, clause: tuple[int, int], start: int, end: int) -> str:
    """Reação com data ("urticária em 2019") continua valendo: ela não vira coisa do passado."""

    assertion = _assertion(folded, clause, start, end, ("historical",))
    if assertion != "negated":
        return assertion
    breaks = list(_NEW_STATEMENT.finditer(folded, clause[0], start))
    governed = (breaks[-1].end() if breaks else clause[0], clause[1])
    return _assertion(folded, governed, start, end, ("historical",))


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
    # "nao usa X" / "nega que usa X": o gatilho antes do verbo ainda governa o termo.
    if breaks and re.search(
        r"\b(?:nao|nunca|nega(?:ndo)?(?: que)?)\s*$", before[: breaks[-1].start()]
    ):
        return "negated"
    for name, pattern in _TRIGGERS:
        if name in ignored:
            continue
        if pattern.search(before if name == "family" else scoped):
            return name
    after = folded[end : clause[1]]
    if _POST_NEGATION.search(after):
        return "negated"
    if "historical" not in ignored and _POST_HISTORICAL.search(after):
        return "historical"
    return "affirmed"


def _term_pattern(terms: Iterable[str]) -> re.Pattern[str] | None:
    unique = sorted({fold(term).strip() for term in terms if len(term.strip()) >= 3}, key=len)
    if not unique:
        return None
    body = "|".join(re.escape(term) for term in reversed(unique))
    return re.compile(rf"(?<![a-z0-9])(?:{body})(?![a-z0-9])")


def extract_candidates(text: str, medication_terms: Iterable[str] = ()) -> list[Candidate]:
    folded = fold(text)
    clauses = _clauses(folded)
    found: list[Candidate] = []
    allergy_spans: list[tuple[int, int]] = []

    def add(category: str, value: str, start: int, end: int, assertion: str | None = None) -> None:
        clause = _clause_of(clauses, start)
        left, right = max(clause[0], start - 90), min(clause[1], end + 90)
        found.append(
            Candidate(
                category=category,
                value=value,
                assertion=assertion or _assertion(folded, clause, start, end),
                start=start,
                end=end,
                page=folded.count("\f", 0, start) + 1,
                excerpt=" ".join(text[left:right].split()),
            )
        )

    def add_allergies_below(heading: int, start: int) -> None:
        for line_start, line_stop, _bulleted in _lines_below(folded, start):
            allergy_spans.append((line_start, line_stop))
            for part in re.finditer(r"(?:(?!\s+e\s+)[^,/])+", folded[line_start:line_stop]):
                raw = re.sub(r"^\s+(?:e\s+)?", lambda gap: " " * len(gap.group()), part.group())
                offset = line_start + part.start() + len(raw) - len(raw.lstrip())
                term = _ITEM_DETAIL.sub("", raw.strip()).strip(" .")
                if not term or _EMPTY_TERM.search(term):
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
            for part in re.finditer(r"(?:(?!\s+e\s+)[^,/])+", folded[match.end() : stop]):
                raw = part.group()
                offset = len(raw) - len(raw.lstrip(" :-")) + (2 if raw.startswith(" e ") else 0)
                start = match.end() + part.start() + offset
                term = re.sub(r"^e\s+", "", folded[start : match.end() + part.end()])
                start = match.end() + part.end() - len(term)
                if category == "allergies":
                    term = _ITEM_DETAIL.sub("", term)
                value = text[start : start + len(term)].strip(" :-")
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
    for category, terms in (
        ("medications", (*BASE_MEDICATIONS, *medication_terms)),
        ("conditions", CONDITIONS),
        ("mental_health_factors", MENTAL_HEALTH),
        ("reproductive_factors", REPRODUCTIVE),
    ):
        pattern = _term_pattern(terms)
        for match in pattern.finditer(folded) if pattern else ():
            if category == "medications" and any(
                start <= match.start() < stop for start, stop in allergy_spans
            ):
                continue
            add(category, match.group(), match.start(), match.end())
    for match in _LAB.finditer(folded):
        # Preserva valor e unidade exatamente como no documento; nenhuma conversão é feita aqui.
        value = " ".join(text[match.start() : match.end()].split())
        add("lab_results", value, match.start(), match.end(), "affirmed")
    _add_unrecognized_lines(text, found, add)
    return sorted(found, key=lambda item: (item.start, item.category))


def _add_unrecognized_lines(text: str, found: list[Candidate], add) -> None:
    """Linha sem termo reconhecido vira observação literal, exceto título e pontuação solta."""

    covered = [(item.start, item.end) for item in found]
    for match in re.finditer(r"[^\n\f]+", text):
        line = match.group().strip()
        if line.endswith(":") or not any(char.isalnum() for char in line):
            continue
        if any(start < match.end() and stop > match.start() for start, stop in covered):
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
