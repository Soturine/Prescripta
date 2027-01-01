from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

SYNONYMS = {
    "rim": "renal",
    "rins": "renal",
    "renal": "renal",
    "insuficiencia renal": "renal",
    "doenca renal": "renal",
    "problema renal": "renal",
    "funcao renal a revisar": "renal",
    "doenca renal cronica": "renal",
    "drc estagio 1": "renal",
    "drc estagio 2": "renal",
    "drc estagio 3": "renal",
    "drc estagio 4": "renal",
    "drc estagio 5": "renal",
    "hemodialise": "renal",
    "transplante renal": "renal",
    "figado": "hepatico",
    "fígado": "hepatico",
    "hepatico": "hepatico",
    "hepática": "hepatico",
    "hepatica": "hepatico",
    "problema hepatico": "hepatico",
    "funcao hepatica a revisar": "hepatico",
    "esteatose hepatica": "hepatico",
    "hepatite": "hepatico",
    "cirrose": "hepatico",
    "insuficiencia hepatica": "hepatico",
    "enzimas hepaticas alteradas": "hepatico",
    "cardiaco": "cardiaco",
    "cardiaca": "cardiaco",
    "coração": "cardiaco",
    "coracao": "cardiaco",
    "risco cardiovascular a revisar": "cardiaco",
    "insuficiencia cardiaca": "cardiaco",
    "doenca arterial coronariana": "cardiaco",
    "historico de infarto": "cardiaco",
    "gastrite": "gastrointestinal",
    "ulcera": "gastrointestinal",
    "úlcera": "gastrointestinal",
    "sangramento gastrointestinal": "gastrointestinal",
    "estomago": "gastrointestinal",
    "estômago": "gastrointestinal",
    "pressao alta": "hipertensao",
    "historico gastrointestinal a revisar": "gastrointestinal",
    "refluxo importante": "gastrointestinal",
    "doenca inflamatoria intestinal": "gastrointestinal",
    "pressão alta": "hipertensao",
    "hipertensão": "hipertensao",
    "hipertensao": "hipertensao",
    "diabetes": "diabetes",
    "diabete": "diabetes",
    # Nomes completos do mesmo quadro, como costumam vir de um prontuário ou de uma carta.
    "drc": "renal",
    "insuficiencia renal aguda": "renal",
    "insuficiencia renal cronica": "renal",
    "doenca hepatica": "hepatico",
    "doenca hepatica cronica": "hepatico",
    "insuficiencia hepatica cronica": "hepatico",
    "cirrose hepatica": "hepatico",
    "hepatite b": "hepatico",
    "hepatite c": "hepatico",
    "doenca cardiaca": "cardiaco",
    "insuficiencia cardiaca congestiva": "cardiaco",
    "ulcera peptica": "gastrointestinal",
    "ulcera gastrica": "gastrointestinal",
    "ulcera duodenal": "gastrointestinal",
    "hipertensao arterial sistemica": "hipertensao",
    # A interface em inglês permite digitar o quadro em inglês; a regra é a mesma.
    "kidney disease": "renal",
    "chronic kidney disease": "renal",
    "ckd": "renal",
    "kidney failure": "renal",
    "renal failure": "renal",
    "dialysis": "renal",
    "hemodialysis": "renal",
    "kidney transplant": "renal",
    "liver disease": "hepatico",
    "liver failure": "hepatico",
    "hepatitis": "hepatico",
    "cirrhosis": "hepatico",
    "fatty liver": "hepatico",
    "heart disease": "cardiaco",
    "heart failure": "cardiaco",
    "coronary artery disease": "cardiaco",
    "gastritis": "gastrointestinal",
    "peptic ulcer": "gastrointestinal",
    "gastrointestinal bleeding": "gastrointestinal",
    "high blood pressure": "hipertensao",
    "hypertension": "hipertensao",
    # Documentos em espanhol: o termo aceito na revisão chega às mesmas regras.
    "enfermedad renal": "renal",
    "enfermedad renal cronica": "renal",
    "erc": "renal",
    "enfermedad hepatica": "hepatico",
    "hipertension": "hipertensao",
    "hipertension arterial": "hipertensao",
}


def plain_text(value: str | None) -> str:
    """Sem acento, caixa nem pontuação, mas sem trocar o termo por um mais amplo."""

    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_text = "".join(char for char in normalized if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^a-zA-Z0-9]+", " ", ascii_text).lower().split())


def normalize_text(value: str | None) -> str:
    text = plain_text(value)
    return SYNONYMS.get(text, text)


# Sal, éster e hidrato não mudam o princípio ativo que a alergia ou a interação cita.
_SALT_PREFIX = re.compile(
    r"^(?:(?:di|mono)?(?:cloridrato|bromidrato|hidrato)|(?:hemi|bis)?sulfato|(?:hemi)?tartarato"
    r"|(?:hemi)?fumarato|maleato|mesilato|besilato|tosilato|succinato|citrato|acetato|fosfato"
    r"|nitrato|oxalato|carbonato|lactato|gluconato|estearato|estolato|palmitato|pamoato"
    r"|decanoato|enantato|propionato|dipropionato|valerato) de "
)
_SALT_SUFFIX = re.compile(
    r" (?:(?:di)?(?:sodic|potassic)[oa]|(?:de )?(?:sodio|potassio|calcio|magnesio)|calcic[oa]"
    r"|magnesic[oa]|(?:mono|di|tri|hemi|penta|sesqui)? ?h?idratad[oa]|anidr[oa]|arginina|lisina"
    r"|trometamol|trometamina|colina|dietilamonio|(?:di)?sodium|potassium|calcium|magnesium"
    r"|(?:di)?hydrochloride|hcl|(?:hemi)?sulfate|maleate|mesylate|besylate|tartrate|succinate"
    r"|fumarate|citrate|acetate|phosphate|(?:mono|di|tri|hemi)?hydrate|anhydrous)$"
)
# Sobras de um sal inorgânico. "Cloreto de sódio" e "cloreto de potássio" não são a mesma coisa.
_BARE_IONS = frozenset(
    {
        "acetato", "bicarbonato", "brometo", "calcio", "carbonato", "citrato", "cloreto", "ferro",
        "fluoreto", "fosfato", "gluconato", "hidroxido", "iodeto", "lactato", "magnesio",
        "nitrato", "oxido", "potassio", "sodio", "sulfato", "zinco",
    }
)


def without_salt(name: str) -> str:
    """Princípio ativo de um nome já normalizado; o de um sal inorgânico é o nome inteiro."""

    base, previous = name, None
    while previous != base:
        previous = base
        base = _SALT_SUFFIX.sub("", _SALT_PREFIX.sub("", base)).strip()
    return name if base in _BARE_IONS else base


# A vírgula entre dígitos é decimal, não separador.
_SEPARATOR = re.compile(
    r"\s*(?:[+/;]|,(?!\d)|\s(?:e|and|com|with|associad[oa] (?:a|ao|com))\s)\s*", re.I
)


def ingredient_parts(text: str | None) -> list[str]:
    """Princípios ativos de uma associação, já normalizados e sem repetição."""

    return list(dict.fromkeys(filter(None, map(normalize_text, _SEPARATOR.split(text or "")))))


def ingredient_name(text: str | None) -> str:
    """Nome gravado no cadastro. Sem o " + ", a associação vira um nome que ninguém reconhece."""

    return " + ".join(ingredient_parts(text))


def normalize_terms(values: Iterable[str] | None) -> list[str]:
    return [normalize_text(value) for value in values or [] if normalize_text(value)]


def dedupe_terms(values: Iterable[str] | None) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for value in values or []:
        normalized = normalize_text(value)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        deduped.append(normalized)
    return deduped


def has_any_match(values: Iterable[str] | None, candidates: Iterable[str] | None) -> bool:
    normalized_values = set(normalize_terms(values))
    normalized_candidates = set(normalize_terms(candidates))
    if not normalized_values or not normalized_candidates:
        return False
    return bool(normalized_values & normalized_candidates)


def merge_terms(existing: Iterable[str] | None, incoming: Iterable[str] | None) -> list[str]:
    return dedupe_terms([*(existing or []), *(incoming or [])])
