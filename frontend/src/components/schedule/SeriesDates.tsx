import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";

import { currentLocale } from "../../i18n";
import { clinicErrorMessage, previewSeries, problemText } from "../../services/clinic";
import type { SeriesPlan } from "../../types/clinic";
import { formatDay } from "../../utils/zonedTime";
import LoadingState from "../LoadingState";

/** Mostra data por data antes de marcar. Só quem marca decide pular; nada é pulado sozinho. */
export default function SeriesDates({ plan, onSkip, onReady }: {
  plan: SeriesPlan;
  onSkip: (dates: string[]) => void;
  onReady: (booked: number | null) => void;
}) {
  const { t } = useTranslation();
  const { skip_dates: skipped, ...request } = plan;
  const query = useQuery({
    queryKey: ["clinic", "slots", "series", request],
    queryFn: () => previewSeries({ ...request, skip_dates: [] }),
    staleTime: 0,
  });
  const dates = query.data;
  const pending = dates?.filter((item) => item.problem && !skipped.includes(item.date)).length ?? 0;
  const booked = dates ? dates.length - skipped.length : 0;
  const ready = dates && !query.isFetching && !pending && booked > 0 ? booked : null;
  useEffect(() => onReady(ready), [onReady, ready]);

  if (query.isPending) return <LoadingState label={t("common.loading")} />;
  if (query.isError) return <p className="field-error" role="alert">{clinicErrorMessage(query.error)}</p>;
  return (
    <fieldset className="grid gap-2">
      <legend className="label mb-1">{t("schedule.series.dates")}</legend>
      <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200">
        {query.data.map((item) => {
          const day = formatDay(item.date, currentLocale(), { weekday: "short", day: "2-digit", month: "2-digit", year: "numeric" });
          const skip = skipped.includes(item.date);
          return (
            <li className="flex min-h-11 flex-wrap items-center justify-between gap-x-4 px-3 py-1 text-sm" key={item.date}>
              <span>
                <span className={skip ? "text-slate-500 line-through" : "font-bold"}>{day}</span>
                {item.problem ? <span className="block text-danger">{problemText(item.problem)}</span> : null}
              </span>
              <label className="flex min-h-9 items-center gap-2">
                <input
                  aria-label={t("schedule.series.skipDate", { date: day })}
                  checked={skip}
                  onChange={(event) => onSkip(event.target.checked ? [...skipped, item.date] : skipped.filter((date) => date !== item.date))}
                  type="checkbox"
                />
                {t("schedule.series.skip")}
              </label>
            </li>
          );
        })}
      </ul>
      {pending ? <p className="field-hint">{t("schedule.series.pending", { count: pending })}</p> : null}
    </fieldset>
  );
}
