import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { useAuth } from "../context/AuthContext";
import { useCanOpen } from "../hooks/useCanOpen";
import { currentLocale } from "../i18n";
import { fetchAppointments } from "../services/clinic";
import { fetchOwnRecords, OWN_RECORDS_PAGE } from "../services/records";
import { addDays, formatClock, localTime, zonedInstant } from "../utils/zonedTime";
import StatusTag from "./schedule/StatusTag";

const OVER = ["completed", "cancelled", "no_show"];
const SHOWN = 6;

/** O começo do dia de quem atende: quem falta atender e o que falta assinar. */
export default function Today() {
  const { t } = useTranslation();
  const { can, user } = useAuth();
  const canOpen = useCanOpen();
  const attends = can("schedule.read_own") && canOpen("/schedule");
  const writes = can("record.write") && canOpen("/records");
  const zone = user!.organization.timezone;
  const { day } = localTime(new Date(), zone);
  const visits = useQuery({
    queryKey: ["clinic", "appointments", "today", day, user!.id],
    queryFn: () => fetchAppointments({ starts_from: zonedInstant(day, "00:00", zone), starts_until: zonedInstant(addDays(day, 1), "00:00", zone), practitioner_id: user!.id }),
    enabled: attends, refetchInterval: 60_000,
  });
  const drafts = useQuery({ queryKey: ["own-records", "draft", "count"], queryFn: () => fetchOwnRecords("draft"), enabled: writes });
  const left = (visits.data ?? []).filter((item) => !OVER.includes(item.status));
  const unsigned = drafts.data?.length ?? 0;
  if (!attends && !unsigned) return null;
  return (
    <section aria-labelledby="today" className="surface-card grid gap-4 p-4 sm:p-5">
      <h2 className="text-lg font-bold" id="today">{t("today.title")}</h2>
      {left.length ? (
        <ul aria-label={t("today.title")} className="divide-y divide-slate-200">
          {left.slice(0, SHOWN).map((item) => (
            <li className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5 text-sm" key={item.id}>
              <span className="tabular-number font-bold">{formatClock(item.starts_at, item.location.timezone, currentLocale())}</span>
              <span className="min-w-0 flex-1 basis-40 font-semibold">{item.patient.name}</span>
              <StatusTag status={item.status} />
            </li>
          ))}
        </ul>
      ) : null}
      {attends && visits.data && !left.length ? <p className="text-sm text-slate-600">{t("today.free")}</p> : null}
      {visits.isError ? <p className="field-error" role="alert">{t("today.failed")}</p> : null}
      <div className="flex flex-wrap gap-3">
        {attends ? <Link className="btn-secondary" to="/schedule">{left.length > SHOWN ? t("today.more", { count: left.length - SHOWN }) : t("today.open")}</Link> : null}
        {unsigned ? <Link className="btn-secondary" to="/records">{t(unsigned === OWN_RECORDS_PAGE ? "today.manyDrafts" : "today.drafts", { count: unsigned })}</Link> : null}
      </div>
    </section>
  );
}
