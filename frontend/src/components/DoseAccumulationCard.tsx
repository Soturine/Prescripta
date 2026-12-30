import { Calculator } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { DoseSummary } from "../types/prescription";
import { formatDose, translateCode } from "../utils/formatters";

export default function DoseAccumulationCard({ summary }: { summary: DoseSummary }) {
  const { t } = useTranslation();
  const rows = [
    [t("doseAccumulation.dailyDose"), formatDose(summary.daily_total_mg)],
    [t("doseAccumulation.plannedDuration"), summary.duration_days ? t("common.days", { value: summary.duration_days }) : t("doseAccumulation.durationMissing")],
    [
      t("doseAccumulation.cumulativeDose"),
      summary.estimated_cumulative_dose_mg
        ? formatDose(summary.estimated_cumulative_dose_mg)
        : "-",
    ],
    [t("doseAccumulation.dailyLimit"), formatDose(summary.max_daily_dose_mg)],
    [t("doseAccumulation.maxDuration"), summary.max_duration_days ? t("common.days", { value: summary.max_duration_days }) : "-"],
    [
      t("doseAccumulation.cumulativeLimit"),
      summary.max_cumulative_dose_mg ? formatDose(summary.max_cumulative_dose_mg) : "-",
    ],
    [t("doseAccumulation.continuousUse"), summary.continuous_use ? t("common.yes") : t("common.no")],
    [t("doseAccumulation.monitoring"), summary.monitoring_required ? t("common.yes") : t("common.no")],
  ];
  const mechanismRows = [
    [t("doseAccumulation.mechanism"), summary.mechanism_profile.mechanism_of_action ?? "-"],
    [t("doseAccumulation.metabolism"), summary.mechanism_profile.metabolism_organs.join(", ") || "-"],
    [t("doseAccumulation.elimination"), summary.mechanism_profile.elimination_organs.join(", ") || "-"],
    [t("doseAccumulation.renalElimination"), translateCode("clinicalLevel", summary.mechanism_profile.renal_elimination_level)],
    [t("doseAccumulation.hepaticMetabolism"), translateCode("clinicalLevel", summary.mechanism_profile.hepatic_metabolism_level)],
    [t("doseAccumulation.cyp"), summary.mechanism_profile.cyp_interactions.join(", ") || "-"],
  ];

  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex items-center gap-3">
        <Calculator aria-hidden="true" className="h-5 w-5 text-ocean" />
        <h2 className="text-lg font-bold text-ink">{t("doseAccumulation.title")}</h2>
      </div>
      <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
        {rows.map(([label, value]) => (
          <div key={label} className="rounded-lg border border-slate-100 bg-slate-50 p-3">
            <dt className="label">{label}</dt>
            <dd className="mt-1 font-semibold text-ink">{value}</dd>
          </div>
        ))}
      </dl>
      {summary.monitoring_notes ? (
        <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm font-medium text-amber-900">
          {summary.monitoring_notes}
        </p>
      ) : null}
      <div className="mt-4 border-t border-slate-100 pt-4">
        <h3 className="text-sm font-bold text-ink">
          {t("doseAccumulation.pharmacology")}
        </h3>
        <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {mechanismRows.map(([label, value]) => (
            <div key={label} className="rounded-lg border border-slate-100 bg-slate-50 p-3">
              <dt className="label">{label}</dt>
              <dd className="mt-1 font-semibold text-ink">{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}
