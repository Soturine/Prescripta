from __future__ import annotations

import time
from typing import Any

from sqlalchemy.orm import Session

from app.reports.schemas import (
    ReportEvidenceBundle,
    ReportNarrativeComposition,
    ReportNarrativeSchema,
)
from app.reports.templates import PROMPT_VERSIONS, RISK, STATUS, prompt_for_report_type
from app.services.ai_settings import AIConfigurationError, AISettingsService
from app.services.narrative_guard import assert_narrative_is_supported

RESERVED_AI_OUTPUT_FIELDS = {
    "risk_level",
    "status",
    "blocked",
    "block",
    "severity",
    "dose",
    "daily_dose",
    "accumulated_dose",
    "duration",
    "rules_fired",
    "rule_id",
    "source",
    "sources",
    "source_id",
    "jurisdiction",
    "validation_status",
    "final_decision",
}


def prompt_version_for(report_type: str) -> str:
    return PROMPT_VERSIONS.get(report_type, "report_generic_v0.8.1")


class AIReportComposer:
    def __init__(self, db: Session) -> None:
        self.db = db

    def compose(
        self, bundle: ReportEvidenceBundle, *, allow_external: bool = False
    ) -> ReportNarrativeComposition:
        ai_service = AISettingsService(self.db)
        config = ai_service.runtime_config()
        prompt_version = prompt_version_for(bundle.report_type)
        start = time.perf_counter()
        if allow_external and bundle.ai_context.allow_external_ai:
            try:
                given = self._ai_safe_bundle(bundle)
                raw = ai_service.complete_json(
                    system_instructions=prompt_for_report_type(bundle.report_type),
                    payload={
                        "prompt_version": prompt_version,
                        "evidence_bundle_hash": bundle.hash(),
                        "report_evidence_bundle": given,
                    },
                    purpose=f"report_{bundle.report_type}",
                    # Todo relatório nasce de paciente, importação ou trilha de auditoria.
                    data_classification="sensitive",
                    config=config,
                )
                self._assert_no_reserved_fields(raw)
                narrative = ReportNarrativeSchema.model_validate(raw)
                self._assert_valid_sources(bundle, narrative)
                assert_narrative_is_supported(narrative.model_dump(exclude={"confidence"}), given)
                return ReportNarrativeComposition(
                    narrative=narrative,
                    provider=config.provider,
                    model=config.model,
                    prompt_version=prompt_version,
                    ai_used=True,
                    fallback_used=False,
                    status="ai_generated",
                    response_time_ms=self._elapsed_ms(start),
                )
            except Exception as exc:  # pragma: no cover - defensive provider fallback
                fallback = self._fallback_narrative(
                    bundle,
                    warning=(
                        "Narrativa externa indisponível ou inválida; "
                        "fallback deterministico acionado."
                    ),
                )
                return ReportNarrativeComposition(
                    narrative=fallback,
                    provider=config.provider,
                    model=config.model,
                    prompt_version=prompt_version,
                    ai_used=False,
                    fallback_used=True,
                    status="fallback_after_ai_error",
                    response_time_ms=self._elapsed_ms(start),
                    error_summary=self._safe_error(exc),
                )

        fallback = self._fallback_narrative(
            bundle,
            warning=(
                "Pré-visualização sem IA; a narrativa externa só é composta ao emitir o relatório."
                if bundle.ai_context.allow_external_ai
                else "Chamadas externas de IA desabilitadas ou provider fallback ativo."
            ),
        )
        return ReportNarrativeComposition(
            narrative=fallback,
            provider=config.provider,
            model=config.model,
            prompt_version=prompt_version,
            ai_used=False,
            fallback_used=True,
            status="fallback",
            response_time_ms=self._elapsed_ms(start),
        )

    def _fallback_narrative(
        self,
        bundle: ReportEvidenceBundle,
        *,
        warning: str,
    ) -> ReportNarrativeSchema:
        if bundle.prescription_result is not None:
            prescription = bundle.prescription_result
            alert_count = len(prescription.alerts)
            missing = bundle.patient_context.missing_data if bundle.patient_context else []
            guidance_parts = [
                (
                    "Siga a orientação do profissional responsável e não altere dose "
                    "por conta própria."
                ),
            ]
            if prescription.alerts:
                guidance_parts.append(
                    "Há cuidados registrados para esta prescrição; confirme sinais "
                    "de alerta e monitoramento."
                )
            if any("activity" in alert.code.lower() for alert in prescription.alerts):
                guidance_parts.append(
                    "Evite dirigir, operar máquinas ou trabalhar em altura até saber "
                    "como seu corpo reage."
                )
            if bundle.metadata.get("patient_counseling"):
                guidance_parts.extend(
                    bundle.metadata["patient_counseling"].get("orientation_points", [])[:3]
                )
            return ReportNarrativeSchema(
                executive_summary=(
                    f"Checagem registrada para {prescription.medication_name}: "
                    f"situação {STATUS.get(prescription.status, prescription.status).lower()}, "
                    f"risco {RISK.get(prescription.risk_level, prescription.risk_level).lower()}, "
                    f"{alert_count} alerta(s)."
                ),
                professional_explanation=(
                    "A conclusão foi produzida por regras determinísticas do Prescripta. "
                    "O texto apenas organiza os achados já registrados."
                ),
                patient_guidance=" ".join(guidance_parts),
                evidence_summary=(
                    "Evidências usadas: " + ", ".join(source.source_id for source in bundle.sources)
                    if bundle.sources
                    else "Não há fonte adicional cadastrada no bundle."
                ),
                missing_data_note=(
                    "Dados faltantes: " + ", ".join(missing)
                    if missing
                    else "Não foram identificados dados faltantes principais."
                ),
                functional_context_note=self._functional_note(bundle),
                safety_counseling_summary=self._safety_summary(bundle),
                limitations_note=(
                    "Análise demonstrativa: não substitui bula validada, protocolo local "
                    "ou avaliação profissional."
                ),
                human_review_note=(
                    "Revisão humana necessária."
                    if prescription.status != "liberado" or prescription.risk_level != "baixo"
                    else "Sem bloqueio pelas regras cadastradas; manter decisão profissional."
                ),
                source_note=self._source_note(bundle),
                confidence=0.62,
                requires_human_review=(
                    prescription.status != "liberado" or prescription.risk_level != "baixo"
                ),
                warnings=[warning],
                cited_source_ids=[source.source_id for source in bundle.sources],
            )
        if bundle.reconciliation_result is not None:
            summary = bundle.reconciliation_result.get("summary", {})
            return ReportNarrativeSchema(
                executive_summary=(
                    f"Reconciliação clínica do lote #{bundle.metadata.get('batch_id')}: "
                    f"{summary.get('total', 0)} item(ns) avaliados."
                ),
                reconciliation_summary=(
                    "Itens novos, duplicados, conflitos e decisões foram mantidos conforme "
                    "a reconciliação registrada. A IA não altera aceitação ou rejeição."
                ),
                limitations_note="Importação assistida depende de revisão humana e consentimento.",
                human_review_note="Conflitos e pendências exigem revisor responsável.",
                source_note=self._source_note(bundle),
                confidence=0.6,
                requires_human_review=True,
                warnings=[warning],
                cited_source_ids=[source.source_id for source in bundle.sources],
            )
        if bundle.audit_result is not None:
            return ReportNarrativeSchema(
                executive_summary=(
                    "Relatório de auditoria com "
                    f"{bundle.audit_result.get('total_events', 0)} evento(s)."
                ),
                professional_explanation=(
                    "Eventos foram listados conforme filtros aplicados, preservando metadados "
                    "necessários e omitindo segredos."
                ),
                limitations_note=(
                    "Auditoria reflete os eventos registrados até a geração do relatório."
                ),
                human_review_note="Eventos críticos devem ser revisados por perfil autorizado.",
                source_note="Fonte: trilha de auditoria interna do Prescripta.",
                confidence=0.7,
                requires_human_review=False,
                warnings=[warning],
            )
        if bundle.protocol_run_result is not None:
            run = bundle.protocol_run_result
            return ReportNarrativeSchema(
                executive_summary=(
                    f"Execução registrada do protocolo {run.get('protocol_title')}: "
                    f"{len(run.get('selected_step_orders') or [])} passo(s) marcado(s) e "
                    f"{len(run.get('triage_flags') or [])} sinal(is) registrado(s)."
                ),
                limitations_note=(
                    "Protocolo demonstrativo: não substitui o protocolo institucional nem a "
                    "avaliação de quem atende."
                ),
                warnings=[warning],
            )
        return ReportNarrativeSchema(
            executive_summary="Relatório montado com os dados registrados.",
            limitations_note="Sem dados clínicos suficientes para um texto detalhado.",
            warnings=[warning],
        )

    def _functional_note(self, bundle: ReportEvidenceBundle) -> str:
        profile = bundle.patient_context.functional_profile if bundle.patient_context else []
        if not profile:
            return "Perfil funcional ausente ou incompleto."
        return "Perfil funcional considerado: " + ", ".join(profile) + "."

    def _safety_summary(self, bundle: ReportEvidenceBundle) -> str:
        counseling = bundle.metadata.get("patient_counseling") if bundle.metadata else None
        if not counseling:
            return "Resumo prático de segurança não disponível para este bundle."
        points = counseling.get("orientation_points", [])
        red_flags = counseling.get("red_flags", [])
        text = "Orientações principais: " + ", ".join(points[:4]) if points else ""
        if red_flags:
            text = f"{text} Sinais de alerta: {', '.join(red_flags[:4])}."
        return text or "Resumo prático de segurança sem itens principais."

    def _source_note(self, bundle: ReportEvidenceBundle) -> str:
        if not bundle.sources:
            return "Sem fontes adicionais cadastradas."
        return "; ".join(
            (
                f"{source.source_id}: {source.source_name} "
                f"[{source.jurisdiction}, {source.validation_status}]"
            )
            for source in bundle.sources
        )

    def _assert_no_reserved_fields(self, raw: dict[str, Any]) -> None:
        invalid = RESERVED_AI_OUTPUT_FIELDS.intersection(raw)
        if invalid:
            raise AIConfigurationError(
                "Resposta de IA tentou retornar campo reservado: " + ", ".join(sorted(invalid))
            )

    def _assert_valid_sources(
        self,
        bundle: ReportEvidenceBundle,
        narrative: ReportNarrativeSchema,
    ) -> None:
        valid_source_ids = {source.source_id for source in bundle.sources}
        invalid = [
            source_id
            for source_id in narrative.cited_source_ids
            if source_id not in valid_source_ids
        ]
        if invalid:
            raise AIConfigurationError(
                "Resposta de IA citou fonte inexistente: " + ", ".join(invalid)
            )

    def _ai_safe_bundle(self, bundle: ReportEvidenceBundle) -> dict[str, Any]:
        payload = bundle.model_dump(mode="json")
        patient_context = payload.get("patient_context")
        if isinstance(patient_context, dict):
            reference = str(patient_context.get("patient_reference") or "Paciente")
            patient_id = str(
                bundle.metadata.get("audit_id") or bundle.metadata.get("batch_id") or "0"
            )
            if not reference.startswith("Paciente #"):
                patient_context["patient_reference"] = f"Paciente #P-{patient_id.zfill(5)}"
        metadata = payload.get("metadata")
        if isinstance(metadata, dict):
            for key in ("user_name", "user_email", "patient_name", "phone", "email", "document"):
                metadata.pop(key, None)
        ai_context = payload.get("ai_context")
        if isinstance(ai_context, dict):
            ai_context["send_identifiable_data"] = False
        return payload

    def _elapsed_ms(self, start: float) -> int:
        return int((time.perf_counter() - start) * 1000)

    def _safe_error(self, exc: Exception) -> str:
        text = str(exc) or type(exc).__name__
        return text[:300]
