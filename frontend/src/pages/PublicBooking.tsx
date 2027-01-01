import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation } from "react-router-dom";

import LanguageSelector from "../components/LanguageSelector";
import { currentLocale } from "../i18n";
import { clinicErrorMessage, fetchInviteSlots, requestInviteSlot } from "../services/clinic";
import { addDays, formatClock, formatDay, localTime } from "../utils/zonedTime";

/**
 * Página aberta por convite. O código vem no fragmento do endereço, que o navegador não envia ao
 * servidor nem em `Referer`. A resposta não diz quem é a pessoa, o serviço ou o profissional.
 */
export default function PublicBooking() {
  const { t } = useTranslation();
  const locale = currentLocale();
  const token = useLocation().hash.slice(1);
  const [day, setDay] = useState(() => localTime(new Date(), Intl.DateTimeFormat().resolvedOptions().timeZone).day);
  const [chosen, setChosen] = useState("");
  const query = useQuery({
    queryKey: ["invite-slots", token, day],
    queryFn: () => fetchInviteSlots(token, day),
    enabled: token.length >= 20,
    retry: false,
  });
  const request = useMutation({ mutationFn: () => requestInviteSlot(token, chosen), onError: () => query.refetch() });
  const zone = query.data?.timezone ?? "UTC";
  const when = (instant: string) =>
    t("publicBooking.when", {
      day: formatDay(localTime(instant, zone).day, locale, { weekday: "long", day: "numeric", month: "long" }),
      time: formatClock(instant, zone, locale),
    });

  return (
    <main className="mx-auto grid min-h-dvh max-w-2xl content-start gap-6 px-5 py-10">
      <div className="flex items-center justify-between gap-4">
        <p className="font-bold">{t("common.appName")}</p>
        <LanguageSelector />
      </div>
      <h1 className="text-3xl font-bold">{t("publicBooking.title")}</h1>
      {request.isSuccess ? (
        <section className="surface-card grid gap-2 p-5" role="status">
          <h2 className="text-lg font-bold">{t("publicBooking.sentTitle")}</h2>
          <p className="first-letter:uppercase">{when(request.data.starts_at)}</p>
          <p className="text-sm text-slate-600">{t("publicBooking.sentBody")}</p>
        </section>
      ) : token.length < 20 || (query.isError && !query.data) ? (
        <p role="alert">{query.isError ? clinicErrorMessage(query.error) : t("publicBooking.noInvite")}</p>
      ) : (
        <form
          className="grid gap-5"
          onSubmit={(event) => {
            event.preventDefault();
            if (chosen) request.mutate();
          }}
        >
          <p>{t("publicBooking.intro", { location: query.data?.location_name ?? "" })}</p>
          <div className="flex flex-wrap items-end gap-2">
            <label className="grid gap-1">
              <span className="label">{t("schedule.slots.from")}</span>
              <input
                className="field"
                onChange={(event) => {
                  if (event.target.value) setDay(event.target.value);
                  setChosen("");
                }}
                required
                type="date"
                value={day}
              />
            </label>
            <button className="btn-secondary" onClick={() => { setDay(addDays(day, 7)); setChosen(""); }} type="button">
              {t("schedule.slots.nextDays")}
            </button>
          </div>
          <fieldset aria-busy={query.isFetching} className="grid gap-2">
            <legend className="label mb-2">{t("schedule.slots.legend", { zone })}</legend>
            {query.data?.slots.length === 0 ? <p>{t("schedule.slots.none")}</p> : null}
            {query.data?.slots.map((slot) => (
              <label className="flex min-h-11 items-center gap-3 rounded-lg border border-slate-300 bg-surface px-3 has-checked:border-ocean has-checked:bg-cyan-50" key={slot}>
                <input checked={chosen === slot} name="slot" onChange={() => setChosen(slot)} type="radio" />
                <span className="first-letter:uppercase">{when(slot)}</span>
              </label>
            ))}
          </fieldset>
          {request.isError ? <p className="field-error" role="alert">{clinicErrorMessage(request.error)}</p> : null}
          <button className="btn-primary" disabled={!chosen || request.isPending} type="submit">{t("publicBooking.submit")}</button>
          <p className="field-hint">{t("publicBooking.notMedical")}</p>
        </form>
      )}
    </main>
  );
}
