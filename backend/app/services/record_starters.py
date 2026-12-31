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


def starters(locale: str | None) -> list[StarterRead]:
    index = 1 if (locale or "").lower().startswith("en") else 0

    def written(field: dict[str, Any]) -> dict[str, Any]:
        result = field | {"label": field["label"][index]}
        if "help" in field:
            result["help"] = field["help"][index]
        if "options" in field:
            result["options"] = [
                {"value": value, "label": label[index]} for value, label in field["options"]
            ]
        return result

    return [
        StarterRead(
            key=key,
            title=title[index],
            profession=profession,
            record_class=record_class,
            form=RecordForm.model_validate(
                {
                    "sections": [
                        {
                            "key": section,
                            "title": name[index],
                            "fields": [written(field) for field in fields],
                        }
                        for section, name, fields in sections
                    ]
                }
            ),
        )
        for key, title, profession, record_class, sections in _STARTERS
    ]
