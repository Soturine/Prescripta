import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { CalendarPlus, ChevronLeft, ChevronRight } from "lucide-react";
import { useState, useSyncExternalStore } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";

import { useAuth } from "../../context/AuthContext";
import { currentLocale } from "../../i18n";
import { clinicErrorMessage, fetchAppointments } from "../../services/clinic";
import type { Appointment, ClinicLocation, ClinicSetup } from "../../types/clinic";
import { remember, remembered } from "../../utils/remembered";
import { addDays, formatClock, formatDay, localTime, startOfWeek, zonedInstant } from "../../utils/zonedTime";
import LoadingState from "../LoadingState";
import StatusPanel from "../ui/StatusPanel";
import AppointmentDialog from "./AppointmentDialog";
import BookingDialog from "./BookingDialog";
import DayGrid from "./DayGrid";
import StatusTag from "./StatusTag";

const VIEWS = ["day", "week", "list"] as const;
type View = (typeof VIEWS)[number];
const REFRESH_MS = 30_000;
const WIDE = "(min-width: 48rem)";

function useWideScreen() {
  return useSyncExternalStore(
    (notify) => {
      const media = window.matchMedia(WIDE);
      media.addEventListener("change", notify);
      return () => media.removeEventListener("change", notify);
    },
    () => window.matchMedia(WIDE).matches,
  );
}

export default function Agenda({ setup, location }: { setup: ClinicSetup; location: ClinicLocation }) {
  const { t } = useTranslation();
  const { can } = useAuth();
  const locale = currentLocale();
  const zone = location.timezone;
  const wide = useWideScreen();
  const [params, setParams] = useSearchParams();
  const [selected, setSelected] = useState<Appointment | null>(null);
  const [booking, setBooking] = useState(false);
  const [notice, setNotice] = useState("");

  const today = localTime(new Date(), zone).day;
  const requestedDay = params.get("date") ?? "";
  const day = /^\d{4}-\d{2}-\d{2}$/.test(requestedDay) && !Number.isNaN(Date.parse(requestedDay)) ? requestedDay : today;
  const view: View = VIEWS.find((item) => item === (params.get("view") ?? remembered("schedule-view"))) ?? "day";
  const practitionerId = Number(params.get("practitioner")) || null;
  const first = view === "day" ? day : startOfWeek(day);
  const length = view === "day" ? 1 : 7;
  const days = Array.from({ length }, (_, index) => addDays(first, index));

  function update(changes: Record<string, string | null>) {
    setParams(
      (current) => {
        for (const [key, value] of Object.entries(changes)) {
          if (value) current.set(key, value);
          else current.delete(key);
        }
        return current;
      },
      { replace: true },
    );
  }

  const query = useQuery({
    queryKey: ["clinic", "appointments", location.id, first, length, practitionerId],
    queryFn: () =>
      fetchAppointments({
        starts_from: zonedInstant(first, "00:00", zone),
        starts_until: zonedInstant(addDays(first, length), "00:00", zone),
        location_id: location.id,
        practitioner_id: practitionerId ?? undefined,
      }),
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH_MS,
  });
  const appointments = query.data ?? [];
  const listed = selected && appointments.find((item) => item.id === selected.id);
  const shown = listed && listed.version >= selected.version ? listed : selected;
  // Cancelados e faltas liberam a vaga: na grade ficariam por cima de quem a ocupou.
  const occupying = appointments.filter((item) => item.status !== "cancelled" && item.status !== "no_show");
  const released = appointments.length - occupying.length;
  const readsUnit = can("schedule.read_unit");
  const columns = setup.practitioners.filter((item) =>
    practitionerId
      ? item.id === practitionerId
      : appointments.some((entry) => entry.practitioner.id === item.id) ||
        (readsUnit && setup.availabilities.some((entry) => entry.practitioner_id === item.id && entry.location_id === location.id)),
  );
  const title = view === "day"
    ? formatDay(day, locale, { weekday: "long", day: "numeric", month: "long", year: "numeric" })
    : t("schedule.weekOf", {
        start: formatDay(first, locale, { day: "numeric", month: "short" }),
        end: formatDay(days[6], locale, { day: "numeric", month: "short", year: "numeric" }),
      });

  return (
    <section aria-labelledby="agenda-title" className="grid gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <button aria-label={t(view === "day" ? "schedule.previousDay" : "schedule.previousWeek")} className="icon-button" onClick={() => update({ date: addDays(day, -length) })} type="button">
          <ChevronLeft aria-hidden="true" className="h-5 w-5" />
        </button>
        <button aria-label={t(view === "day" ? "schedule.nextDay" : "schedule.nextWeek")} className="icon-button" onClick={() => update({ date: addDays(day, length) })} type="button">
          <ChevronRight aria-hidden="true" className="h-5 w-5" />
        </button>
        <button className="btn-secondary" disabled={day === today} onClick={() => update({ date: null })} type="button">
          {t("schedule.today")}
        </button>
        <h2 aria-live="polite" className="mr-auto text-lg font-bold first-letter:uppercase" id="agenda-title">{title}</h2>
        {can("schedule.manage") ? (
          <button className="btn-primary" onClick={() => setBooking(true)} type="button">
            <CalendarPlus aria-hidden="true" className="h-4 w-4" />{t("schedule.booking.open")}
          </button>
        ) : null}
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <fieldset className="flex rounded-lg border border-slate-300">
          <legend className="sr-only">{t("schedule.view")}</legend>
          {VIEWS.map((item) => (
            <label className="view-option" key={item}>
              <input
                checked={view === item}
                className="sr-only"
                name="schedule-view"
                onChange={() => { remember("schedule-view", item); update({ view: item }); }}
                type="radio"
              />
              {t(`schedule.views.${item}`)}
            </label>
          ))}
        </fieldset>
        <label className="grid gap-1">
          <span className="label">{t("schedule.goToDate")}</span>
          <input className="field" onChange={(event) => update({ date: event.target.value || null })} type="date" value={day} />
        </label>
        {readsUnit ? (
          <label className="grid min-w-48 gap-1">
            <span className="label">{t("schedule.practitioner")}</span>
            <select className="field" onChange={(event) => update({ practitioner: event.target.value })} value={practitionerId ?? ""}>
              <option value="">{t("schedule.everyone")}</option>
              {setup.practitioners.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </label>
        ) : null}
        <p className="field-hint pb-2">{t("schedule.zoneNotice", { zone })}</p>
      </div>

      <p aria-live="polite" className="text-sm font-bold empty:hidden">{notice}</p>
      {query.isError ? <StatusPanel title={t("schedule.loadFailed")} tone="danger">{clinicErrorMessage(query.error)}</StatusPanel> : null}
      {query.isPending ? <LoadingState label={t("schedule.loading")} /> : null}

      {query.data && view === "day" && wide && columns.length ? (
        <DayGrid appointments={occupying} day={day} location={location} onSelect={setSelected} practitioners={columns} setup={setup} />
      ) : null}
      {query.data && view === "week" && wide ? (
        <ol className="grid grid-cols-7 gap-px overflow-hidden rounded-xl border border-slate-200 bg-slate-200">
          {days.map((item) => {
            const entries = occupying.filter((entry) => localTime(entry.starts_at, zone).day === item);
            return (
              <li aria-label={formatDay(item, locale, { dateStyle: "full" })} className="min-h-64 min-w-0 bg-surface p-2" key={item}>
                <button
                  aria-current={item === today ? "date" : undefined}
                  className="mb-2 w-full rounded-lg px-2 py-1 text-left text-sm font-bold hover:bg-slate-100 aria-[current]:bg-action aria-[current]:text-white"
                  onClick={() => update({ view: "day", date: item })}
                  type="button"
                >
                  {formatDay(item, locale, { weekday: "short", day: "numeric" })}
                </button>
                <ul className="grid grid-cols-1 gap-1">
                  {entries.map((entry) => (
                    <li key={entry.id}>
                      <button className="appointment-block w-full" data-status={entry.status} onClick={() => setSelected(entry)} type="button">
                        <span className="tabular-number block">{formatClock(entry.starts_at, zone, locale)}</span>
                        <strong className="block truncate">{entry.patient.name}</strong>
                        <span className="block truncate text-xs">{t(`schedule.statuses.${entry.status}`)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </li>
            );
          })}
        </ol>
      ) : null}
      {query.data && (view === "list" || !wide) ? (
        <ol className="grid gap-5">
          {days.map((item) => {
            const entries = appointments.filter((entry) => localTime(entry.starts_at, zone).day === item);
            if (!entries.length) return null;
            return (
              <li key={item}>
                {length > 1 ? <h3 className="mb-2 text-sm font-bold first-letter:uppercase">{formatDay(item, locale, { weekday: "long", day: "numeric", month: "long" })}</h3> : null}
                <ul className="surface-card divide-y divide-slate-200">
                  {entries.map((entry) => (
                    <li key={entry.id}>
                      <button className="agenda-row" onClick={() => setSelected(entry)} type="button">
                        <span className="tabular-number font-bold">{formatClock(entry.starts_at, zone, locale)}</span>
                        <span className="min-w-0">
                          <strong className="block">{entry.patient.name}</strong>
                          <span className="block text-sm text-slate-600">{t("schedule.rowDetail", { service: entry.service.name, practitioner: entry.practitioner.name })}</span>
                        </span>
                        <StatusTag status={entry.status} />
                      </button>
                    </li>
                  ))}
                </ul>
              </li>
            );
          })}
        </ol>
      ) : null}

      {query.data && !appointments.length ? <p className="text-sm text-slate-600">{t("schedule.empty")}</p> : null}
      {released && wide && view !== "list" ? (
        <button className="w-fit text-sm font-bold text-ocean underline" onClick={() => update({ view: "list" })} type="button">
          {t("schedule.releasedHidden", { count: released })}
        </button>
      ) : null}

      {shown ? <AppointmentDialog appointment={shown} key={shown.id} onChange={setSelected} onClose={() => setSelected(null)} onSeriesChange={(text) => { setSelected(null); setNotice(text); }} setup={setup} /> : null}
      {booking ? (
        <BookingDialog
          initialDay={day}
          location={location}
          onBooked={(appointment, total) => {
            const start = localTime(appointment.starts_at, zone);
            setBooking(false);
            setNotice(total > 1 ? t("schedule.series.done", { count: total, name: appointment.patient.name }) : t("schedule.booking.done", { name: appointment.patient.name, day: formatDay(start.day, locale, { dateStyle: "short" }), time: formatClock(appointment.starts_at, zone, locale) }));
            update({ date: start.day });
          }}
          onClose={() => setBooking(false)}
          setup={setup}
        />
      ) : null}
    </section>
  );
}
