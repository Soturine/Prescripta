import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { calendarLink } from "../services/api";
import { clinicErrorMessage, createCalendarFeed, fetchCalendarFeed, removeCalendarFeed } from "../services/clinic";
import { formatDateTime } from "../utils/formatters";
import CopyLink from "./CopyLink";
import LoadingState from "./LoadingState";

export default function CalendarFeed() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const feed = useQuery({ queryKey: ["calendar-feed"], queryFn: fetchCalendarFeed });
  const settle = () => client.invalidateQueries({ queryKey: ["calendar-feed"] });
  const create = useMutation({ mutationFn: createCalendarFeed, onSuccess: settle });
  const remove = useMutation({ mutationFn: removeCalendarFeed, onSuccess: async () => { create.reset(); await settle(); } });
  const busy = create.isPending || remove.isPending;
  const failure = feed.error ?? create.error ?? remove.error;
  return (
    <section className="surface-card grid gap-4 p-5">
      <h2 className="text-lg font-bold">{t("calendarFeed.title")}</h2>
      <p className="max-w-[70ch] text-sm leading-6 text-slate-700">{t("calendarFeed.body")}</p>
      {feed.isPending ? <LoadingState label={t("common.loading")} /> : null}
      {failure ? <p className="field-error" role="alert">{clinicErrorMessage(failure)}</p> : null}
      {create.data ? <CopyLink hint={t("calendarFeed.linkHint")} label={t("calendarFeed.link")} link={calendarLink(create.data)} /> : null}
      {feed.data ? (
        <>
          {feed.data.active ? (
            <p className="text-sm text-slate-700">
              {t("calendarFeed.since", { date: formatDateTime(feed.data.created_at!) })}{" "}
              {feed.data.last_read_at ? t("calendarFeed.lastRead", { date: formatDateTime(feed.data.last_read_at) }) : t("calendarFeed.neverRead")}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <button className="btn-secondary" disabled={busy} onClick={() => create.mutate()} type="button">{t(feed.data.active ? "calendarFeed.replace" : "calendarFeed.create")}</button>
            {feed.data.active ? <button className="btn-secondary" disabled={busy} onClick={() => remove.mutate()} type="button">{t("calendarFeed.remove")}</button> : null}
          </div>
          {feed.data.active && !create.data ? <p className="field-hint">{t("calendarFeed.replaceHint")}</p> : null}
        </>
      ) : null}
    </section>
  );
}
