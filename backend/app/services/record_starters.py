"""Formulários de partida por profissão.

Servem para a clínica não começar do zero e ficam pendentes de revisão por especialista. Não têm
pontuação, limite clínico, diagnóstico sugerido nem prazo de guarda: isso é decisão de cada equipe.
"""

from __future__ import annotations

from typing import Any

from app.domain.user import Profession
from app.schemas.clinical_record_schema import RecordForm, StarterRead

Pair = tuple[str, str]


def _f(key: str, kind: str, label: Pair, **extra: Any) -> dict[str, Any]:
    return {"key": key, "type": kind, "label": label, **extra}


def _long(key: str, label: Pair, **extra: Any) -> dict[str, Any]:
    return _f(key, "long_text", label, **extra)


RETURN = _f("retorno", "date", ("Retorno previsto", "Planned return"))
PLAN = _long("plano", ("Plano", "Plan"), required=True)
GUIDANCE = _long("orientacoes", ("Orientações dadas", "Guidance given"))
PAIN = (
    _f("dor", "yes_no", ("Relata dor?", "Reports pain?"), required=True),
    _f(
        "dor_intensidade",
        "number",
        ("Intensidade relatada, de 0 a 10", "Reported intensity, 0 to 10"),
        minimum=0,
        maximum=10,
        show_if={"field": "dor", "is_any_of": [True]},
    ),
    _f(
        "dor_local",
        "text",
        ("Onde dói", "Where it hurts"),
        show_if={"field": "dor", "is_any_of": [True]},
    ),
)

Starter = tuple[str, Pair, Profession | None, str, list[tuple[str, Pair, list[dict[str, Any]]]]]

_STARTERS: list[Starter] = [
    (
        "consulta_medica",
        ("Consulta médica", "Medical visit"),
        Profession.MEDICINE,
        "chart",
        [
            (
                "historia",
                ("História", "History"),
                [
                    _long("motivo", ("Motivo da consulta", "Reason for visit"), required=True),
                    _long("historia_atual", ("História atual", "Current history"), required=True),
                    _long("antecedentes", ("Antecedentes", "Past history")),
                ],
            ),
            (
                "avaliacao",
                ("Exame e avaliação", "Examination and assessment"),
                [
                    _long("exame", ("Exame físico", "Physical examination")),
                    _long("avaliacao", ("Avaliação", "Assessment"), required=True),
                ],
            ),
            ("conduta", ("Conduta", "Plan of care"), [PLAN, GUIDANCE, RETURN]),
        ],
    ),
    (
        "evolucao_enfermagem",
        ("Evolução de enfermagem", "Nursing note"),
        Profession.NURSING,
        "chart",
        [
            (
                "atendimento",
                ("Atendimento", "Visit"),
                [
                    _long("avaliacao", ("Avaliação", "Assessment"), required=True),
                    *PAIN,
                    _long("cuidados", ("Cuidados prestados", "Care provided"), required=True),
                    _long("resposta", ("Resposta observada", "Observed response")),
                ],
            ),
            ("continuidade", ("Continuidade", "Follow-up"), [PLAN, GUIDANCE, RETURN]),
        ],
    ),
    (
        "cuidado_farmaceutico",
        ("Cuidado farmacêutico", "Pharmaceutical care"),
        Profession.PHARMACY,
        "chart",
        [
            (
                "atendimento",
                ("Atendimento", "Visit"),
                [
                    _long("motivo", ("Motivo", "Reason"), required=True),
                    _long(
                        "uso_relatado",
                        ("Como a pessoa usa os medicamentos", "How the person takes medication"),
                    ),
                    _long("avaliacao", ("Avaliação", "Assessment"), required=True),
                ],
            ),
            ("continuidade", ("Continuidade", "Follow-up"), [PLAN, GUIDANCE, RETURN]),
        ],
    ),
    (
        "evolucao_psicologia",
        ("Prontuário psicológico", "Psychology chart"),
        Profession.PSYCHOLOGY,
        "chart",
        [
            (
                "sessao",
                ("Sessão", "Session"),
                [
                    _f(
                        "modalidade",
                        "choice",
                        ("Modalidade", "Setting"),
                        required=True,
                        options=[
                            ("presencial", ("Presencial", "In person")),
                            ("remota", ("Remota", "Remote")),
                        ],
                    ),
                    _long(
                        "demanda",
                        ("Demanda e objetivos", "Presenting need and goals"),
                        help=(
                            "A pessoa atendida pode pedir cópia deste registro.",
                            "The person can request a copy of this record.",
                        ),
                    ),
                    _long("evolucao", ("Evolução", "Progress"), required=True),
                    _long("procedimentos", ("Procedimentos", "Procedures")),
                ],
            ),
            (
                "continuidade",
                ("Continuidade", "Follow-up"),
                [_long("encaminhamento", ("Encaminhamento", "Referral")), RETURN],
            ),
        ],
    ),
    (
        "registro_documental",
        ("Registro documental restrito", "Restricted psychology notes"),
        Profession.PSYCHOLOGY,
        "restricted",
        [
            (
                "notas",
                ("Notas", "Notes"),
                [
                    _long(
                        "anotacoes",
                        ("Anotações que não podem ser compartilhadas", "Notes not to be shared"),
                        required=True,
                    ),
                    _long("hipoteses", ("Hipóteses em estudo", "Working hypotheses")),
                ],
            )
        ],
    ),
    (
        "evolucao_fisioterapia",
        ("Evolução de fisioterapia", "Physiotherapy note"),
        Profession.PHYSIOTHERAPY,
        "chart",
        [
            (
                "sessao",
                ("Sessão", "Session"),
                [
                    _long("queixa", ("Queixa e função", "Complaint and function"), required=True),
                    *PAIN,
                    _long("condutas", ("Condutas realizadas", "Interventions"), required=True),
                    _long("resposta", ("Resposta à sessão", "Response to session")),
                ],
            ),
            ("continuidade", ("Continuidade", "Follow-up"), [PLAN, GUIDANCE, RETURN]),
        ],
    ),
    (
        "evolucao_fonoaudiologia",
        ("Evolução de fonoaudiologia", "Speech therapy note"),
        Profession.SPEECH_THERAPY,
        "chart",
        [
            (
                "sessao",
                ("Sessão", "Session"),
                [
                    _f(
                        "areas",
                        "multi_choice",
                        ("Áreas trabalhadas", "Areas addressed"),
                        required=True,
                        options=[
                            ("linguagem", ("Linguagem", "Language")),
                            ("fala", ("Fala", "Speech")),
                            ("voz", ("Voz", "Voice")),
                            ("audicao", ("Audição", "Hearing")),
                            ("degluticao", ("Deglutição", "Swallowing")),
                            ("outra", ("Outra", "Other")),
                        ],
                    ),
                    _long("atividades", ("Atividades realizadas", "Activities"), required=True),
                    _long("resposta", ("Resposta observada", "Observed response")),
                ],
            ),
            ("continuidade", ("Continuidade", "Follow-up"), [PLAN, GUIDANCE, RETURN]),
        ],
    ),
    (
        "consulta_nutricao",
        ("Consulta de nutrição", "Nutrition visit"),
        Profession.NUTRITION,
        "chart",
        [
            (
                "consulta",
                ("Consulta", "Visit"),
                [
                    _long("motivo", ("Motivo e objetivos", "Reason and goals"), required=True),
                    _f("peso", "number", ("Peso medido", "Measured weight"), unit="kg", minimum=0),
                    _long("habito", ("Hábito alimentar", "Eating habits")),
                    _f(
                        "restricao",
                        "yes_no",
                        ("Tem restrição alimentar?", "Any dietary restriction?"),
                        required=True,
                    ),
                    _long(
                        "restricao_qual",
                        ("Qual restrição", "Which restriction"),
                        required=True,
                        show_if={"field": "restricao", "is_any_of": [True]},
                    ),
                    _long("avaliacao", ("Avaliação", "Assessment"), required=True),
                ],
            ),
            ("continuidade", ("Continuidade", "Follow-up"), [PLAN, GUIDANCE, RETURN]),
        ],
    ),
    (
        "atendimento_odontologico",
        ("Atendimento odontológico", "Dental visit"),
        Profession.DENTISTRY,
        "chart",
        [
            (
                "atendimento",
                ("Atendimento", "Visit"),
                [
                    _long("queixa", ("Queixa", "Complaint"), required=True),
                    *PAIN,
                    _long("exame", ("Exame clínico", "Clinical examination"), required=True),
                    _f("dentes", "text", ("Dentes ou região", "Teeth or region")),
                    _long(
                        "procedimentos",
                        ("Procedimentos realizados", "Procedures performed"),
                        required=True,
                    ),
                ],
            ),
            ("continuidade", ("Continuidade", "Follow-up"), [PLAN, GUIDANCE, RETURN]),
        ],
    ),
    (
        "atendimento_geral",
        ("Atendimento", "Visit note"),
        None,
        "chart",
        [
            (
                "atendimento",
                ("Atendimento", "Visit"),
                [
                    _long("motivo", ("Motivo", "Reason"), required=True),
                    _long("descricao", ("O que foi feito", "What was done"), required=True),
                ],
            ),
            ("continuidade", ("Continuidade", "Follow-up"), [PLAN, GUIDANCE, RETURN]),
        ],
    ),
]


# Só o rótulo muda. As chaves dos campos são as mesmas nos três idiomas.
_SPANISH = {
    "Retorno previsto": "Próxima visita prevista",
    "Plano": "Plan",
    "Orientações dadas": "Indicaciones dadas",
    "Relata dor?": "¿Refiere dolor?",
    "Intensidade relatada, de 0 a 10": "Intensidad referida, de 0 a 10",
    "Onde dói": "Dónde le duele",
    "Consulta médica": "Consulta médica",
    "História": "Historia",
    "Motivo da consulta": "Motivo de consulta",
    "História atual": "Enfermedad actual",
    "Antecedentes": "Antecedentes",
    "Exame e avaliação": "Exploración y valoración",
    "Exame físico": "Exploración física",
    "Avaliação": "Valoración",
    "Conduta": "Plan de actuación",
    "Evolução de enfermagem": "Evolución de enfermería",
    "Atendimento": "Atención",
    "Cuidados prestados": "Cuidados prestados",
    "Resposta observada": "Respuesta observada",
    "Continuidade": "Seguimiento",
    "Cuidado farmacêutico": "Atención farmacéutica",
    "Motivo": "Motivo",
    "Como a pessoa usa os medicamentos": "Cómo usa la persona los medicamentos",
    "Prontuário psicológico": "Historia clínica de psicología",
    "Sessão": "Sesión",
    "Modalidade": "Modalidad",
    "Presencial": "Presencial",
    "Remota": "A distancia",
    "Demanda e objetivos": "Demanda y objetivos",
    "A pessoa atendida pode pedir cópia deste registro.": (
        "La persona atendida puede pedir una copia de este registro."
    ),
    "Evolução": "Evolución",
    "Procedimentos": "Procedimientos",
    "Encaminhamento": "Derivación",
    "Registro documental restrito": "Notas de psicología restringidas",
    "Notas": "Notas",
    "Anotações que não podem ser compartilhadas": "Anotaciones que no se pueden compartir",
    "Hipóteses em estudo": "Hipótesis de trabajo",
    "Evolução de fisioterapia": "Evolución de fisioterapia",
    "Queixa e função": "Motivo y función",
    "Condutas realizadas": "Técnicas aplicadas",
    "Resposta à sessão": "Respuesta a la sesión",
    "Evolução de fonoaudiologia": "Evolución de logopedia",
    "Áreas trabalhadas": "Áreas trabajadas",
    "Linguagem": "Lenguaje",
    "Fala": "Habla",
    "Voz": "Voz",
    "Audição": "Audición",
    "Deglutição": "Deglución",
    "Outra": "Otra",
    "Atividades realizadas": "Actividades realizadas",
    "Consulta de nutrição": "Consulta de nutrición",
    "Consulta": "Consulta",
    "Motivo e objetivos": "Motivo y objetivos",
    "Peso medido": "Peso medido",
    "Hábito alimentar": "Hábitos alimentarios",
    "Tem restrição alimentar?": "¿Tiene alguna restricción alimentaria?",
    "Qual restrição": "Qué restricción",
    "Atendimento odontológico": "Atención odontológica",
    "Queixa": "Motivo de consulta",
    "Exame clínico": "Exploración clínica",
    "Dentes ou região": "Dientes o zona",
    "Procedimentos realizados": "Procedimientos realizados",
    "O que foi feito": "Qué se hizo",
}


def starters(locale: str | None) -> list[StarterRead]:
    language = (locale or "").lower()[:2]

    def say(text: Pair) -> str:
        if language == "es":
            return _SPANISH[text[0]]
        return text[1 if language == "en" else 0]

    def written(field: dict[str, Any]) -> dict[str, Any]:
        result = field | {"label": say(field["label"])}
        if "help" in field:
            result["help"] = say(field["help"])
        if "options" in field:
            result["options"] = [
                {"value": value, "label": say(label)} for value, label in field["options"]
            ]
        return result

    return [
        StarterRead(
            key=key,
            title=say(title),
            profession=profession,
            record_class=record_class,
            form=RecordForm.model_validate(
                {
                    "sections": [
                        {
                            "key": section,
                            "title": say(name),
                            "fields": [written(field) for field in fields],
                        }
                        for section, name, fields in sections
                    ]
                }
            ),
        )
        for key, title, profession, record_class, sections in _STARTERS
    ]
