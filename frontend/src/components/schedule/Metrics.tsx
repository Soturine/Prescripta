import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { currentLocale } from "../../i18n";
import { clinicErrorMessage, fetchClinicMetrics } from "../../services/clinic";
import type { AppointmentStatus, ClinicLocation } from "../../types/clinic";
import { addDays, localTime } from "../../utils/zonedTime";
import LoadingState from "../LoadingState";
import StatusPanel from "../ui/StatusPanel";

/** Cada taxa aparece com o que foi contado. Sem denominador não há taxa, e a tela diz isso. */
export default function Metrics({ location }: { location: ClinicLocation }) {
  const { t } = useTranslation();
  const locale = currentLocale();
  const [range, setRange] = useState(() => {
    const today = localTime(new Date(), location.timezone).day;
    return { from: addDays(today, -29), to: today };
  });
  const valid = Boolean(range.from && range.to && range.from <= range.to);
  const query = useQuery({
    queryKey: ["clinic", "metrics", location.id, range],
    queryFn: () => fetchClinicMetrics({ location_id: location.id, date_from: range.from, date_to: range.to }),
    enabled: valid,
  });
  const percent = (value: number | null) =>
    value === null ? t("schedule.metrics.noBase") : new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 1 }).format(value);
  const hours = (minutes: number) =>
    new Intl.NumberFormat(locale, { style: "unit", unit: "hour", maximumFractionDigits: 1 }).format(minutes / 60);
  const data = query.data;

  return (
    <section className="grid gap-5">
      <div className="flex flex-wrap gap-3">
        {(["from", "to"] as const).map((edge) => (
          <label className="grid gap-1" key={edge}>
            <span className="label">{t(`schedule.metrics.${edge}`)}</span>
            <input className="field" onChange={(event) => setRange({ ...range, [edge]: event.target.value })} type="date" value={range[edge]} />
          </label>
        ))}
      </div>
      {valid ? null : <p className="field-error">{t("schedule.metrics.invalidRange")}</p>}
      {query.isLoading ? <LoadingState label={t("schedule.loading")} /> : null}
      {query.isError ? <StatusPanel title={t("schedule.loadFailed")} tone="danger">{clinicErrorMessage(query.error)}</StatusPanel> : null}
      {data ? (
        <>
          <dl className="surface-card divide-y divide-slate-200">
            {[
              {
                name: t("schedule.metrics.occupancy"),
                value: percent(data.occupancy_rate),
                basis: t("schedule.metrics.occupancyBasis", { booked: hours(data.booked_minutes), offered: hours(data.offered_minutes) }),
              },
              {
                name: t("schedule.metrics.noShow"),
                value: percent(data.no_show_rate),
                basis: t("schedule.metrics.noShowBasis", { missed: data.by_status.no_show, total: data.attended_or_missed }),
              },
              {
                name: t("schedule.metrics.wait"),
                value: data.median_wait_minutes === null
                  ? t("schedule.metrics.noBase")
                  : new Intl.NumberFormat(locale, { style: "unit", unit: "minute", unitDisplay: "long" }).format(data.median_wait_minutes),
                basis: t("schedule.metrics.waitBasis", { count: data.waited_count }),
              },
            ].map((metric) => (
              <div className="grid gap-1 p-4 sm:grid-cols-[14rem_9rem_minmax(0,1fr)] sm:items-baseline" key={metric.name}>
                <dt className="font-bold">{metric.name}</dt>
                <dd className="tabular-number text-lg font-bold">{metric.value}</dd>
                <dd className="text-sm text-slate-600">{metric.basis}</dd>
              </div>
            ))}
          </dl>
          <table className="data-table max-w-md">
            <caption className="mb-2 text-left text-sm font-bold">{t("schedule.metrics.byStatus")}</caption>
            <tbody>
              {(Object.entries(data.by_status) as [AppointmentStatus, number][]).map(([status, count]) => (
                <tr key={status}>
                  <th className="font-normal" scope="row">{t(`schedule.statuses.${status}`)}</th>
                  <td className="tabular-number text-right">{count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : null}
    </section>
  );
}
