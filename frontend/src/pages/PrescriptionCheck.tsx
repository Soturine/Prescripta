import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Download,
  FileJson,
  FileText,
  FlaskConical,
  HelpCircle,
  History,
  ListChecks,
  Route,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import AlertCard from "../components/AlertCard";
import AlternativeMedicationsCard from "../components/AlternativeMedicationsCard";
import ClinicalContextGraphCard from "../components/ClinicalContextGraphCard";
import CompatibilityBadge from "../components/CompatibilityBadge";
import DoseAccumulationCard from "../components/DoseAccumulationCard";
import EmptyState from "../components/EmptyState";
import LoadingState from "../components/LoadingState";
import MedicationOrganProcessingCard from "../components/MedicationOrganProcessingCard";
import ForeignCatalogNotice from "../components/ForeignCatalogNotice";
import PortugueseTextNotice from "../components/PortugueseTextNotice";
import OverrideReviews from "../components/OverrideReviews";
import PageHeader from "../components/PageHeader";
import PatientRiskFactorsCard from "../components/PatientRiskFactorsCard";
import PrescriptionForm, { type ChosenRecords } from "../components/PrescriptionForm";
import RagEvidencePanel from "../components/RagEvidencePanel";
import RiskBadge from "../components/RiskBadge";
import SourceBadge from "../components/SourceBadge";
import Badge from "../components/ui/Badge";
import Modal from "../components/ui/Modal";
import StatusPanel from "../components/ui/StatusPanel";
import { useAuth } from "../context/AuthContext";
import {
  checkPrescription,
  downloadPatientGuidanceReport,
  downloadPrescriptionTechnicalReport,
  exportPrescriptionJson,
  explainPrescription,
  fetchPrescriptionEvidence,
  fetchPrescriptionReportPreview,
  fetchPrescriptionTimeline,
  fetchMedications,
  fetchPatients,
  requestDecisionOverride,
} from "../services/api";
import { authErrorCode } from "../services/account";
import { nothingToShow } from "../services/network";
import type {
  FunctionalContextSummary,
  MissingDataMode,
  PatientCounselingResponse,
  PrescriptionCheckPayload,
  PrescriptionCheckResult,
  PrescriptionExplanationPayload,
} from "../types/prescription";
import type { DecisionEvidenceItem, DecisionTimelineItem, ReportPreview } from "../types/report";
import { formatClinicalValue } from "../utils/clinicalVocabulary";
import { formatMissing } from "../utils/clinicalAnswers";
import { formatAdverseEffect, formatStatus } from "../utils/formatters";

export default function PrescriptionCheck() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const { t } = useTranslation();
  const [lastPayload, setLastPayload] = useState<PrescriptionCheckPayload | null>(null);
  const [anonymizedReport, setAnonymizedReport] = useState(false);
  const [viewMode, setViewMode] = useState<"clinical" | "technical">("clinical");
  const [overrideOpen, setOverrideOpen] = useState(false);
  const [overrideReason, setOverrideReason] = useState("");
  const [chosen, setChosen] = useState<ChosenRecords>({});
  // A mesma chave da escolha no formulário: uma leitura só.
  const patientsQuery = useQuery({ queryKey: ["patients", "picker", ""], queryFn: () => fetchPatients(), staleTime: 20_000 });
  const medicationsQuery = useQuery({ queryKey: ["medications", "picker", ""], queryFn: () => fetchMedications(), staleTime: 20_000 });
  const checkMutation = useMutation({
    mutationFn: checkPrescription,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const explanationMutation = useMutation({
    mutationFn: explainPrescription,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const noWeight = checkMutation.isError && authErrorCode(checkMutation.error) === "weight_required";
  const auditId = checkMutation.data?.audit_id ?? null;
  const reportPreviewQuery = useQuery({
    queryKey: ["prescription-report-preview", auditId, anonymizedReport],
    queryFn: () => fetchPrescriptionReportPreview(Number(auditId), anonymizedReport),
    enabled: Boolean(auditId),
  });
  const evidenceQuery = useQuery({
    queryKey: ["prescription-evidence", auditId],
    queryFn: () => fetchPrescriptionEvidence(Number(auditId)),
    enabled: Boolean(auditId),
  });
  const timelineQuery = useQuery({
    queryKey: ["prescription-timeline", auditId],
    queryFn: () => fetchPrescriptionTimeline(Number(auditId)),
    enabled: Boolean(auditId),
  });
  const technicalReportMutation = useMutation({
    mutationFn: () => downloadPrescriptionTechnicalReport(Number(auditId), anonymizedReport),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["reports"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const patientGuidanceMutation = useMutation({
    mutationFn: () => downloadPatientGuidanceReport(Number(auditId)),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["reports"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const exportJsonMutation = useMutation({
    mutationFn: () => exportPrescriptionJson(Number(auditId), anonymizedReport),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const overrideMutation = useMutation({
    mutationFn: () => requestDecisionOverride(Number(auditId), overrideReason),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["decision-overrides"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });

  const isLoading = patientsQuery.isLoading || medicationsQuery.isLoading;
  const loadFailed = nothingToShow(patientsQuery) || nothingToShow(medicationsQuery);
  const hasRequiredData = Boolean(patientsQuery.data?.total && medicationsQuery.data?.total);
  const selectedMedication = lastPayload ? chosen.medication : undefined;
  const canGenerateTechnical = can("report.create");
  const canGenerateGuidance = can("patient_guidance.create");
  const canExport = can("report.read");
  const isTechnicalMode = viewMode === "technical";
  const overrideAllowed = Boolean(
    checkMutation.data
      && can("prescription.override")
      && checkMutation.data.decision.override_policy.allowed
      && checkMutation.data.decision.decision_status !== "blocked"
      && checkMutation.data.decision.highest_severity !== "critico",
  );

  async function handleSubmit(payload: PrescriptionCheckPayload, records: ChosenRecords) {
    setLastPayload(payload);
    setChosen(records);
    explanationMutation.reset();
    overrideMutation.reset();
    setOverrideReason("");
    try {
      await checkMutation.mutateAsync(payload);
    } catch {
      // O estado da mutation apresenta o erro sem criar rejection não tratada no submit.
    }
  }

  async function handleContextualAnswer(answer: string) {
    if (!lastPayload) {
      return;
    }
    const nextPayload = { ...lastPayload, contextual_activity_answer: answer };
    setLastPayload(nextPayload);
    try {
      await checkMutation.mutateAsync(nextPayload);
    } catch {
      // A decisão anterior permanece visível; nenhuma resposta contextual é presumida.
    }
  }

  function buildExplanationPayload(): PrescriptionExplanationPayload | null {
    const result = checkMutation.data;
    if (!result) {
      return null;
    }
    return { audit_id: result.audit_id };
  }

  async function handleExplain() {
    const payload = buildExplanationPayload();
    if (!payload) {
      return;
    }
    try {
      await explanationMutation.mutateAsync(payload);
    } catch {
      // A falha explicativa não altera a decisão clínica persistida.
    }
  }

  const canExplain = Boolean(buildExplanationPayload());

  return (
    <div className="grid gap-6">
      <PageHeader
        title={t("prescription.title")}
        description={t("prescription.description")}
      />
      <ForeignCatalogNotice />
      <PortugueseTextNotice />
      {can("prescription.override") ? <OverrideReviews /> : null}

      <section className="surface-card p-4 sm:p-6">
        {isLoading ? <LoadingState label={t("prescription.loading")} /> : null}
        {loadFailed ? (
          <StatusPanel
            actions={<button className="btn-secondary" onClick={() => { void patientsQuery.refetch(); void medicationsQuery.refetch(); }} type="button">{t("common.tryAgain")}</button>}
            title={t("picker.failed")}
            tone="danger"
          >
            {t("prescription.loadErrorBody")}
          </StatusPanel>
        ) : null}
        {!isLoading && !loadFailed && !hasRequiredData ? (
          <EmptyState title={t("prescription.missingData")} />
        ) : null}
        {!isLoading && !loadFailed && hasRequiredData ? (
          <PrescriptionForm
            disabled={checkMutation.isPending}
            findMedications={fetchMedications}
            findPatients={fetchPatients}
            onEdit={() => {
              if (checkMutation.data || checkMutation.isError) checkMutation.reset();
              explanationMutation.reset();
            }}
            onSubmit={handleSubmit}
          />
        ) : null}
        {checkMutation.isError ? <div className="mt-4"><StatusPanel title={t(noWeight ? "prescription.weightRequiredTitle" : "prescription.errorTitle")} tone={noWeight ? "warning" : "danger"}>{t(noWeight ? "prescription.weightRequiredBody" : "prescription.errorBody")}</StatusPanel></div> : null}
      </section>

      {checkMutation.data ? (
        <section className="grid gap-4">
          <DecisionBanner
            medicationName={selectedMedication?.brand_name}
            patientName={chosen.patient?.name}
            result={checkMutation.data}
          />
          <AlertGroups alerts={checkMutation.data.alerts} />
          <div className="surface-card p-5 sm:p-6">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-lg font-bold text-ink">{t("prescription.result")}</h2>
              </div>
              <div className="flex flex-wrap gap-2">
                <RiskBadge status={checkMutation.data.decision.prescription_status} />
                <RiskBadge level={checkMutation.data.decision.highest_severity} />
                <CompatibilityBadge level={checkMutation.data.compatibility.level} />
              </div>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <button
                className={viewMode === "clinical" ? "btn-primary" : "btn-secondary"}
                onClick={() => setViewMode("clinical")}
                type="button"
              >
                <ShieldCheck aria-hidden="true" className="h-4 w-4" />
                {t("prescription.clinicalMode")}
              </button>
              {canGenerateTechnical ? (
                <button
                  className={viewMode === "technical" ? "btn-primary" : "btn-secondary"}
                  onClick={() => setViewMode("technical")}
                  type="button"
                >
                  <FileJson aria-hidden="true" className="h-4 w-4" />
                  {t("prescription.technicalMode")}
                </button>
              ) : null}
              {overrideAllowed ? (
                <button className="btn-secondary" onClick={() => setOverrideOpen(true)} type="button">
                  <AlertTriangle aria-hidden="true" className="h-4 w-4" />
                  {t("prescription.requestOverride")}
                </button>
              ) : null}
              {can("research.study.write") ? (
                <Link
                  className="btn-secondary"
                  to={`/research?finding=${checkMutation.data.audit_id}&medication=${encodeURIComponent(selectedMedication?.active_ingredient ?? selectedMedication?.brand_name ?? "Medication exposure")}&outcome=${encodeURIComponent(checkMutation.data.alerts[0]?.title ?? "Safety outcome")}`}
                >
                  <FlaskConical aria-hidden="true" className="h-4 w-4" />
                  {t("prescription.exploreRwe")}
                </Link>
              ) : null}
            </div>
            <div className="mt-4 grid gap-2 text-sm text-slate-600 sm:grid-cols-2">
              <div>
                {t("prescription.humanReview")}:{" "}
                <span className="font-semibold text-ink">
                  {checkMutation.data.decision.human_review_required ? t("prescription.yes") : t("prescription.no")}
                </span>
              </div>
              <div>
                {t("prescription.audit")}:{" "}
                <span className="font-semibold text-ink">#{checkMutation.data.audit_id}</span>
              </div>
              <div className="sm:col-span-2">
                {t("prescription.medicationSource")}:{" "}
                {selectedMedication ? (
                  <SourceBadge
                    jurisdiction={selectedMedication.source_jurisdiction}
                    source={selectedMedication.evidence_source_type}
                    status={selectedMedication.validation_status}
                  />
                ) : (
                  "-"
                )}
              </div>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-4">
              <button
                className="btn-secondary"
                disabled={!canExplain || explanationMutation.isPending}
                onClick={handleExplain}
                title={t("prescription.explainAI")}
                type="button"
              >
                <Sparkles aria-hidden="true" className="h-4 w-4" />
                {explanationMutation.isPending ? t("prescription.explaining") : t("prescription.explainAI")}
              </button>
              {explanationMutation.data ? (
                <span className="rounded-lg bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-600">
                  {explanationMutation.data.used_fallback
                    ? t("prescriptionCheckPage.deterministicFallback")
                    : t("prescription.configuredProvider")}
                </span>
              ) : null}
              {explanationMutation.isError ? (
                <span className="text-sm font-semibold text-danger">
                  {t("prescription.explanationError")}
                </span>
              ) : null}
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-4">
              <label className="flex min-h-10 items-center gap-2 rounded-lg border border-slate-200 bg-surface px-3 text-sm font-semibold text-slate-700">
                <input
                  checked={anonymizedReport}
                  className="h-4 w-4 accent-ocean"
                  onChange={(event) => setAnonymizedReport(event.target.checked)}
                  type="checkbox"
                />
                {t("prescription.anonymized")}
              </label>
              {canGenerateTechnical ? (
                <button
                  className="btn-secondary"
                  disabled={technicalReportMutation.isPending}
                  onClick={() => technicalReportMutation.mutate()}
                  title={t("prescriptionCheckPage.downloadTechnical")}
                  type="button"
                >
                  <Download aria-hidden="true" className="h-4 w-4" />
                  {technicalReportMutation.isPending
                    ? t("common.generating")
                    : t("prescriptionCheckPage.downloadTechnical")}
                </button>
              ) : null}
              {canGenerateGuidance ? (
                <button
                  className="btn-secondary"
                  disabled={patientGuidanceMutation.isPending}
                  onClick={() => patientGuidanceMutation.mutate()}
                  title={t("prescriptionCheckPage.downloadGuidance")}
                  type="button"
                >
                  <FileText aria-hidden="true" className="h-4 w-4" />
                  {patientGuidanceMutation.isPending
                    ? t("common.generating")
                    : t("prescriptionCheckPage.downloadGuidance")}
                </button>
              ) : null}
              {canExport ? (
                <button
                  className="btn-secondary"
                  disabled={exportJsonMutation.isPending}
                  onClick={() => exportJsonMutation.mutate()}
                  title={t("common.exportJson")}
                  type="button"
                >
                  <FileJson aria-hidden="true" className="h-4 w-4" />
                  {t("common.exportJson")}
                </button>
              ) : null}
              {[technicalReportMutation, patientGuidanceMutation, exportJsonMutation].some(
                (mutation) => mutation.isError,
              ) ? (
                <span className="text-sm font-semibold text-danger">
                  {t("prescriptionCheckPage.fileError")}
                </span>
              ) : null}
            </div>
          </div>

          <DoseAccumulationCard summary={checkMutation.data.dose_summary} />

          <ClinicalIntelligenceCards
            dose={checkMutation.data.dose_intelligence}
            policy={checkMutation.data.prescribing_policy}
            psychotropic={checkMutation.data.psychotropic_safety}
            technical={isTechnicalMode}
          />

          <PatientDataConsideredCard
            clinicalView={checkMutation.data.clinical_view}
            patientBundle={checkMutation.data.patient_knowledge_bundle}
            technical={isTechnicalMode}
          />

          {isTechnicalMode ? (
            <ReportSummaryCard
              isLoading={reportPreviewQuery.isLoading}
              preview={reportPreviewQuery.data ?? null}
            />
          ) : null}

          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <PatientCounselingCard counseling={checkMutation.data.patient_counseling} />
            <FunctionalContextCard
              context={checkMutation.data.patient_counseling?.functional_context ?? null}
              onAnswer={handleContextualAnswer}
            />
            <MissingDataCard mode={checkMutation.data.missing_data_mode} />
            <PracticalSafetySummaryCard counseling={checkMutation.data.patient_counseling} />
          </div>

          {isTechnicalMode ? (
          <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
            <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.compatibility")}</h2>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <CompatibilityBadge level={checkMutation.data.compatibility.level} />
              <span className="text-sm font-semibold text-slate-600">
                {t("prescriptionCheckPage.demoScore", { score: checkMutation.data.compatibility.score })}
              </span>
            </div>
            <p className="mt-3 text-sm leading-6 text-slate-600">
              {checkMutation.data.compatibility.educational_notice}
            </p>
            {checkMutation.data.compatibility.reasons.length ? (
              <ul className="mt-3 grid gap-2 text-sm text-slate-600">
                {checkMutation.data.compatibility.reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            ) : null}
          </section>
          ) : null}

          {isTechnicalMode ? (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <PatientRiskFactorsCard factors={checkMutation.data.patient_factors_considered} />
            <MedicationOrganProcessingCard factors={checkMutation.data.medication_factors_considered} />
          </div>
          ) : null}

          {isTechnicalMode ? <RagEvidencePanel evidence={checkMutation.data.rag_evidence} /> : null}

          {isTechnicalMode ? (
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <DecisionEvidenceCard evidence={evidenceQuery.data ?? []} />
            <DecisionTimelineCard timeline={timelineQuery.data ?? []} />
          </div>
          ) : null}

          <AlternativeMedicationsCard alternatives={checkMutation.data.alternatives} />

          {isTechnicalMode ? (
            <ClinicalContextGraphCard graph={checkMutation.data.clinical_context_graph} />
          ) : null}

          {explanationMutation.data ? (
            <section className="rounded-lg border border-cyan-100 bg-surface p-5 shadow-sm">
              <div className="flex items-start gap-3">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-cyan-50 text-ocean">
                  <FileText aria-hidden="true" className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.explanation")}</h2>
                  <p className="mt-1 text-sm leading-6 text-slate-600">
                    {explanationMutation.data.simple_explanation}
                  </p>
                </div>
              </div>

              <div className="mt-5 grid grid-cols-1 gap-4 lg:grid-cols-[1.1fr_0.9fr]">
                <div className="rounded-lg border border-slate-100 bg-slate-50 p-4">
                  <h3 className="text-sm font-bold text-ink">{t("prescriptionCheckPage.technicalSummary")}</h3>
                  <p className="mt-2 text-sm leading-6 text-slate-600">
                    {explanationMutation.data.technical_summary}
                  </p>
                </div>

                <div className="rounded-lg border border-slate-100 bg-slate-50 p-4">
                  <h3 className="text-sm font-bold text-ink">{t("prescriptionCheckPage.reviewQuestions")}</h3>
                  <ul className="mt-2 grid gap-2 text-sm leading-6 text-slate-600">
                    {explanationMutation.data.review_questions.map((question) => (
                      <li key={question}>{question}</li>
                    ))}
                  </ul>
                </div>
              </div>

              <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm font-medium leading-6 text-amber-900">
                {explanationMutation.data.educational_notice}
              </p>
              {explanationMutation.data.missing_patient_data.length ? (
                <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-4">
                  <h3 className="text-sm font-bold text-ink">{t("prescriptionCheckPage.stillMissing")}</h3>
                  <p className="mt-2 text-sm text-slate-600">
                    {explanationMutation.data.missing_patient_data.join(", ")}
                  </p>
                </div>
              ) : null}
              {explanationMutation.data.how_to_explain_to_patient ? (
                <div className="mt-4 rounded-lg border border-cyan-100 bg-cyan-50 p-4">
                  <h3 className="text-sm font-bold text-ink">{t("prescriptionCheckPage.howToExplain")}</h3>
                  <p className="mt-2 text-sm leading-6 text-slate-700">
                    {explanationMutation.data.how_to_explain_to_patient}
                  </p>
                </div>
              ) : null}
            </section>
          ) : null}
        </section>
      ) : null}

      <Modal
        description={t("prescriptionCheckPage.overrideDescription")}
        onClose={() => setOverrideOpen(false)}
        open={overrideOpen}
        title={t("prescriptionCheckPage.overrideTitle")}
      >
        <label className="grid gap-1.5">
          <span className="label">{t("prescriptionCheckPage.overrideReason")}</span>
          <textarea className="field min-h-32 resize-y" maxLength={2000} minLength={10} onChange={(event) => setOverrideReason(event.target.value)} value={overrideReason} />
          <span className="field-hint">{t("prescriptionCheckPage.overrideHint")}</span>
        </label>
        {overrideMutation.isError ? <p className="field-error mt-3" role="alert">{t("prescriptionCheckPage.overrideError")}</p> : null}
        {overrideMutation.isSuccess ? <p className="mt-3 text-sm font-bold text-emerald-700" role="status">{t("prescriptionCheckPage.overrideSuccess")}</p> : null}
        <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button className="btn-secondary" onClick={() => setOverrideOpen(false)} type="button">{t("common.cancel")}</button>
          <button className="btn-primary" disabled={overrideReason.trim().length < 10 || overrideMutation.isPending || overrideMutation.isSuccess} onClick={() => overrideMutation.mutate()} type="button">{overrideMutation.isPending ? t("prescriptionCheckPage.recording") : overrideMutation.isSuccess ? t("prescriptionCheckPage.requestRecorded") : t("prescriptionCheckPage.recordRequest")}</button>
        </div>
      </Modal>
    </div>
  );
}

const PRIORITY: Record<string, number> = { critico: 0, alto: 1, moderado: 2, baixo: 3 };

/** O que motiva a decisão aparece aberto; aviso de baixo risco fica acessível sem competir com ele. */
function AlertGroups({ alerts }: { alerts: PrescriptionCheckResult["alerts"] }) {
  const { t } = useTranslation();
  const ordered = [...alerts].sort((left, right) => (PRIORITY[left.severity] ?? 0) - (PRIORITY[right.severity] ?? 0));
  const low = ordered.filter((alert) => alert.severity === "baixo");
  const main = ordered.filter((alert) => alert.severity !== "baixo");
  if (!alerts.length) return <p className="text-sm text-slate-600">{t("prescription.alerts.none")}</p>;
  return (
    <section aria-label={t("prescription.alerts.title")} className="grid gap-3">
      {main.map((alert, index) => <AlertCard alert={alert} key={`${alert.code}-${index}`} />)}
      {low.length ? (
        <details className="surface-card px-5 py-3">
          <summary className="flex min-h-9 cursor-pointer items-center text-sm font-bold text-ocean">{t("prescription.alerts.low", { total: low.length })}</summary>
          <div className="mt-3 grid gap-3">{low.map((alert, index) => <AlertCard alert={alert} key={`${alert.code}-${index}`} />)}</div>
        </details>
      ) : null}
    </section>
  );
}

const DECISION_BANDS = {
  evaluated_no_issue: "clear",
  not_evaluated: "insufficient",
  insufficient_data: "insufficient",
  insufficient_coverage: "insufficient",
  review_required: "review",
  blocked: "blocked",
} as const;

function DecisionBanner({ result, patientName, medicationName }: {
  result: PrescriptionCheckResult;
  patientName?: string;
  medicationName?: string;
}) {
  const { t } = useTranslation();
  const { decision } = result;
  const band = DECISION_BANDS[decision.decision_status];
  return (
    <section
      className="decision-band border border-t-0 border-slate-200 bg-surface px-5 pb-6 sm:px-6"
      data-state={band}
      role={band === "blocked" || band === "review" ? "alert" : "status"}
    >
      <h2 className="mt-2 text-2xl font-bold text-ink sm:text-3xl">{t(`prescription.decision.${decision.decision_status}`)}</h2>
      {patientName && medicationName ? <p className="mt-1 text-sm font-semibold text-slate-600">{t("prescription.decision.subject", { medication: medicationName, patient: patientName })}</p> : null}
      <p className="mt-3 max-w-[72ch] leading-7 text-slate-700">{decision.recommendation}</p>
      <div className="mt-4 flex flex-wrap gap-2">
        <Badge tone={decision.coverage.sufficient ? "success" : "warning"}>{t("prescription.decision.coverage", { status: t(`prescription.coverageStatus.${decision.coverage.status}`, { defaultValue: t("prescription.coverageStatus.not_covered") }) })}</Badge>
        <Badge>{t("prescription.decision.number", { id: result.audit_id })}</Badge>
        <RiskBadge level={decision.highest_severity} />
      </div>
      {decision.required_actions.length ? (
        <div className="mt-5">
          <h3 className="text-sm font-bold text-ink">{t("prescription.decision.actions")}</h3>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm leading-6 text-slate-700">{decision.required_actions.map((action) => <li key={action}>{action}</li>)}</ul>
        </div>
      ) : null}
    </section>
  );
}

function ClinicalIntelligenceCards({
  dose,
  policy,
  psychotropic,
  technical,
}: {
  dose: PrescriptionCheckResult["dose_intelligence"];
  policy: PrescriptionCheckResult["prescribing_policy"];
  psychotropic: PrescriptionCheckResult["psychotropic_safety"];
  technical: boolean;
}) {
  const { t } = useTranslation();
  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
      <section className="rounded-lg border border-cyan-100 bg-surface p-5 shadow-sm">
        <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.dose")}</h2>
        <p className="mt-2 text-sm text-slate-600">{t(`prescription.doseStatus.${dose.status}`, { defaultValue: formatStatus(dose.status) })}</p>
        <p className="mt-1 text-sm text-slate-600">
          {t("prescriptionCheckPage.calculatedRange")}: {dose.calculated_dose ?? t("prescriptionCheckPage.insufficientData")}{" "}
          {dose.calculated_unit}
        </p>
        <p className="mt-3 text-xs leading-5 text-slate-500">{dose.educational_notice}</p>
        {technical ? <pre className="mt-3 overflow-auto rounded bg-code p-3 text-xs text-code-ink" tabIndex={0}>{JSON.stringify(dose, null, 2)}</pre> : null}
      </section>
      <section className="rounded-lg border border-violet-100 bg-surface p-5 shadow-sm">
        <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.psychotropic")}</h2>
        <p className="mt-2 text-sm text-slate-600">{t("prescriptionCheckPage.signals", { count: psychotropic.length })}</p>
        <ul className="mt-3 grid gap-2 text-sm text-slate-700">
          {psychotropic.slice(0, 4).map((signal) => <li key={signal.code}>{signal.title}</li>)}
        </ul>
        {technical ? <pre className="mt-3 overflow-auto rounded bg-code p-3 text-xs text-code-ink" tabIndex={0}>{JSON.stringify(psychotropic, null, 2)}</pre> : null}
      </section>
      <section className="rounded-lg border border-amber-100 bg-surface p-5 shadow-sm">
        <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.policy")}</h2>
        <p className="mt-2 text-sm font-semibold text-slate-700">{t(`prescription.policyStatus.${policy.status}`, { defaultValue: formatStatus(policy.status) })}</p>
        <p className="mt-2 text-sm text-slate-600">{t("prescriptionCheckPage.requiresReview")}: {policy.requires_human_review ? t("common.yes") : t("common.no")}</p>
        {policy.warnings.map((warning) => <p className="mt-2 text-xs text-amber-900" key={warning}>{warning}</p>)}
        {technical ? <pre className="mt-3 overflow-auto rounded bg-code p-3 text-xs text-code-ink" tabIndex={0}>{JSON.stringify(policy, null, 2)}</pre> : null}
      </section>
    </div>
  );
}

function PatientDataConsideredCard({
  clinicalView,
  patientBundle,
  technical,
}: {
  clinicalView: {
    patient_data_considered: Array<{ label: string; value: string }>;
    missing_data: string[];
    relevant_alerts: Array<{ code: string; title: string; severity: string; recommendation: string }>;
  };
  patientBundle: { reviewed_documents?: Array<Record<string, unknown>>; timeline?: Array<Record<string, unknown>> };
  technical: boolean;
}) {
  const { t } = useTranslation();
  const considered = clinicalView.patient_data_considered ?? [];
  return (
    <section className="rounded-lg border border-cyan-100 bg-surface p-5 shadow-sm">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.dataConsidered")}</h2>
          <p className="mt-1 text-sm leading-6 text-slate-600">
            {t("prescriptionCheckPage.dataConsideredBody")}
          </p>
        </div>
        <span className="w-fit rounded-lg bg-cyan-50 px-3 py-1 text-xs font-bold text-cyan-900">
          {technical ? t("prescriptionCheckPage.technicalVisible") : t("prescriptionCheckPage.clinicalView")}
        </span>
      </div>
      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {considered.length ? (
          considered.map((item) => (
            <div className="rounded-lg border border-slate-100 bg-slate-50 p-3" key={item.label}>
              <p className="text-xs font-bold text-slate-500">
                {item.label}
              </p>
              <p className="mt-1 text-sm font-semibold text-ink">{formatClinicalValue(item.value)}</p>
            </div>
          ))
        ) : (
          <p className="text-sm text-slate-600">{t("prescriptionCheckPage.noContextData")}</p>
        )}
      </div>
      {clinicalView.missing_data.length ? (
        <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-4">
          <h3 className="text-sm font-bold text-amber-950">{t("prescriptionCheckPage.missingData")}</h3>
          <p className="mt-2 text-sm leading-6 text-amber-950">
            {clinicalView.missing_data.map(formatMissing).join(", ")}
          </p>
        </div>
      ) : null}
      {technical ? (
        <div className="mt-4 grid grid-cols-1 gap-3 lg:grid-cols-2">
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-4">
            <h3 className="text-sm font-bold text-ink">{t("prescriptionCheckPage.patientRecord")}</h3>
            <p className="mt-2 text-sm text-slate-600">
              {t("documents.reviewedDocuments")}: {patientBundle.reviewed_documents?.length ?? 0}
            </p>
            <p className="mt-1 text-sm text-slate-600">
              {t("prescriptionCheckPage.timelineEvents")}: {patientBundle.timeline?.length ?? 0}
            </p>
          </div>
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-4">
            <h3 className="text-sm font-bold text-ink">{t("prescriptionCheckPage.relevantAlerts")}</h3>
            <div className="mt-2 grid gap-2 text-sm text-slate-600">
              {clinicalView.relevant_alerts.length
                ? clinicalView.relevant_alerts.slice(0, 4).map((alert) => (
                    <p key={alert.code}>
                      {alert.title}: {alert.recommendation}
                    </p>
                  ))
                : t("prescriptionCheckPage.noRelevantAlerts")}
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}

function ReportSummaryCard({
  preview,
  isLoading,
}: {
  preview: ReportPreview | null;
  isLoading: boolean;
}) {
  const { t } = useTranslation();
  if (isLoading) {
    return <LoadingState label={t("prescriptionCheckPage.preparingReport")} />;
  }
  if (!preview) {
    return null;
  }
  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <ShieldCheck aria-hidden="true" className="h-5 w-5 text-ocean" />
            <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.reportSummary")}</h2>
            <span className="rounded-lg bg-slate-100 px-3 py-1 text-xs font-bold text-slate-700">
              {preview.narrative_metadata.fallback_used
                ? t("prescriptionCheckPage.deterministicFallback")
                : t("prescriptionCheckPage.aiNarrative")}
            </span>
            {preview.report_mode === "anonymized" ? (
              <span className="rounded-lg bg-cyan-50 px-3 py-1 text-xs font-bold text-cyan-800">
                {t("prescriptionCheckPage.anonymizedData")}
              </span>
            ) : null}
          </div>
          <p className="mt-3 text-sm leading-6 text-slate-600">
            {preview.narrative.executive_summary}
          </p>
        </div>
        <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
          <p>{t("aiSettings.provider")}: {preview.narrative_metadata.provider}</p>
          <p>{t("prescriptionCheckPage.model")}: {preview.narrative_metadata.model ?? t("prescriptionCheckPage.deterministic")}</p>
          <p>{t("prescriptionCheckPage.confidence")}: {Math.round(preview.narrative.confidence * 100)}%</p>
        </div>
      </div>
      <p className="mt-4 break-all rounded-lg bg-slate-50 p-3 font-mono text-xs text-slate-600">
        {t("reportsPage.evidenceHash", { hash: preview.evidence_bundle_hash })}
      </p>
    </section>
  );
}

function DecisionEvidenceCard({ evidence }: { evidence: DecisionEvidenceItem[] }) {
  const { t } = useTranslation();
  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex items-center gap-3">
        <ShieldCheck aria-hidden="true" className="h-5 w-5 text-ocean" />
        <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.evidence")}</h2>
      </div>
      <div className="mt-4 grid gap-3">
        {evidence.length ? (
          evidence.map((item, index) => (
            <article className="rounded-lg border border-slate-100 bg-slate-50 p-3" key={index}>
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-bold text-ink">{item.code ?? item.source_id}</span>
                {item.severity ? <RiskBadge level={item.severity as never} /> : null}
                <SourceBadge
                  jurisdiction={item.jurisdiction ?? "BR"}
                  source={item.evidence_type ?? item.source_name ?? "registered_source"}
                  status={item.validation_status ?? "internal"}
                />
              </div>
              <p className="mt-2 text-sm leading-6 text-slate-600">
                {item.evidence_summary ?? item.source_name ?? t("prescriptionCheckPage.evidenceFallback")}
              </p>
            </article>
          ))
        ) : (
          <p className="text-sm text-slate-600">{t("prescriptionCheckPage.noEvidence")}</p>
        )}
      </div>
    </section>
  );
}

function DecisionTimelineCard({ timeline }: { timeline: DecisionTimelineItem[] }) {
  const { t } = useTranslation();
  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex items-center gap-3">
        <History aria-hidden="true" className="h-5 w-5 text-ocean" />
        <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.timeline")}</h2>
      </div>
      <ol className="mt-4 grid gap-3">
        {timeline.length ? (
          timeline.map((item) => (
            <li className="flex gap-3" key={`${item.order}-${item.title}`}>
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-cyan-50 text-xs font-bold text-ocean">
                {item.order}
              </span>
              <div>
                <p className="font-semibold text-ink">{item.title}</p>
                <p className="mt-1 text-sm text-slate-600">{formatStatus(item.status)}</p>
              </div>
            </li>
          ))
        ) : (
          <li className="text-sm text-slate-600">{t("prescriptionCheckPage.noTimeline")}</li>
        )}
      </ol>
    </section>
  );
}

function PatientCounselingCard({
  counseling,
}: {
  counseling: PatientCounselingResponse | null;
}) {
  const { t } = useTranslation();
  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-cyan-50 text-ocean">
          <ListChecks aria-hidden="true" className="h-5 w-5" />
        </div>
        <div>
          <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.counseling")}</h2>
          <p className="mt-1 text-sm leading-6 text-slate-600">
            {counseling?.educational_notice ?? t("prescriptionCheckPage.counselingUnavailable")}
          </p>
        </div>
      </div>
      <ul className="mt-4 grid gap-2 text-sm leading-6 text-slate-700">
        {(counseling?.orientation_points.length
          ? counseling.orientation_points
          : [t("prescriptionCheckPage.counselingEmpty")]
        ).map((item) => (
          <li className="rounded-lg bg-slate-50 px-3 py-2" key={item}>
            {item}
          </li>
        ))}
      </ul>
    </section>
  );
}

// O valor persistido na API é sempre em português; só o rótulo acompanha o idioma.
const CONTEXTUAL_ANSWERS = [
  { value: "Sim", labelKey: "common.yes" },
  { value: "Não", labelKey: "common.no" },
  { value: "Não informado", labelKey: "common.notReported" },
] as const;

function FunctionalContextCard({
  context,
  onAnswer,
}: {
  context: FunctionalContextSummary | null;
  onAnswer: (answer: string) => Promise<void>;
}) {
  const { t } = useTranslation();
  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-cyan-50 text-ocean">
          <Route aria-hidden="true" className="h-5 w-5" />
        </div>
        <div>
          <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.functionalContext")}</h2>
          <p className="mt-1 text-sm leading-6 text-slate-600">
            {context?.profile_known ? t("prescriptionCheckPage.functionalKnown") : t("prescriptionCheckPage.functionalUnknown")}
          </p>
        </div>
      </div>
      <div className="mt-4 grid gap-2 text-sm leading-6 text-slate-700">
        {[...(context?.personalized_warnings ?? []), ...(context?.generic_warnings ?? [])].map(
          (item) => (
            <p className="rounded-lg bg-slate-50 px-3 py-2" key={item}>
              {item}
            </p>
          ),
        )}
      </div>
      {context?.question.should_ask ? (
        <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-4">
          <div className="flex gap-3">
            <HelpCircle aria-hidden="true" className="mt-0.5 h-5 w-5 shrink-0 text-amber-800" />
            <div>
              <p className="text-sm font-semibold leading-6 text-amber-950">
                {context.question.question}
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                {CONTEXTUAL_ANSWERS.map(({ value, labelKey }) => (
                  <button
                    className="btn-secondary bg-surface"
                    key={value}
                    onClick={() => onAnswer(value)}
                    type="button"
                  >
                    {t(labelKey)}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}

function MissingDataCard({ mode }: { mode: MissingDataMode | null }) {
  const { t } = useTranslation();
  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-amber-50 text-amber-700">
          <AlertTriangle aria-hidden="true" className="h-5 w-5" />
        </div>
        <div>
          <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.missingData")}</h2>
          <p className="mt-1 text-sm leading-6 text-slate-600">
            {mode?.message ?? t("prescriptionCheckPage.historyNotAssessed")}
          </p>
        </div>
      </div>
      {mode?.missing_data.length ? (
        <div className="mt-4 flex flex-wrap gap-2">
          {mode.missing_data.map((item) => (
            <span
              className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-bold text-amber-900"
              key={item}
            >
              {formatMissing(item)}
            </span>
          ))}
        </div>
      ) : (
        <p className="mt-4 text-sm font-semibold text-slate-600">{t("prescriptionCheckPage.noMainGaps")}</p>
      )}
      {mode ? (
        <p className="mt-4 text-sm leading-6 text-slate-600">{mode.limitation_summary}</p>
      ) : null}
    </section>
  );
}

function PracticalSafetySummaryCard({
  counseling,
}: {
  counseling: PatientCounselingResponse | null;
}) {
  const { t } = useTranslation();
  const summary = counseling?.summary;
  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <h2 className="text-lg font-bold text-ink">{t("prescriptionCheckPage.practicalSummary")}</h2>
      {summary ? (
        <div className="mt-4 grid gap-3">
          <p className="text-sm leading-6 text-slate-600">{summary.professional_summary}</p>
          <div className="flex flex-wrap gap-2">
            <SourceBadge
              jurisdiction={summary.jurisdiction}
              source={summary.generated_by}
              status={summary.validation_status}
            />
            <span className="rounded-lg bg-slate-100 px-3 py-1 text-xs font-bold text-slate-700">
              {summary.requires_review ? t("prescriptionCheckPage.pendingReview") : t("prescriptionCheckPage.reviewed")}
            </span>
            <span className="rounded-lg bg-slate-100 px-3 py-1 text-xs font-bold text-slate-700">
              {t("prescriptionCheckPage.source", { name: summary.source_name })}
            </span>
          </div>
          <div className="grid gap-2 text-sm text-slate-700">
            <p>{t("prescriptionCheckPage.effects")}: {summary.main_adverse_effects.map(formatAdverseEffect).join(", ") || "-"}</p>
            <p>{t("prescriptionCheckPage.redFlags")}: {summary.red_flags.map(formatAdverseEffect).join(", ") || "-"}</p>
          </div>
        </div>
      ) : (
        <p className="mt-4 text-sm text-slate-600">{t("prescriptionCheckPage.practicalEmpty")}</p>
      )}
    </section>
  );
}
