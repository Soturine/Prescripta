from __future__ import annotations

from dataclasses import dataclass

from app.domain.clinical_state import (
    ABSENT_CODES,
    NONE_STATED,
    UNKNOWN_CODE,
    UNKNOWN_STATED,
    states_none,
)
from app.services.normalizer import normalize_text, plain_text


@dataclass(frozen=True)
class VocabularyEntry:
    category: str
    code: str
    label: str
    severity_weight: int = 0
    description: str | None = None

    @property
    def normalized_label(self) -> str:
        return normalize_text(self.label)


VOCABULARY: tuple[VocabularyEntry, ...] = (
    VocabularyEntry("renal", "sem_informacao", "Sem informação"),
    VocabularyEntry("renal", "sem_doenca_renal_conhecida", "Sem doença renal conhecida"),
    VocabularyEntry("renal", "doenca_renal_cronica", "Doença renal crônica", 2),
    VocabularyEntry("renal", "drc_estagio_1", "Doença renal crônica estágio 1", 1),
    VocabularyEntry("renal", "drc_estagio_2", "Doença renal crônica estágio 2", 1),
    VocabularyEntry("renal", "drc_estagio_3", "Doença renal crônica estágio 3", 2),
    VocabularyEntry("renal", "drc_estagio_4", "Doença renal crônica estágio 4", 3),
    VocabularyEntry("renal", "drc_estagio_5", "Doença renal crônica estágio 5", 3),
    VocabularyEntry("renal", "hemodialise", "Hemodiálise", 3),
    VocabularyEntry("renal", "transplante_renal", "Transplante renal", 2),
    VocabularyEntry("renal", "calculo_renal_recorrente", "Cálculo renal recorrente", 1),
    VocabularyEntry("renal", "funcao_renal_a_revisar", "Função renal a revisar", 1),
    VocabularyEntry("hepatic", "sem_informacao", "Sem informação"),
    VocabularyEntry("hepatic", "sem_doenca_hepatica_conhecida", "Sem doença hepática conhecida"),
    VocabularyEntry("hepatic", "esteatose_hepatica", "Esteatose hepática", 1),
    VocabularyEntry("hepatic", "hepatite", "Hepatite", 2),
    VocabularyEntry("hepatic", "cirrose", "Cirrose", 3),
    VocabularyEntry("hepatic", "insuficiencia_hepatica", "Insuficiência hepática", 3),
    VocabularyEntry("hepatic", "enzimas_hepaticas_alteradas", "Enzimas hepáticas alteradas", 2),
    VocabularyEntry("hepatic", "funcao_hepatica_a_revisar", "Função hepática a revisar", 1),
    VocabularyEntry("cardiac", "sem_informacao", "Sem informação"),
    VocabularyEntry("cardiac", "sem_doenca_cardiaca_conhecida", "Sem doença cardíaca conhecida"),
    VocabularyEntry("cardiac", "arritmia", "Arritmia", 2),
    VocabularyEntry("cardiac", "insuficiencia_cardiaca", "Insuficiência cardíaca", 3),
    VocabularyEntry("cardiac", "doenca_arterial_coronariana", "Doença arterial coronariana", 2),
    VocabularyEntry("cardiac", "historico_de_infarto", "Histórico de infarto", 2),
    VocabularyEntry("cardiac", "hipertensao", "Hipertensão", 1),
    VocabularyEntry(
        "cardiac",
        "risco_cardiovascular_a_revisar",
        "Risco cardiovascular a revisar",
        1,
    ),
    VocabularyEntry("gastrointestinal", "sem_informacao", "Sem informação"),
    VocabularyEntry(
        "gastrointestinal",
        "sem_historico_gastrointestinal_conhecido",
        "Sem histórico gastrointestinal conhecido",
    ),
    VocabularyEntry("gastrointestinal", "gastrite", "Gastrite", 1),
    VocabularyEntry("gastrointestinal", "ulcera", "Úlcera", 2),
    VocabularyEntry(
        "gastrointestinal",
        "sangramento_gastrointestinal",
        "Sangramento gastrointestinal",
        3,
    ),
    VocabularyEntry("gastrointestinal", "refluxo_importante", "Refluxo importante", 1),
    VocabularyEntry(
        "gastrointestinal",
        "doenca_inflamatoria_intestinal",
        "Doença inflamatória intestinal",
        2,
    ),
    VocabularyEntry(
        "gastrointestinal",
        "historico_gastrointestinal_a_revisar",
        "Histórico gastrointestinal a revisar",
        1,
    ),
    VocabularyEntry("metabolic", "diabetes_tipo_1", "Diabetes tipo 1", 2),
    VocabularyEntry("metabolic", "diabetes_tipo_2", "Diabetes tipo 2", 2),
    VocabularyEntry("metabolic", "obesidade", "Obesidade", 1),
    VocabularyEntry("metabolic", "dislipidemia", "Dislipidemia", 1),
    VocabularyEntry("pregnancy_lactation", "nao_se_aplica", "Não se aplica"),
    VocabularyEntry("pregnancy_lactation", "nao_informado", "Não informado"),
    VocabularyEntry("pregnancy_lactation", "gestante", "Gestante", 2),
    VocabularyEntry("pregnancy_lactation", "lactante", "Lactante", 2),
    VocabularyEntry(
        "pregnancy_lactation",
        "possibilidade_a_confirmar",
        "Possibilidade a confirmar",
        1,
    ),
    VocabularyEntry("mental_health", "depressao", "Depressão", 1),
    VocabularyEntry("mental_health", "ansiedade", "Ansiedade", 1),
    VocabularyEntry("mental_health", "transtorno_bipolar", "Transtorno bipolar", 2),
    VocabularyEntry("mental_health", "mania_hipomania", "Mania/hipomania", 2),
    VocabularyEntry("mental_health", "risco_suicida", "Risco suicida a revisar", 3),
    VocabularyEntry("mental_health", "epilepsia_convulsoes", "Epilepsia/convulsões", 2),
    VocabularyEntry("mental_health", "uso_snri", "Uso de SNRI", 1),
    VocabularyEntry("mental_health", "uso_triciclico", "Uso de tricíclico", 1),
    VocabularyEntry("mental_health", "uso_benzodiazepinico", "Uso de benzodiazepínico", 1),
    VocabularyEntry("mental_health", "risco_sedacao", "Risco de sedação", 1),
    VocabularyEntry("mental_health", "risco_serotoninergico", "Risco serotoninérgico", 2),
    VocabularyEntry("mental_health", "sindrome_serotoninergica", "Síndrome serotoninérgica", 3),
    VocabularyEntry("mental_health", "virada_maniaca", "Virada maníaca/hipomaníaca", 2),
    VocabularyEntry("mental_health", "abstinencia", "Abstinência", 1),
    VocabularyEntry("mental_health", "uso_alcool", "Uso de álcool", 1),
    VocabularyEntry("mental_health", "uso_substancias", "Uso de substâncias", 1),
    VocabularyEntry("mental_health", "limiar_convulsivo", "Limiar convulsivo reduzido", 2),
    VocabularyEntry("mental_health", "uso_isrs", "Uso de ISRS", 1),
    VocabularyEntry("mental_health", "uso_imao", "Uso de IMAO", 3),
    VocabularyEntry("mental_health", "uso_antipsicotico", "Uso de antipsicótico", 1),
    VocabularyEntry(
        "mental_health",
        "uso_estabilizador_humor",
        "Uso de estabilizador de humor",
        1,
    ),
    VocabularyEntry(
        "mental_health",
        "risco_neuropsiquiatrico_a_revisar",
        "Risco neuropsiquiátrico a revisar",
        1,
    ),
    VocabularyEntry("reproductive_gynecologic", "gestante", "Gestante", 2),
    VocabularyEntry("reproductive_gynecologic", "lactante", "Lactante", 2),
    VocabularyEntry(
        "reproductive_gynecologic",
        "tentando_engravidar",
        "Tentando engravidar",
        1,
    ),
    VocabularyEntry(
        "reproductive_gynecologic",
        "uso_anticoncepcional_hormonal",
        "Uso de anticoncepcional hormonal",
        1,
    ),
    VocabularyEntry("reproductive_gynecologic", "diu_hormonal", "DIU hormonal", 1),
    VocabularyEntry("reproductive_gynecologic", "diu_nao_hormonal", "DIU não hormonal", 0),
    VocabularyEntry("reproductive_gynecologic", "endometriose", "Endometriose", 1),
    VocabularyEntry("reproductive_gynecologic", "sop", "Síndrome dos ovários policísticos", 1),
    VocabularyEntry("reproductive_gynecologic", "ciclo_irregular", "Ciclo irregular", 1),
    VocabularyEntry(
        "reproductive_gynecologic",
        "tratamento_hormonal",
        "Tratamento hormonal",
        1,
    ),
    VocabularyEntry("reproductive_gynecologic", "risco_trombotico", "Risco trombótico", 2),
    VocabularyEntry(
        "reproductive_gynecologic",
        "quadro_ginecologico_a_revisar",
        "Quadro ginecológico a revisar",
        1,
    ),
)

ENTRY_BY_CATEGORY_CODE = {(entry.category, entry.code): entry for entry in VOCABULARY}
ENTRY_BY_CODE = {entry.code: entry for entry in VOCABULARY}

GENERIC_VALUE_MAP = {
    ("renal", "renal"): "funcao_renal_a_revisar",
    ("renal", "rim"): "funcao_renal_a_revisar",
    ("renal", "rins"): "funcao_renal_a_revisar",
    ("renal", "problema renal"): "funcao_renal_a_revisar",
    ("renal", "doenca renal"): "doenca_renal_cronica",
    ("hepatic", "hepatico"): "funcao_hepatica_a_revisar",
    ("hepatic", "hepatica"): "funcao_hepatica_a_revisar",
    ("hepatic", "figado"): "funcao_hepatica_a_revisar",
    ("cardiac", "cardiaco"): "risco_cardiovascular_a_revisar",
    ("cardiac", "cardiaca"): "risco_cardiovascular_a_revisar",
    ("cardiac", "cardiovascular"): "risco_cardiovascular_a_revisar",
    ("gastrointestinal", "gastrointestinal"): "historico_gastrointestinal_a_revisar",
    ("gastrointestinal", "estomago"): "historico_gastrointestinal_a_revisar",
    ("gastrointestinal", "sangramento gastrointestinal"): "sangramento_gastrointestinal",
    ("mental_health", "isrs"): "uso_isrs",
    ("mental_health", "uso de isrs"): "uso_isrs",
    ("mental_health", "snri"): "uso_snri",
    ("mental_health", "uso de snri"): "uso_snri",
    ("mental_health", "triciclico"): "uso_triciclico",
    ("mental_health", "benzodiazepinico"): "uso_benzodiazepinico",
    ("mental_health", "mania"): "mania_hipomania",
    ("mental_health", "hipomania"): "mania_hipomania",
    ("mental_health", "risco suicida"): "risco_suicida",
    ("mental_health", "imao"): "uso_imao",
    ("mental_health", "uso de imao"): "uso_imao",
    ("mental_health", "convulsao"): "epilepsia_convulsoes",
    ("mental_health", "convulsoes"): "epilepsia_convulsoes",
    ("mental_health", "epilepsia"): "epilepsia_convulsoes",
    ("mental_health", "sedacao"): "risco_sedacao",
    ("mental_health", "limiar convulsivo"): "limiar_convulsivo",
    ("mental_health", "serotoninergico"): "risco_serotoninergico",
    ("mental_health", "sindrome serotoninergica"): "sindrome_serotoninergica",
    ("mental_health", "virada maniaca"): "virada_maniaca",
    ("mental_health", "alcool"): "uso_alcool",
    ("mental_health", "uso de alcool"): "uso_alcool",
    ("mental_health", "substancias"): "uso_substancias",
    ("reproductive_gynecologic", "anticoncepcional"): "uso_anticoncepcional_hormonal",
    ("reproductive_gynecologic", "contraceptivo hormonal"): "uso_anticoncepcional_hormonal",
    ("reproductive_gynecologic", "anticoncepcional hormonal"): "uso_anticoncepcional_hormonal",
    ("reproductive_gynecologic", "gravida"): "gestante",
    ("reproductive_gynecologic", "gestacao"): "gestante",
    ("reproductive_gynecologic", "amamentando"): "lactante",
    ("reproductive_gynecologic", "sindrome dos ovarios policisticos"): "sop",
    ("reproductive_gynecologic", "trombose"): "risco_trombotico",
}

CATEGORY_FIELD_MAP = {
    "renal_condition": "renal",
    "hepatic_condition": "hepatic",
    "cardiac_condition": "cardiac",
    "gastrointestinal_history": "gastrointestinal",
}

FACTOR_CATEGORY = {
    "mental_health_factors": "mental_health",
    "reproductive_gynecologic_factors": "reproductive_gynecologic",
}


def entries_for_category(category: str) -> list[VocabularyEntry]:
    return [entry for entry in VOCABULARY if entry.category == category]


def normalize_clinical_code(category: str, value: str | None) -> str | None:
    if not value:
        return None
    if (category, value) in ENTRY_BY_CATEGORY_CODE:
        return value

    # O rótulo exato vence o sinônimo: "Cirrose" não pode virar só "função hepática a revisar".
    stated = plain_text(value)
    for entry in entries_for_category(category):
        if stated in {plain_text(entry.code), plain_text(entry.label)}:
            return entry.code

    normalized = normalize_text(value)
    mapped = GENERIC_VALUE_MAP.get((category, normalized))
    if mapped:
        return mapped

    for entry in entries_for_category(category):
        if normalized in {normalize_text(entry.code), entry.normalized_label}:
            return entry.code
    return "sem_informacao"


def normalize_clinical_terms(category: str, values: list[str] | None) -> list[str]:
    normalized_terms: list[str] = []
    seen: set[str] = set()
    for value in values or []:
        code = normalize_clinical_code(category, value)
        if code == UNKNOWN_CODE:
            # Descartar o termo apagaria um fator que as regras sabem ler ("esquizofrenia").
            code = _kept_text(value)
        if not code or code in seen:
            continue
        seen.add(code)
        normalized_terms.append(code)
    return normalized_terms


def merge_factors(field: str, existing: list[str] | None, incoming: list[str]) -> list[str]:
    """Soma fatores sem trocar o código guardado por texto solto, que perde o rótulo na tela."""

    return normalize_clinical_terms(FACTOR_CATEGORY[field], [*(existing or []), *incoming])


def _kept_text(value: str) -> str | None:
    """O texto original, a menos que ele diga que não há ou que não se sabe."""

    text = " ".join(value.split())
    return None if normalize_text(text) in NONE_STATED | UNKNOWN_STATED else text or None


def normalize_condition(field: str, value: str | None) -> str | None:
    """Código do vocabulário quando existe; senão, o próprio texto informado."""

    code = normalize_clinical_code(CATEGORY_FIELD_MAP[field], value)
    if code != UNKNOWN_CODE or not value or value == UNKNOWN_CODE:
        return code
    if states_none(field, value):
        return ABSENT_CODES[field]
    return _kept_text(value)


def normalize_patient_clinical_fields(values: dict) -> dict:
    normalized = dict(values)
    for field in CATEGORY_FIELD_MAP:
        if field in normalized:
            normalized[field] = normalize_condition(field, normalized[field])
    if "mental_health_factors" in normalized and normalized["mental_health_factors"] is not None:
        normalized["mental_health_factors"] = normalize_clinical_terms(
            "mental_health", normalized["mental_health_factors"]
        )
    if (
        "reproductive_gynecologic_factors" in normalized
        and normalized["reproductive_gynecologic_factors"] is not None
    ):
        normalized["reproductive_gynecologic_factors"] = normalize_clinical_terms(
            "reproductive_gynecologic",
            normalized["reproductive_gynecologic_factors"],
        )
    return normalized


def label_for_code(code: str | None) -> str:
    if not code:
        return ""
    entry = ENTRY_BY_CODE.get(code)
    return entry.label if entry else code


def category_for_patient_field(field: str) -> str | None:
    return CATEGORY_FIELD_MAP.get(field)
