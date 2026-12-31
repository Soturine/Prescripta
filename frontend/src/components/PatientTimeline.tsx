import { useInfiniteQuery } from "@tanstack/react-query";
import { LockKeyhole } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { currentLocale } from "../i18n";
import { fetchCareTimeline } from "../services/api";
import type { TimelineItem } from "../types/careTimeline";
import { formatDateTime, formatStatus, translateCode } from "../utils/formatters";
import { formatDay } from "../utils/zonedTime";
import LoadingState from "./LoadingState";
import Badge from "./ui/Badge";

const PAGE_SIZE = 15;
const STATUS_TEXTS: Partial<Record<TimelineItem["kind"], string>> = {
  visit: "schedule.statuses",
  appointment: "schedule.statuses",
  record: "records.status",
};

function Entry({ item }: { item: TimelineItem }) {
  const { t } = useTranslation();
  const day = (options: Intl.DateTimeFormatOptions) => formatDay(item.occurred_at.slice(0, 10), currentLocale(), options);
  const texts = STATUS_TEXTS[item.kind];
  return (
    <li className="grid gap-x-5 gap-y-1 py-4 sm:grid-cols-[9.5rem_minmax(0,1fr)]">
      <div className="text-sm">
        <p className="font-semibold text-ink">{t(`careTimeline.kinds.${item.kind}`)}</p>
        {item.precision === "recorded" ? (
          <p className="text-slate-600">{t("careTimeline.recorded", { date: formatDateTime(item.occurred_at) })}</p>
        ) : (
          <time className="text-slate-600 tabular-nums" dateTime={item.precision === "day" ? item.occurred_at.slice(0, 10) : item.occurred_at}>
            {item.precision === "day" ? day({ dateStyle: "short" }) : formatDateTime(item.occurred_at)}
          </time>
        )}
      </div>
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {item.kind === "record"
            ? <Link className="font-bold text-ocean underline-offset-4 hover:underline" to={`/records/${item.source.id}`}>{item.title}</Link>
            : <strong className="text-ink">{item.title}</strong>}
          <span className="text-sm text-slate-600">{texts ? translateCode(texts, item.status) : formatStatus(item.status)}</span>
          {item.restricted ? <Badge icon={<LockKeyhole aria-hidden="true" className="h-3.5 w-3.5" />} tone="ai">{t("records.classes.restricted")}</Badge> : null}
          {item.addenda ? <Badge>{t("records.addendaCount", { count: item.addenda })}</Badge> : null}
        </div>
        {item.author ? <p className="text-sm text-slate-600">{item.author}</p> : null}
        {item.summary ? <p className="mt-1 max-w-prose text-sm">{item.summary}</p> : null}
        {item.follow_up_days ? <p className="mt-1 text-sm">{t("careTimeline.followUp", { count: item.follow_up_days })}</p> : null}
        {item.source.system ? <p className="mt-1 text-xs text-slate-600">{t("careTimeline.source", { system: item.source.system })}</p> : null}
      </div>
    </li>
  );
}

export default function PatientTimeline({ patientId }: { patientId: number }) {
  const { t } = useTranslation();
  const query = useInfiniteQuery({
    queryKey: ["patients", patientId, "care-timeline"],
    queryFn: ({ pageParam }) => fetchCareTimeline(patientId, { limit: PAGE_SIZE, offset: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((sum, page) => sum + page.items.length, 0);
      return last.items.length && loaded < last.total ? loaded : undefined;
    },
    enabled: Number.isFinite(patientId),
  });
  // Um item novo entre duas páginas desloca a lista; sem isto ele se repetiria.
  const items = [...new Map(query.data?.pages.flatMap((page) => page.items).map((item) => [`${item.kind}-${item.source.id}`, item])).values()];
  const last = query.data?.pages.at(-1);

  return (
    <section aria-labelledby="activity-title" className="surface-card scroll-mt-28 p-5" id="activity">
      <h2 className="text-lg font-bold text-ink" id="activity-title">{t("careTimeline.title")}</h2>
      <p className="mt-1 text-sm text-slate-600">{t("careTimeline.hint")}</p>
      {query.isPending ? <LoadingState label={t("common.loading")} /> : null}
      {query.isError ? <p className="field-error mt-3" role="alert">{t("careTimeline.loadError")}</p> : null}
      {items.length ? (
        <ol aria-label={t("careTimeline.list")} className="mt-2 divide-y divide-slate-200">
          {items.map((item) => <Entry item={item} key={`${item.kind}-${item.source.id}`} />)}
        </ol>
      ) : null}
      {last && !items.length ? <p className="mt-3 text-sm">{t("careTimeline.empty")}</p> : null}
      {query.hasNextPage && last ? (
        <button className="btn-secondary mt-2" disabled={query.isFetchingNextPage} onClick={() => query.fetchNextPage()} type="button">
          {t("careTimeline.more", { count: last.total - items.length })}
        </button>
      ) : null}
      {last?.not_shown.length ? (
        <p className="mt-3 border-t border-slate-200 pt-3 text-sm text-slate-600">
          {t("careTimeline.notShown", {
            kinds: new Intl.ListFormat(currentLocale()).format(last.not_shown.map((kind) => t(`careTimeline.hiddenKinds.${kind}`))),
          })}
        </p>
      ) : null}
    </section>
  );
}
