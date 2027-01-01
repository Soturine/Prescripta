import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, FileJson, FileText, RotateCw, ShieldCheck } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import EmptyState from "../components/EmptyState";
import LoadingState from "../components/LoadingState";
import PortugueseTextNotice from "../components/PortugueseTextNotice";
import TechnicalDetails from "../components/ui/TechnicalDetails";
import {
  downloadAuditReport,
  downloadPatientGuidanceReport,
  downloadPrescriptionTechnicalReport,
  downloadProtocolRunReportPdf,
  downloadReconciliationReport,
  exportReportJson,
  fetchPrescriptionEvidence,
  fetchPrescriptionReportPreview,
  fetchPrescriptionTimeline,
  fetchReports,
} from "../services/api";
import type { DecisionEvidenceItem, DecisionTimelineItem, GeneratedReport } from "../types/report";
import { formatAI, formatDateTime, translateCode } from "../utils/formatters";

const PAGE_SIZE = 50;

export default function Reports() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const { data, fetchNextPage, hasNextPage, isFetchingNextPage, isLoading } = useInfiniteQuery({
    queryKey: ["reports"],
    queryFn: ({ pageParam }) => fetchReports({ limit: PAGE_SIZE, offset: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((sum, page) => sum + page.items.length, 0);
      return last.items.length && loaded < last.total ? loaded : undefined;
    },
  });
  const reports = useMemo(() => {
    // Um relatório emitido entre duas páginas desloca a lista; sem isto o mesmo item se repetiria.
    const unique = new Map(data?.pages.flatMap((page) => page.items).map((item) => [item.id, item]));
    return [...unique.values()];
  }, [data]);
  const selected = useMemo(
    () => reports.find((report) => report.id === selectedId) ?? reports[0] ?? null,
    [reports, selectedId],
  );
  const prescriptionAuditId =
    selected?.target_type === "prescription_audit" ? Number(selected.target_id) : null;
  const { data: preview } = useQuery({
    queryKey: ["report-preview", prescriptionAuditId],
    queryFn: () => fetchPrescriptionReportPreview(Number(prescriptionAuditId)),
    enabled: Boolean(prescriptionAuditId),
  });
  const { data: timeline = [] } = useQuery({
    queryKey: ["report-timeline", prescriptionAuditId],
    queryFn: () => fetchPrescriptionTimeline(Number(prescriptionAuditId)),
    enabled: Boolean(prescriptionAuditId),
  });
  const { data: evidence = [] } = useQuery({
    queryKey: ["report-evidence", prescriptionAuditId],
    queryFn: () => fetchPrescriptionEvidence(Number(prescriptionAuditId)),
    enabled: Boolean(prescriptionAuditId),
  });
  const exportMutation = useMutation({ mutationFn: exportReportJson });
  const regenerateMutation = useMutation({
    mutationFn: async (report: GeneratedReport) => {
      if (report.target_type === "prescription_audit") {
        if (report.report_type === "patient_guidance") {
          return downloadPatientGuidanceReport(Number(report.target_id));
        }
        return downloadPrescriptionTechnicalReport(Number(report.target_id), report.anonymized);
      }
      if (report.target_type === "clinical_import") {
        return downloadReconciliationReport(Number(report.target_id), report.anonymized);
      }
      if (report.target_type === "protocol_run") {
        return downloadProtocolRunReportPdf(Number(report.target_id));
      }
      return downloadAuditReport({});
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["reports"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });

  return (
    <div className="grid gap-6">
      <header>
        <h1 className="text-3xl font-bold text-ink outline-none" id="page-title" tabIndex={-1}>{t("reportsPage.title")}</h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
          {t("reportsPage.description")}
        </p>
      </header>
      <PortugueseTextNotice />

      {isLoading ? <LoadingState label={t("reportsPage.loading")} /> : null}
      {!isLoading && reports.length === 0 ? (
        <EmptyState
          title={t("reportsPage.empty")}
          description={t("reportsPage.emptyBody")}
        />
      ) : null}

      {reports.length ? (
        <section className="grid items-start gap-4 xl:grid-cols-[0.9fr_1.1fr]">
          <div className="grid content-start gap-3">
            {reports.map((report) => (
              <ReportListItem
                isSelected={selected?.id === report.id}
                key={report.id}
                onSelect={() => setSelectedId(report.id)}
                report={report}
              />
            ))}
            {hasNextPage ? (
              <button className="btn-secondary" disabled={isFetchingNextPage} onClick={() => fetchNextPage()} type="button">
                {t("reportsPage.showMore", { shown: reports.length, total: data?.pages.at(-1)?.total })}
              </button>
            ) : null}
          </div>

          {selected ? (
            <ReportDetail
              evidence={evidence}
              exportDisabled={exportMutation.isPending}
              isRegenerating={regenerateMutation.isPending}
              onExportJson={() => exportMutation.mutate(selected.id)}
              onRegenerate={() => regenerateMutation.mutate(selected)}
              previewTitle={preview?.title ?? null}
              report={selected}
              timeline={timeline}
            />
          ) : null}
        </section>
      ) : null}

      <section className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm font-medium leading-6 text-amber-900">
        <div className="flex gap-3">
          <ShieldCheck aria-hidden="true" className="mt-0.5 h-5 w-5 shrink-0" />
          {t("reportsPage.notice")}
        </div>
      </section>
    </div>
  );
}

function ReportListItem({
  report,
  isSelected,
  onSelect,
}: {
  report: GeneratedReport;
  isSelected: boolean;
  onSelect: () => void;
}) {
  const { t } = useTranslation();
  return (
    <button
      className={[
        "rounded-lg border bg-surface p-4 text-left shadow-sm transition",
        isSelected ? "border-ocean bg-cyan-50" : "border-slate-200 hover:bg-slate-50",
      ].join(" ")}
      onClick={onSelect}
      type="button"
    >
      <div className="flex flex-wrap items-center gap-2">
        <FileText aria-hidden="true" className="h-5 w-5 text-ocean" />
        <h2 className="text-base font-bold text-ink">
          #{report.id} {translateCode("reportsPage.types", report.report_type)}
        </h2>
        <ReportBadge label={translateCode("reportsPage.status", report.status)} />
        {report.anonymized ? <ReportBadge label={t("reportsPage.anonymized")} tone="cyan" /> : null}
      </div>
      <p className="mt-2 text-sm text-slate-600">
        {formatDateTime(report.generated_at)}, {translateCode("reportsPage.targets", report.target_type)} #
        {report.target_id}
      </p>
      <p className="mt-2 truncate font-mono text-xs text-slate-500">
        {report.evidence_bundle_hash}
      </p>
    </button>
  );
}

function ReportDetail({
  report,
  previewTitle,
  timeline,
  evidence,
  exportDisabled,
  isRegenerating,
  onExportJson,
  onRegenerate,
}: {
  report: GeneratedReport;
  previewTitle: string | null;
  timeline: DecisionTimelineItem[];
  evidence: DecisionEvidenceItem[];
  exportDisabled: boolean;
  isRegenerating: boolean;
  onExportJson: () => void;
  onRegenerate: () => void;
}) {
  const { t } = useTranslation();
  return (
    <article className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <h2 className="text-lg font-bold text-ink">{translateCode("reportsPage.types", report.report_type)}</h2>
          <p className="mt-1 text-sm text-slate-600">
            {previewTitle ?? `${translateCode("reportsPage.targets", report.target_type)} #${report.target_id}`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn-secondary" disabled={exportDisabled} onClick={onExportJson} type="button">
            <FileJson aria-hidden="true" className="h-4 w-4" />
            JSON
          </button>
          <button className="btn-primary" disabled={isRegenerating} onClick={onRegenerate} type="button">
            <RotateCw aria-hidden="true" className="h-4 w-4" />
            {isRegenerating ? t("common.generating") : t("reportsPage.regenerate")}
          </button>
          <Link className="btn-secondary" to={`/audit?text=${encodeURIComponent(report.evidence_bundle_hash)}`}>
            <Eye aria-hidden="true" className="h-4 w-4" />
            {t("prescription.audit")}
          </Link>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <ReportMeta label={t("reportsPage.template")} value={report.template_version} />
        <ReportMeta label={t("reportsPage.appVersion")} value={report.prescripta_version} />
        <ReportMeta label={t("reportsPage.ai")} value={report.ai_provider && report.ai_provider !== "fallback" ? `${report.ai_provider} / ${report.ai_model ?? "-"}` : formatAI(null)} />
        <ReportMeta label={t("reportsPage.prompt")} value={report.ai_prompt_version ?? "-"} />
        <ReportMeta label={t("reportsPage.fileHash")} value={report.file_hash ?? "-"} />
        <ReportMeta label={t("reportsPage.fallback")} value={report.fallback_used ? t("common.yes") : t("common.no")} />
      </div>

      <p className="mt-4 break-all rounded-lg bg-slate-50 p-3 font-mono text-xs text-slate-600">
        {t("reportsPage.evidenceHash", { hash: report.evidence_bundle_hash })}
      </p>

      {timeline.length ? (
        <section className="mt-4 rounded-lg border border-slate-100 bg-slate-50 p-4">
          <h3 className="text-sm font-bold text-ink">{t("reportsPage.timeline")}</h3>
          <ol className="mt-3 grid gap-2">
            {timeline.map((item) => (
              <li className="text-sm text-slate-700" key={`${item.order}-${item.title}`}>
                <span className="font-bold">{item.title}</span>: {item.status}
              </li>
            ))}
          </ol>
        </section>
      ) : null}

      {evidence.length ? (
        <section className="mt-4 rounded-lg border border-slate-100 bg-slate-50 p-4">
          <h3 className="text-sm font-bold text-ink">{t("reportsPage.evidence")}</h3>
          <div className="mt-3 grid gap-2">
            {evidence.map((item, index) => (
              <p className="text-sm leading-6 text-slate-700" key={`${item.source_id}-${index}`}>
                <span className="font-bold">{item.source_id ?? item.code ?? t("reportsPage.source")}</span>:{" "}
                {item.evidence_summary ?? item.source_name ?? "-"}
              </p>
            ))}
          </div>
        </section>
      ) : null}

      <div className="mt-4">
        <TechnicalDetails copyValue={JSON.stringify(report.metadata_json, null, 2)}>
          <pre className="max-h-64 overflow-auto rounded-lg bg-code p-4 text-xs text-code-ink" tabIndex={0}>
            {JSON.stringify(report.metadata_json, null, 2)}
          </pre>
        </TechnicalDetails>
      </div>
    </article>
  );
}

function ReportMeta({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
      <p className="text-xs font-bold text-slate-500">{label}</p>
      <p className="mt-1 break-words text-sm font-semibold text-ink">{value}</p>
    </div>
  );
}

function ReportBadge({
  label,
  tone = "slate",
}: {
  label: string;
  tone?: "slate" | "cyan" | "green" | "amber";
}) {
  const classes = {
    slate: "bg-slate-100 text-slate-700",
    cyan: "bg-cyan-50 text-cyan-800",
    green: "bg-emerald-50 text-emerald-700",
    amber: "bg-amber-50 text-amber-800",
  }[tone];
  return <span className={`rounded-lg px-2.5 py-1 text-xs font-bold ${classes}`}>{label}</span>;
}
