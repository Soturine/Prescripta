import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { currentLocale } from "../../i18n";
import { clinicErrorMessage, fetchRequestedAppointments } from "../../services/clinic";
import type { Appointment, ClinicSetup } from "../../types/clinic";
import { formatClock, formatDay, localTime } from "../../utils/zonedTime";
import LoadingState from "../LoadingState";
import StatusPanel from "../ui/StatusPanel";
import AppointmentDialog from "./AppointmentDialog";
import { nothingToShow } from "../../services/network";

/** Tudo o que espera resposta, em qualquer unidade e data: na agenda, um pedido só aparece no dia dele. */
export default function Requested({ setup }: { setup: ClinicSetup }) {
  const { t } = useTranslation();
  const [chosen, setChosen] = useState<Appointment | null>(null);
  const query = useQuery({ queryKey: ["clinic", "requested"], queryFn: fetchRequestedAppointments });

  if (query.isPending) return <LoadingState label={t("schedule.loading")} />;
  if (!query.data || nothingToShow(query)) return <StatusPanel title={t("schedule.loadFailed")} tone="danger">{clinicErrorMessage(query.error)}</StatusPanel>;

  return (
    <section className="grid gap-4">
      <p className="max-w-[72ch] text-sm text-slate-600">{t("schedule.requested.description")}</p>
      {query.data.length ? (
        <ol className="surface-card divide-y divide-slate-200">
          {query.data.map((item) => (
            <li className="flex flex-wrap items-center gap-3 p-4" key={item.id}>
              <div className="mr-auto min-w-0">
                <strong>{item.patient.name}</strong>
                <p className="text-sm">
                  {t("schedule.requested.when", {
                    day: formatDay(localTime(item.starts_at, item.location.timezone).day, currentLocale(), { weekday: "long", day: "numeric", month: "long" }),
                    time: formatClock(item.starts_at, item.location.timezone, currentLocale()),
                    location: item.location.name,
                  })}
                </p>
                <p className="text-sm text-slate-600">{t("schedule.rowDetail", { service: item.service.name, practitioner: item.practitioner.name })}</p>
              </div>
              <button className="btn-primary" onClick={() => setChosen(item)} type="button">
                {t("schedule.requested.answer")}<span className="sr-only"> {item.patient.name}</span>
              </button>
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-sm">{t("schedule.requested.empty")}</p>
      )}
      {chosen ? <AppointmentDialog appointment={chosen} key={chosen.id} onChange={setChosen} onClose={() => setChosen(null)} onSeriesChange={() => setChosen(null)} setup={setup} /> : null}
    </section>
  );
}
