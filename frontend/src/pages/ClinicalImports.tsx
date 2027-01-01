import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  ChevronDown,
  ChevronUp,
  DatabaseZap,
  Download,
  FileJson,
  FlaskConical,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import LoadingState from "../components/LoadingState";
import RecordPicker from "../components/RecordPicker";
import RiskBadge from "../components/RiskBadge";
import TechnicalDetails from "../components/ui/TechnicalDetails";
import { useAuth } from "../context/AuthContext";
import fhirScenarios from "../demo/fhirScenarios.json";
import i18n from "../i18n";
import { codedMessage } from "../services/errors";
import {
  acceptClinicalImport,
  acceptClinicalReconciliationItem,
  acceptClinicalReconciliationSafeItems,
  checkCdsPrescription,
  downloadReconciliationReport,
  fetchClinicalImports,
  fetchClinicalReconciliation,
  fetchPatients,
  importClinicalCsv,
  importClinicalFhir,
  importClinicalJson,
  exportImportCsv,
  exportImportJson,
  linkImportToPatient,
  rejectClinicalImport,
  rejectClinicalReconciliationItem,
} from "../services/api";
import { isConflict } from "../services/clinic";
import { fetchSmartIssuers } from "../services/connections";
import type {
  ClinicalImportBatch,
  ClinicalReconciliation,
  ClinicalReconciliationItem,
  ImportConsentPayload,
} from "../types/integration";
import { formatDateTime, formatStatus, humanizeTechnicalValue, translateCode } from "../utils/formatters";

const jsonDemo = JSON.stringify(
  {
    patient: {
      name: "Paciente Demo",
      birth_date: "1990-01-01",
      identifiers: [{ type: "external_system_id", value: "DEMO-EXT-123" }],
    },
    conditions: ["problema nos rins"],
    current_medications: ["Novalgina"],
  },
  null,
  2,
);

const fhirDemo = JSON.stringify(fhirScenarios.medication, null, 2);

const csvDemo = "record_type,value\nmedication,Novalgina\ncondition,renal\n";

export default function ClinicalImports() {
  const { can } = useAuth();
  const { t } = useTranslation();
  const canReview = can("reconciliation.review");
  const canExport = can("report.read");
  // Quem importa nem sempre abre fichas: sem a lista, o lote entra sem paciente e outra pessoa o liga.
  const canFindPatients = can("patient.read");
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [mode, setMode] = useState<"json" | "fhir" | "csv">("json");
  const [patientId, setPatientId] = useState<number | null>(null);
  const [sourceSystem, setSourceSystem] = useState("hospital_teste");
  const [purpose, setPurpose] = useState(() => t("importsPage.defaultPurpose"));
  const [authorizedBy, setAuthorizedBy] = useState(() => t("importsPage.defaultAuthorizedBy"));
  const [consentConfirmed, setConsentConfirmed] = useState(false);
  const [body, setBody] = useState(jsonDemo);
  const [showPayloadEditor, setShowPayloadEditor] = useState(false);
  const [fhirScenario, setFhirScenario] = useState<keyof typeof fhirScenarios>("medication");
  const [rejectReason, setRejectReason] = useState(() => t("importsPage.defaultRejectReason"));
  const [itemJustification, setItemJustification] = useState(() => t("importsPage.defaultItemJustification"));
  const { data: imports = [], isLoading } = useQuery({
    queryKey: ["clinical-imports"],
    queryFn: fetchClinicalImports,
  });
  const selected = useMemo(
    () => imports.find((item) => item.id === selectedId) ?? imports[0],
    [imports, selectedId],
  );
  const { data: reconciliation } = useQuery({
    queryKey: ["clinical-reconciliation", selected?.id],
    queryFn: () => fetchClinicalReconciliation(Number(selected?.id)),
    enabled: Boolean(selected),
  });
  const issuers = useQuery({ queryKey: ["smart-issuers"], queryFn: fetchSmartIssuers, enabled: canReview });
  const importMutation = useMutation({
    mutationFn: async () => {
      const consent: ImportConsentPayload = {
        consent_confirmed: consentConfirmed,
        purpose,
        authorized_by: authorizedBy,
        source_system: sourceSystem,
        patient_id: patientId,
      };
      if (mode === "csv") {
        return importClinicalCsv(consent, body);
      }
      const parsed = JSON.parse(body) as Record<string, unknown>;
      return mode === "fhir"
        ? importClinicalFhir(consent, parsed)
        : importClinicalJson(consent, parsed);
    },
    onSuccess: async (batch) => {
      setSelectedId(batch.id);
      await queryClient.invalidateQueries({ queryKey: ["clinical-imports"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const linkMutation = useMutation({
    mutationFn: ({ batchId, patient }: { batchId: number; patient: number }) => linkImportToPatient(batchId, patient),
    onSuccess: async (batch) => {
      await queryClient.invalidateQueries({ queryKey: ["clinical-imports"] });
      await queryClient.invalidateQueries({ queryKey: ["clinical-reconciliation", batch.id] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const acceptMutation = useMutation({
    mutationFn: acceptClinicalImport,
    onSuccess: async (batch) => {
      setSelectedId(batch.id);
      await queryClient.invalidateQueries({ queryKey: ["clinical-imports"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const rejectMutation = useMutation({
    mutationFn: (id: number) => rejectClinicalImport(id, rejectReason),
    onSuccess: async (batch) => {
      setSelectedId(batch.id);
      await queryClient.invalidateQueries({ queryKey: ["clinical-imports"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const acceptSafeMutation = useMutation({
    mutationFn: acceptClinicalReconciliationSafeItems,
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({ queryKey: ["clinical-reconciliation", result.batch_id] });
      await queryClient.invalidateQueries({ queryKey: ["clinical-imports"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const acceptItemMutation = useMutation({
    mutationFn: (item: ClinicalReconciliationItem) =>
      acceptClinicalReconciliationItem(
        Number(selected?.id),
        item.item_id,
        itemJustification,
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["clinical-reconciliation", selected?.id] });
      await queryClient.invalidateQueries({ queryKey: ["clinical-imports"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const rejectItemMutation = useMutation({
    mutationFn: (item: ClinicalReconciliationItem) =>
      rejectClinicalReconciliationItem(
        Number(selected?.id),
        item.item_id,
        itemJustification,
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["clinical-reconciliation", selected?.id] });
      await queryClient.invalidateQueries({ queryKey: ["clinical-imports"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const cdsMutation = useMutation({
    mutationFn: () =>
      checkCdsPrescription({
        patient: {
          age: 30,
          weight_kg: 70,
          reproductive_gynecologic_factors: ["uso_anticoncepcional_hormonal"],
        },
        medication_request: {
          active_ingredient: "rifampicina",
          dose: { amount: 300, amount_unit: "mg", frequency_per_day: 1, route: "oral", duration_value: 5, duration_unit: "day" },
        },
        allergies: [],
        conditions: [],
        current_medications: [],
        observations: [],
        persist: false,
      }),
  });
  const reconciliationReportMutation = useMutation({
    mutationFn: (id: number) => downloadReconciliationReport(id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["reports"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const exportImportJsonMutation = useMutation({
    mutationFn: (id: number) => exportImportJson(id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const exportImportCsvMutation = useMutation({
    mutationFn: (id: number) => exportImportCsv(id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });

  const failed = [acceptItemMutation, rejectItemMutation, acceptSafeMutation, acceptMutation, rejectMutation].filter(
    (mutation) => mutation.isError,
  );

  function changeMode(nextMode: "json" | "fhir" | "csv") {
    setMode(nextMode);
    setBody(nextMode === "json" ? jsonDemo : nextMode === "fhir" ? fhirDemo : csvDemo);
    setShowPayloadEditor(false);
  }

  function changeFhirScenario(nextScenario: keyof typeof fhirScenarios) {
    setFhirScenario(nextScenario);
    setBody(JSON.stringify(fhirScenarios[nextScenario], null, 2));
  }

  return (
    <div className="grid gap-6">
      <header>
        <h1 className="text-3xl font-bold text-ink outline-none" id="page-title" tabIndex={-1}>{t("importsPage.title")}</h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
          {t("importsPage.description")}
        </p>
        {issuers.data?.length ? <Link className="btn-secondary mt-4" to="/connect/smart">{t("smart.title")}</Link> : null}
      </header>

      <section className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm font-medium leading-6 text-amber-900">
        {t("importsPage.notice")}
      </section>

      <section className="grid grid-cols-1 gap-4 xl:grid-cols-[0.9fr_1.1fr]">
        <div className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
          <div className="flex items-center gap-3">
            <ShieldCheck aria-hidden="true" className="h-5 w-5 text-ocean" />
            <h2 className="text-lg font-bold text-ink">{t("importsPage.new")}</h2>
          </div>
          <div className="mt-4 grid gap-3">
            <div className="flex rounded-lg border border-slate-200 bg-slate-50 p-1">
              {(["json", "fhir", "csv"] as const).map((item) => (
                <button
                  className={[
                    "flex-1 rounded-md px-3 py-2 text-sm font-semibold transition",
                    mode === item ? "bg-surface text-ocean shadow-sm" : "text-slate-600",
                  ].join(" ")}
                  key={item}
                  onClick={() => changeMode(item)}
                  type="button"
                >
                  {item.toUpperCase()}
                </button>
              ))}
            </div>
            {canFindPatients ? (
              <RecordPicker
                describe={(patient) => patient.name}
                find={fetchPatients}
                hint={t("importsPage.patientHint")}
                label={t("importsPage.patient")}
                name="patients"
                none={t("importsPage.patientLater")}
                onChange={(patient) => setPatientId(patient?.id ?? null)}
                searchLabel={t("picker.patient")}
                value={patientId}
              />
            ) : null}
            <label className="grid gap-1.5">
              <span className="label">{t("importsPage.source")}</span>
              <input className="field" value={sourceSystem} onChange={(event) => setSourceSystem(event.target.value)} />
            </label>
            <label className="grid gap-1.5">
              <span className="label">{t("importsPage.purpose")}</span>
              <input className="field" value={purpose} onChange={(event) => setPurpose(event.target.value)} />
            </label>
            <label className="grid gap-1.5">
              <span className="label">{t("importsPage.authorizedBy")}</span>
              <input className="field" value={authorizedBy} onChange={(event) => setAuthorizedBy(event.target.value)} />
            </label>
            <label className="flex items-start gap-3 rounded-lg border border-slate-200 p-3 text-sm font-semibold text-slate-700">
              <input
                checked={consentConfirmed}
                className="mt-1 h-4 w-4 accent-ocean"
                onChange={(event) => setConsentConfirmed(event.target.checked)}
                type="checkbox"
              />
              {t("importsPage.consent")}
            </label>
            {mode === "fhir" ? (
              <label className="grid gap-1.5">
                <span className="label">{t("importsPage.fhirExample")}</span>
                <select
                  className="field"
                  value={fhirScenario}
                  onChange={(event) =>
                    changeFhirScenario(event.target.value as keyof typeof fhirScenarios)
                  }
                >
                  {Object.keys(fhirScenarios).map((key) => (
                    <option key={key} value={key}>
                      {t(`importsPage.scenarios.${key}`)}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
            <button
              className="btn-secondary w-fit"
              onClick={() => setShowPayloadEditor((value) => !value)}
              type="button"
            >
              {showPayloadEditor ? (
                <ChevronUp aria-hidden="true" className="h-4 w-4" />
              ) : (
                <ChevronDown aria-hidden="true" className="h-4 w-4" />
              )}
              {showPayloadEditor ? t("importsPage.hidePayload") : t("importsPage.editPayload")}
            </button>
            {showPayloadEditor ? (
              <label className="grid gap-1.5">
                <span className="label">{mode === "csv" ? "CSV" : "JSON"}</span>
                <textarea
                  className="field min-h-72 resize-y font-mono text-xs"
                  value={body}
                  onChange={(event) => setBody(event.target.value)}
                />
              </label>
            ) : null}
            <button
              className="btn-primary w-fit"
              disabled={importMutation.isPending}
              onClick={() => importMutation.mutate()}
              title={t("importsPage.import")}
              type="button"
            >
              <Upload aria-hidden="true" className="h-4 w-4" />
              {importMutation.isPending ? t("importsPage.importing") : t("importsPage.import")}
            </button>
            {importMutation.isError ? (
              <p className="text-sm font-semibold text-danger">
                {importMutation.error instanceof SyntaxError ? t("importsPage.errors.format") : codedMessage(importMutation.error, "importsPage.errors")}
              </p>
            ) : null}
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
          <div className="flex items-center gap-3">
            <DatabaseZap aria-hidden="true" className="h-5 w-5 text-ocean" />
            <h2 className="text-lg font-bold text-ink">{t("importsPage.batches")}</h2>
          </div>
          {isLoading ? <LoadingState label={t("importsPage.loading")} /> : null}
          <div className="mt-4 grid gap-3">
            {imports.map((item) => (
              <button
                className={[
                  "rounded-lg border p-4 text-left transition",
                  selected?.id === item.id
                    ? "border-ocean bg-cyan-50"
                    : "border-slate-200 hover:bg-slate-50",
                ].join(" ")}
                key={item.id}
                onClick={() => setSelectedId(item.id)}
                type="button"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span className="font-bold text-ink">#{item.id} {item.source_system}</span>
                  <StatusPill status={item.status} />
                </div>
                <p className="mt-1 text-sm text-slate-600">
                  {labelSourceType(item.source_type)} - {formatDateTime(item.imported_at)}
                </p>
              </button>
            ))}
            {!imports.length && !isLoading ? (
              <p className="text-sm text-slate-500">{t("importsPage.empty")}</p>
            ) : null}
          </div>
        </div>
      </section>

      {selected ? (
        <ImportDetail
          batch={selected}
          canExport={canExport}
          canReview={canReview}
          isExporting={exportImportJsonMutation.isPending || exportImportCsvMutation.isPending}
          isAccepting={acceptMutation.isPending}
          isRejecting={rejectMutation.isPending}
          isGeneratingReport={reconciliationReportMutation.isPending}
          onAccept={() => acceptMutation.mutate(selected.id)}
          onReject={() => rejectMutation.mutate(selected.id)}
          onAcceptItem={(item) => acceptItemMutation.mutate(item)}
          onAcceptSafe={() => acceptSafeMutation.mutate(selected.id)}
          onDownloadReport={() => reconciliationReportMutation.mutate(selected.id)}
          onExportCsv={() => exportImportCsvMutation.mutate(selected.id)}
          onExportJson={() => exportImportJsonMutation.mutate(selected.id)}
          onRejectItem={(item) => rejectItemMutation.mutate(item)}
          itemJustification={itemJustification}
          linking={canFindPatients ? {
            busy: linkMutation.isPending,
            failed: linkMutation.isError && linkMutation.variables.batchId === selected.id,
            link: (patient) => linkMutation.mutate({ batchId: selected.id, patient }),
          } : null}
          reconciliation={reconciliation ?? null}
          rejectReason={rejectReason}
          setItemJustification={setItemJustification}
          setRejectReason={setRejectReason}
        />
      ) : null}
      {failed.length ? (
        <p className="text-sm font-semibold text-danger" role="alert">
          {t(failed.some((mutation) => isConflict(mutation.error)) ? "importsPage.reviewConflict" : "importsPage.reviewError")}
        </p>
      ) : null}

      <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
        <div className="flex items-center gap-3">
          <FlaskConical aria-hidden="true" className="h-5 w-5 text-ocean" />
          <h2 className="text-lg font-bold text-ink">{t("importsPage.cdsTitle")}</h2>
        </div>
        <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-[0.9fr_1.1fr]">
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-4">
            <p className="font-mono text-sm font-semibold text-ink">
              POST /api/cds/prescription-check
            </p>
            <p className="mt-2 text-sm leading-6 text-slate-600">
              {t("importsPage.cdsDescription")}
            </p>
            <button
              className="btn-secondary mt-4"
              disabled={cdsMutation.isPending}
              onClick={() => cdsMutation.mutate()}
              title={t("importsPage.testCds")}
              type="button"
            >
              <FileJson aria-hidden="true" className="h-4 w-4" />
              {cdsMutation.isPending ? t("importsPage.testing") : t("importsPage.testCdsDemo")}
            </button>
          </div>
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-4">
            {cdsMutation.data ? (
              <div className="grid gap-3">
                <div className="flex flex-wrap gap-2">
                  <RiskBadge status={cdsMutation.data.status as never} />
                  <RiskBadge level={cdsMutation.data.risk_level as never} />
                  <span className="rounded-lg bg-surface px-3 py-2 text-xs font-semibold text-slate-600">
                    {cdsMutation.data.audit_id}
                  </span>
                </div>
                {cdsMutation.data.cards.map((card) => (
                  <div className="rounded-lg bg-surface p-3 text-sm" key={card.summary}>
                    <p className="font-bold text-ink">{card.summary}</p>
                    <p className="mt-1 text-slate-600">{card.detail}</p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-500">{t("importsPage.cdsEmpty")}</p>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}

function ImportDetail({
  batch,
  canExport,
  canReview,
  itemJustification,
  isExporting,
  isAccepting,
  isRejecting,
  isGeneratingReport,
  onAccept,
  onAcceptItem,
  onAcceptSafe,
  onDownloadReport,
  onExportCsv,
  onExportJson,
  onReject,
  onRejectItem,
  linking,
  reconciliation,
  rejectReason,
  setItemJustification,
  setRejectReason,
}: {
  batch: ClinicalImportBatch;
  canExport: boolean;
  canReview: boolean;
  itemJustification: string;
  isExporting: boolean;
  isAccepting: boolean;
  isRejecting: boolean;
  isGeneratingReport: boolean;
  onAccept: () => void;
  onAcceptItem: (item: ClinicalReconciliationItem) => void;
  onAcceptSafe: () => void;
  onDownloadReport: () => void;
  onExportCsv: () => void;
  onExportJson: () => void;
  onReject: () => void;
  onRejectItem: (item: ClinicalReconciliationItem) => void;
  linking: { busy: boolean; failed: boolean; link: (patientId: number) => void } | null;
  reconciliation: ClinicalReconciliation | null;
  rejectReason: string;
  setItemJustification: (value: string) => void;
  setRejectReason: (value: string) => void;
}) {
  const { t } = useTranslation();
  const open = canReview && batch.status === "pending_review";
  const linked = batch.patient_id !== null;
  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="text-lg font-bold text-ink">{t("importsPage.detailTitle", { id: batch.id })}</h2>
          <p className="mt-1 text-sm text-slate-600">
            {t("importsPage.detailSummary", {
              consent: batch.consent_id ?? "-",
              count: batch.records.length,
            })}
          </p>
        </div>
        <StatusPill status={batch.status} />
      </div>
      {canExport ? (
        <div className="mt-4 flex flex-wrap gap-3 border-t border-slate-100 pt-4">
          <button
            className="btn-secondary"
            disabled={isGeneratingReport}
            onClick={onDownloadReport}
            type="button"
          >
            <FileJson aria-hidden="true" className="h-4 w-4" />
            {isGeneratingReport ? t("common.generating") : t("importsPage.downloadReport")}
          </button>
          <button className="btn-secondary" disabled={isExporting} onClick={onExportJson} type="button">
            <FileJson aria-hidden="true" className="h-4 w-4" />
            {t("common.exportJson")}
          </button>
          <button className="btn-secondary" disabled={isExporting} onClick={onExportCsv} type="button">
            <Download aria-hidden="true" className="h-4 w-4" />
            {t("common.exportCsv")}
          </button>
        </div>
      ) : null}
      {batch.errors.length ? (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-semibold text-red-700">
          {batch.errors.join(", ")}
        </div>
      ) : null}
      <div className="mt-4 grid gap-3">
        {batch.records.map((record) => (
          <article className="rounded-lg border border-slate-100 bg-slate-50 p-4" key={record.id}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-sm font-bold text-ink">{labelRecordType(record.record_type)}</h3>
              <span className="rounded-lg bg-surface px-3 py-1 text-xs font-semibold text-slate-600">
                {t("importsPage.confidence", { value: Math.round(record.confidence * 100) })}
              </span>
            </div>
            <div className="mt-3">
              <TechnicalDetails label={t("importsPage.mappedPayload")} copyValue={JSON.stringify(record.mapped_payload, null, 2)}>
                <pre className="max-h-52 overflow-auto rounded-lg bg-surface p-3 text-xs text-slate-700" tabIndex={0}>
                  {JSON.stringify(record.mapped_payload, null, 2)}
                </pre>
              </TechnicalDetails>
            </div>
          </article>
        ))}
      </div>
      {open && !linked ? <LinkPatient key={batch.id} linking={linking} /> : null}
      {reconciliation ? (
        <ReconciliationPanel
          canReview={open && linked}
          onAcceptItem={onAcceptItem}
          onAcceptSafe={onAcceptSafe}
          onRejectItem={onRejectItem}
          itemJustification={itemJustification}
          reconciliation={reconciliation}
          setItemJustification={setItemJustification}
        />
      ) : null}
      {open ? (
        <div className="mt-4 flex flex-col gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-center">
          {linked ? (
            <button
              className="btn-primary"
              disabled={isAccepting}
              onClick={onAccept}
              title={t("importsPage.acceptImport")}
              type="button"
            >
              <Check aria-hidden="true" className="h-4 w-4" />
              {t("importsPage.accept")}
            </button>
          ) : null}
          <input
            aria-label={t("importsPage.rejectReason")}
            className="field sm:max-w-md"
            value={rejectReason}
            onChange={(event) => setRejectReason(event.target.value)}
          />
          <button
            className="btn-secondary"
            disabled={isRejecting}
            onClick={onReject}
            title={t("importsPage.rejectImport")}
            type="button"
          >
            <X aria-hidden="true" className="h-4 w-4" />
            {t("importsPage.reject")}
          </button>
        </div>
      ) : null}
    </section>
  );
}

/** Sem saber de quem são os dados, nada entra em ficha nenhuma. */
function LinkPatient({ linking }: { linking: { busy: boolean; failed: boolean; link: (patientId: number) => void } | null }) {
  const { t } = useTranslation();
  const [patientId, setPatientId] = useState<number | null>(null);
  return (
    <div className="mt-4 grid gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4">
      <p className="text-sm font-semibold text-amber-950">{t(linking ? "importsPage.unlinked" : "importsPage.unlinkedNoAccess")}</p>
      {linking ? (
        <form className="flex flex-col gap-3 sm:flex-row sm:items-end" onSubmit={(event) => { event.preventDefault(); if (patientId) linking.link(patientId); }}>
          <div className="min-w-0 flex-1">
            <RecordPicker
              describe={(patient) => patient.name}
              error={linking.failed ? t("importsPage.linkError") : undefined}
              find={fetchPatients}
              label={t("importsPage.batchPatient")}
              name="patients"
              none={t("importsPage.choosePatient")}
              onChange={(patient) => setPatientId(patient?.id ?? null)}
              searchLabel={t("picker.patient")}
              value={patientId}
            />
          </div>
          <button className="btn-primary" disabled={!patientId || linking.busy} type="submit">{t("importsPage.link")}</button>
        </form>
      ) : null}
    </div>
  );
}

function ReconciliationPanel({
  reconciliation,
  canReview,
  itemJustification,
  onAcceptSafe,
  onAcceptItem,
  onRejectItem,
  setItemJustification,
}: {
  reconciliation: ClinicalReconciliation;
  canReview: boolean;
  itemJustification: string;
  onAcceptSafe: () => void;
  onAcceptItem: (item: ClinicalReconciliationItem) => void;
  onRejectItem: (item: ClinicalReconciliationItem) => void;
  setItemJustification: (value: string) => void;
}) {
  const { t } = useTranslation();
  const hasConflicts = (reconciliation.summary.conflicts ?? 0) > 0;
  return (
    <section className="mt-5 rounded-lg border border-slate-200 bg-surface p-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <h3 className="text-base font-bold text-ink">{t("importsPage.reconciliation")}</h3>
          <p className="mt-1 text-sm leading-6 text-slate-600">
            {reconciliation.educational_notice}
          </p>
        </div>
        {canReview ? (
          <button
            className="btn-secondary"
            disabled={hasConflicts}
            onClick={onAcceptSafe}
            title={t(hasConflicts ? "importsPage.resolveConflicts" : "importsPage.acceptSafe")}
            type="button"
          >
            <Check aria-hidden="true" className="h-4 w-4" />
            {hasConflicts ? t("importsPage.conflictsNeedReview") : t("importsPage.acceptWithoutConflict")}
          </button>
        ) : null}
      </div>
      {canReview ? (
        <label className="mt-4 grid gap-1.5">
          <span className="label">{t("importsPage.itemJustification")}</span>
          <input
            className="field"
            value={itemJustification}
            onChange={(event) => setItemJustification(event.target.value)}
          />
        </label>
      ) : null}
      <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-4">
        {Object.entries(reconciliation.summary).map(([key, value]) => (
          <div className="rounded-lg bg-slate-50 p-3" key={key}>
            <p className="text-xs font-bold text-slate-500">
              {labelSummaryKey(key)}
            </p>
            <p className="mt-1 text-lg font-bold text-ink">{value}</p>
          </div>
        ))}
      </div>
      <div className="mt-4 overflow-hidden rounded-lg border border-slate-200">
        <div className="overflow-x-auto" tabIndex={0}>
          <table className="w-full min-w-[980px] text-left text-sm">
            <thead className="bg-slate-50 text-xs font-bold text-slate-500">
              <tr>
                <th className="px-4 py-3">{t("importsPage.item")}</th>
                <th className="px-4 py-3">{t("importsPage.current")}</th>
                <th className="px-4 py-3">{t("importsPage.imported")}</th>
                <th className="px-4 py-3">{t("importsPage.badge")}</th>
                <th className="px-4 py-3">{t("importsPage.suggestion")}</th>
                <th className="px-4 py-3 text-right">{t("importsPage.review")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {reconciliation.items.map((item) => (
                <tr className="align-top text-slate-700" key={item.item_id}>
                  <td className="px-4 py-3">
                    <p className="font-semibold text-ink">{labelField(item.field_path)}</p>
                    <p className="mt-1 text-xs text-slate-500">
                      {labelRecordType(item.record_type)} -{" "}
                      {t("importsPage.confidence", { value: Math.round(item.confidence * 100) })}
                    </p>
                  </td>
                  <td className="px-4 py-3">
                    <JsonValue value={item.current_value.value} />
                  </td>
                  <td className="px-4 py-3">
                    <JsonValue value={item.imported_value.value} />
                  </td>
                  <td className="px-4 py-3">
                    <ReconciliationBadge badge={item.badge} conflict={item.conflict} />
                  </td>
                  <td className="px-4 py-3">{labelSuggestion(item.suggestion)}</td>
                  <td className="px-4 py-3 text-right">
                    {canReview && !item.decision ? (
                      <div className="flex justify-end gap-2">
                        <button
                          className="btn-secondary"
                          onClick={() => onAcceptItem(item)}
                          type="button"
                        >
                          <Check aria-hidden="true" className="h-4 w-4" />
                          {t("importsPage.accept")}
                        </button>
                        <button
                          className="btn-secondary"
                          onClick={() => onRejectItem(item)}
                          type="button"
                        >
                          <X aria-hidden="true" className="h-4 w-4" />
                          {t("importsPage.reject")}
                        </button>
                      </div>
                    ) : (
                      <span className="font-semibold text-slate-600">
                        {item.decision ? formatStatus(item.decision) : "-"}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

function JsonValue({ value }: { value: unknown }) {
  return (
    <div className="whitespace-pre-wrap rounded-lg bg-slate-50 p-2 text-xs text-slate-700">
      {readableValue(value)}
    </div>
  );
}

// Mostra o dado importado como texto; o payload completo continua em t("importsPage.mappedPayload").
function readableValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "-";
  if (typeof value === "boolean") return i18n.t(value ? "common.yes" : "common.no");
  if (Array.isArray(value)) return value.map(readableValue).join(", ") || "-";
  if (typeof value === "object") {
    return Object.entries(value)
      .map(([key, entry]) => `${humanizeTechnicalValue(key)}: ${readableValue(entry)}`)
      .join("\n");
  }
  return String(value);
}

function ReconciliationBadge({ badge, conflict }: { badge: string; conflict: boolean }) {
  const classes = conflict
    ? "border-red-200 bg-red-50 text-red-700"
    : badge === "aceito"
      ? "border-emerald-200 bg-emerald-50 text-emerald-700"
      : badge === "rejeitado"
        ? "border-slate-200 bg-slate-100 text-slate-700"
        : "border-cyan-100 bg-cyan-50 text-cyan-900";
  return (
    <span className={`rounded-lg border px-2.5 py-1 text-xs font-bold ${classes}`}>
      {labelBadge(badge)}
    </span>
  );
}

function labelBadge(badge: string) {
  return translateCode("importsPage.badges", badge);
}

function labelSuggestion(suggestion: string) {
  return translateCode("importsPage.suggestions", suggestion);
}

function labelSummaryKey(key: string) {
  return translateCode("importsPage.summary", key);
}

function labelSourceType(sourceType: string) {
  return translateCode("importsPage.sourceTypes", sourceType);
}

function labelField(path: string) {
  // "patient.identifiers[0]" usa o rótulo de "patient.identifiers".
  if (path.startsWith("functional_profile.")) return labelRecordType("functional_profile");
  return translateCode("importsPage.fields", path.replace(/\[\d+\]$/, "").replace(/\./g, "_"));
}

function labelRecordType(recordType: string) {
  return translateCode("importsPage.recordTypes", recordType);
}

function StatusPill({ status }: { status: ClinicalImportBatch["status"] }) {
  return (
    <span className="rounded-lg bg-slate-100 px-3 py-1 text-xs font-bold text-slate-700">
      {translateCode("importsPage.batchStatuses", status)}
    </span>
  );
}
