"""Monta o relatório uma vez e o entrega em HTML e em linhas para o PDF, com o mesmo conteúdo."""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from typing import Any

from app.reports.schemas import ReportEvidenceBundle, ReportNarrativeComposition
from app.reports.templates import LEGAL_NOTICE, RISK, STATUS
from app.services.controlled_vocabulary import label_for_code

VALIDATION = {
    "demo": "demonstrativo",
    "demo_curated": "curado para demonstração",
    "pending_review": "pendente de revisão",
    "pending_human_review": "pendente de revisão humana",
    "needs_review": "requer revisão",
    "curated": "curado",
    "validated": "validado",
    "reviewed": "revisado",
    "approved": "aprovado",
    "rejected": "rejeitado",
    "obsolete": "obsoleto",
    "internal": "registro interno",
}
SOURCE_NAMES = {
    "manual_curated": "Cadastro do medicamento, curado manualmente",
    "lexical_demo": "Base de conhecimento demonstrativa",
    "rag_demo": "Base de conhecimento demonstrativa",
    "demo_seed": "Dados de demonstração",
    "seed_demo": "Dados de demonstração",
    "anvisa_bulario": "Anvisa, bulário",
    "dcb": "DCB",
}
PROFILE = {
    "renal": "Doença renal",
    "hepatic": "Doença hepática",
    "cardiac": "Doença cardíaca",
    "gastrointestinal": "Histórico gastrointestinal",
    "hypertension": "Hipertensão",
    "diabetes": "Diabetes",
}
STATE = {
    "present": "sim",
    "confirmed_absent": "não, confirmado",
    "unknown": "não informado",
    "conflicting": "registros em conflito",
}
MISSING = {
    "age": "idade",
    "weight_kg": "peso",
    "height_cm": "altura",
    "renal_condition": "condição renal",
    "hepatic_condition": "condição hepática",
    "cardiac_condition": "condição cardíaca",
    "gastrointestinal_history": "histórico gastrointestinal",
    "pregnancy_lactation": "gestação ou lactação",
    "hypertension": "hipertensão",
    "diabetes": "diabetes",
    "current_medications": "medicamentos em uso",
    "allergies": "alergias",
    "functional_profile": "rotina e limitações do dia a dia",
}
SEVERITY = {"low": "Baixa", "moderate": "Moderada", "high": "Alta", "critical": "Crítica"}
RECONCILIATION = {
    "total": "Itens avaliados",
    "new": "Novos",
    "duplicates": "Duplicados",
    "conflicts": "Em conflito",
    "accepted": "Aceitos",
    "rejected": "Rejeitados",
    "requires_manual_review": "Precisam de revisão",
}
BLOCKED_FOR_PATIENT = (
    "A checagem bloqueou esta prescrição. Não comece nem mude o uso antes de falar com a equipe."
)


@dataclass(frozen=True)
class Section:
    title: str
    rows: list[tuple[str, str]] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    items: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.rows or self.items or any(self.paragraphs))


def report_sections(
    *,
    title: str,
    bundle: ReportEvidenceBundle,
    narrative: ReportNarrativeComposition,
    timeline: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
) -> list[Section]:
    text = narrative.narrative
    if bundle.report_type == "patient_guidance":
        sections = [
            _medicine_for_patient(bundle),
            Section("Orientações", paragraphs=[text.patient_guidance]),
            _missing_section(bundle, "O que a equipe ainda precisa confirmar"),
            Section("Importante", paragraphs=[text.limitations_note, LEGAL_NOTICE]),
        ]
    else:
        sections = [
            _result_section(bundle),
            Section("Resumo", paragraphs=[text.executive_summary]),
            Section("Explicação profissional", paragraphs=[text.professional_explanation]),
            _prescription_section(bundle),
            _patient_section(bundle),
            _missing_section(bundle, "Dados que faltam"),
            _alerts_section(bundle),
            _protocol_section(bundle),
            _reconciliation_section(bundle),
            _audit_section(bundle),
            _sources_section(evidence),
            Section(
                "Linha do tempo da decisão",
                items=[f"{item.get('title')}: {item.get('status')}" for item in timeline],
            ),
            Section("Limitações", paragraphs=[text.limitations_note]),
            Section("Aviso legal", paragraphs=[LEGAL_NOTICE]),
        ]
    sections.append(
        Section(
            "Conferência deste documento",
            rows=[
                ("Tipo", title),
                ("Versão", bundle.report_version),
                ("Texto escrito por", _author(narrative)),
                ("Código das evidências (SHA-256)", bundle.hash()),
            ],
        )
    )
    return [section for section in sections if section]


def render_report_html(*, title: str, **content: Any) -> str:
    body = "\n".join(_html(section) for section in report_sections(title=title, **content))
    return f"""
<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <title>{html.escape(title)}</title>
  <style>
    body {{ font-family: Arial, sans-serif; color: #162033; margin: 32px; line-height: 1.5; }}
    h1 {{ font-size: 24px; margin: 0 0 4px; }}
    h2 {{ font-size: 16px; margin: 24px 0 8px; border-bottom: 1px solid #d7dde8;
      padding-bottom: 4px; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
    th, td {{ border: 1px solid #d7dde8; padding: 8px; text-align: left; vertical-align: top;
      overflow-wrap: anywhere; }}
    th {{ background: #f4f7fb; width: 32%; }}
    .meta {{ color: #526070; font-size: 12px; }}
  </style>
</head>
<body>
  <h1>Prescripta</h1>
  <p class="meta">{html.escape(title)}</p>
  {body}
</body>
</html>
""".strip()


def render_report_lines(*, title: str, **content: Any) -> list[str]:
    lines = ["Prescripta", title]
    for section in report_sections(title=title, **content):
        lines += ["", section.title]
        lines += [f"{label}: {value}" for label, value in section.rows]
        lines += [text for text in section.paragraphs if text]
        lines += [f"- {item}" for item in section.items]
    return lines


def _html(section: Section) -> str:
    rows = "".join(
        f'<tr><th scope="row">{html.escape(label)}</th><td>{html.escape(value)}</td></tr>'
        for label, value in section.rows
    )
    items = "".join(f"<li>{html.escape(item)}</li>" for item in section.items)
    return "".join(
        [
            f"<h2>{html.escape(section.title)}</h2>",
            f"<table>{rows}</table>" if rows else "",
            *(f"<p>{html.escape(text)}</p>" for text in section.paragraphs if text),
            f"<ul>{items}</ul>" if items else "",
        ]
    )


def _author(narrative: ReportNarrativeComposition) -> str:
    if narrative.fallback_used:
        return "regras locais, sem IA"
    return f"IA ({narrative.provider}, {narrative.model or 'modelo não informado'})"


def _result_section(bundle: ReportEvidenceBundle) -> Section:
    result = bundle.prescription_result
    return Section(
        "Resultado",
        rows=[
            ("Situação", STATUS.get(result.status, result.status)),
            ("Risco", RISK.get(result.risk_level, result.risk_level)),
        ]
        if result
        else [],
    )


def _prescription_section(bundle: ReportEvidenceBundle) -> Section:
    result = bundle.prescription_result
    patient = bundle.patient_context
    if result is None:
        return Section("Prescrição")
    return Section(
        "Prescrição",
        rows=[
            ("Paciente", patient.patient_reference if patient else "-"),
            ("Medicamento", result.medication_name),
            ("Princípio ativo", result.active_ingredient or "-"),
            ("Dose", result.dose_per_administration),
            ("Via", result.route),
            ("Frequência", result.frequency),
            ("Dose diária", result.daily_dose),
            ("Dose acumulada", result.accumulated_dose or "não calculada"),
            ("Duração", result.duration or "não informada"),
        ],
    )


def _medicine_for_patient(bundle: ReportEvidenceBundle) -> Section:
    result = bundle.prescription_result
    if result is None:
        return Section("Seu medicamento")
    if result.status == "bloqueado":
        # Uma prescrição bloqueada não vira instrução de uso.
        return Section(
            "Seu medicamento",
            rows=[("Medicamento", result.medication_name)],
            paragraphs=[BLOCKED_FOR_PATIENT],
        )
    return Section(
        "Seu medicamento",
        rows=[
            ("Medicamento", result.medication_name),
            ("Princípio ativo", result.active_ingredient or "-"),
            ("Dose registrada", result.dose_per_administration),
            ("Frequência", result.frequency),
            ("Duração", result.duration or "não informada"),
        ],
    )


def _patient_section(bundle: ReportEvidenceBundle) -> Section:
    patient = bundle.patient_context
    if patient is None:
        return Section("Dados do paciente")
    return Section(
        "Dados do paciente",
        rows=[
            (PROFILE.get(name, name), STATE.get(str(value)) or label_for_code(str(value)))
            for name, value in patient.clinical_profile.items()
        ],
    )


def _missing_section(bundle: ReportEvidenceBundle, title: str) -> Section:
    patient = bundle.patient_context
    return Section(
        title, items=[MISSING.get(item, item) for item in patient.missing_data] if patient else []
    )


def _alerts_section(bundle: ReportEvidenceBundle) -> Section:
    result = bundle.prescription_result
    return Section(
        "Alertas",
        items=[
            ". ".join(
                part.rstrip(".")
                for part in (
                    f"{alert.title or alert.code} ({RISK.get(alert.severity, alert.severity)})",
                    alert.evidence_summary,
                    alert.recommendation or "",
                )
                if part
            )
            + "."
            for alert in (result.alerts if result else [])
        ],
    )


def _sources_section(evidence: list[dict[str, Any]]) -> Section:
    sources = {
        str(item["source_id"]): (
            f"{SOURCE_NAMES.get(str(item['source_name']), item['source_name'])} "
            f"[{item['source_id']}], {item['jurisdiction']}, "
            f"{VALIDATION.get(str(item['validation_status']), item['validation_status'])}"
        )
        for item in evidence
    }
    return Section("Fontes", items=list(sources.values()))


def _protocol_section(bundle: ReportEvidenceBundle) -> Section:
    result = bundle.protocol_run_result
    if result is None:
        return Section("Protocolo rápido")
    severity = str(result.get("protocol_severity") or "-")
    rows = [
        ("Protocolo", str(result.get("protocol_title") or "-")),
        ("Versão", str(result.get("protocol_version") or "-")),
        ("Categoria", str(result.get("protocol_category") or "-")),
        ("Gravidade", SEVERITY.get(severity, severity)),
        ("Paciente", str(result.get("patient_reference") or "-")),
        ("Sinais registrados", "; ".join(result.get("triage_flags") or []) or "-"),
    ]
    calculated = [
        ". ".join(
            str(part).rstrip(".")
            for part in (
                f"{item.get('label')}: {item.get('value')}",
                item.get("formula"),
                item.get("warning"),
            )
            if part
        )
        + "."
        for item in result.get("calculated_values") or []
    ]
    return Section("Protocolo rápido", rows=rows, items=calculated)


def _reconciliation_section(bundle: ReportEvidenceBundle) -> Section:
    if bundle.reconciliation_result is None:
        return Section("Reconciliação clínica")
    summary = bundle.reconciliation_result.get("summary", {})
    rows = [(RECONCILIATION.get(key, key), str(value)) for key, value in summary.items()]
    return Section("Reconciliação clínica", rows=rows)


def _audit_section(bundle: ReportEvidenceBundle) -> Section:
    if bundle.audit_result is None:
        return Section("Auditoria")
    rows = [
        ("Eventos", str(bundle.audit_result.get("total_events", 0))),
        ("Filtros", _short_json(bundle.audit_result.get("filters", {}))),
    ]
    return Section("Auditoria", rows=rows)


def _short_json(value: Any) -> str:
    if value is None:
        return "-"
    text = str(value)
    return text if len(text) <= 500 else f"{text[:500]}... (cortado: {len(text)} caracteres)"
