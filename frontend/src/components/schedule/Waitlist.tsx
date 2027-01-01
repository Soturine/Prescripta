import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { currentLocale } from "../../i18n";
import { clinicErrorMessage, fetchWaitlist, leaveWaitlist } from "../../services/clinic";
import type { ClinicSetup, WaitlistEntry } from "../../types/clinic";
import { formatDay, localTime } from "../../utils/zonedTime";
import LoadingState from "../LoadingState";
import StatusPanel from "../ui/StatusPanel";
import BookingDialog from "./BookingDialog";
import { nothingToShow } from "../../services/network";

export default function Waitlist({ setup }: { setup: ClinicSetup }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [booking, setBooking] = useState<WaitlistEntry | null>(null);
  const query = useQuery({ queryKey: ["clinic", "waitlist"], queryFn: fetchWaitlist });
  const leave = useMutation({
    mutationFn: leaveWaitlist,
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["clinic", "waitlist"] }),
  });

  if (query.isPending) return <LoadingState label={t("schedule.loading")} />;
  if (!query.data || nothingToShow(query)) return <StatusPanel title={t("schedule.loadFailed")} tone="danger">{clinicErrorMessage(query.error)}</StatusPanel>;

  return (
    <section className="grid gap-4">
      <p className="max-w-[72ch] text-sm text-slate-600">{t("schedule.waitlist.description")}</p>
      {leave.isError ? <p className="field-error" role="alert">{clinicErrorMessage(leave.error)}</p> : null}
      {query.data.length ? (
        <ol className="surface-card divide-y divide-slate-200">
          {query.data.map((entry) => (
            <li className="flex flex-wrap items-center gap-3 p-4" key={entry.id}>
              <div className="mr-auto min-w-0">
                <strong>{entry.patient.name}</strong>
                <p className="text-sm text-slate-600">
                  {t("schedule.rowDetail", { service: entry.service.name, practitioner: entry.practitioner?.name ?? t("schedule.anyPractitioner") })}
                </p>
                <p className="text-sm text-slate-600">
                  {t("schedule.waitlist.since", {
                    location: entry.location.name,
                    date: formatDay(localTime(entry.created_at, entry.location.timezone).day, currentLocale(), { dateStyle: "short" }),
                  })}
                </p>
              </div>
              <button className="btn-primary" onClick={() => setBooking(entry)} type="button">{t("schedule.waitlist.book")}</button>
              <button className="btn-secondary" disabled={leave.isPending} onClick={() => leave.mutate(entry.id)} type="button">
                {t("schedule.waitlist.leave")}<span className="sr-only"> {entry.patient.name}</span>
              </button>
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-sm">{t("schedule.waitlist.empty")}</p>
      )}
      {booking ? (
        <BookingDialog
          initialDay=""
          location={booking.location}
          onBooked={() => setBooking(null)}
          onClose={() => setBooking(null)}
          setup={setup}
          waiting={booking}
        />
      ) : null}
    </section>
  );
}
