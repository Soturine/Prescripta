import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { currentLocale } from "../../i18n";
import { clinicErrorMessage, fetchSlots } from "../../services/clinic";
import type { ClinicLocation, ClinicSetup, Slot } from "../../types/clinic";
import { addDays, formatClock, formatDay, localTime, zonedInstant } from "../../utils/zonedTime";

export type ChosenSlot = { startsAt: string; practitionerId: number; fitIn: boolean };

const DAYS_SHOWN = 7;

export default function SlotPicker({
  setup,
  location,
  serviceId,
  practitionerId,
  initialDay,
  value,
  onChange,
}: {
  setup: ClinicSetup;
  location: ClinicLocation;
  serviceId: number;
  practitionerId: number | null;
  initialDay: string;
  value: ChosenSlot | null;
  onChange: (slot: ChosenSlot | null) => void;
}) {
  const { t } = useTranslation();
  const locale = currentLocale();
  const [today] = useState(() => localTime(new Date(), location.timezone).day);
  const [day, setDay] = useState(initialDay < today ? today : initialDay);
  const [fitIn, setFitIn] = useState(false);
  const [fitInTime, setFitInTime] = useState("");
  const [fitInPractitioner, setFitInPractitioner] = useState(practitionerId ? String(practitionerId) : "");

  const query = useQuery({
    queryKey: ["clinic", "slots", serviceId, location.id, practitionerId, day],
    queryFn: () =>
      fetchSlots({
        service_id: serviceId,
        location_id: location.id,
        practitioner_id: practitionerId ?? undefined,
        date_from: day,
        days: DAYS_SHOWN,
      }),
    enabled: Boolean(day) && !fitIn,
    staleTime: 0,
  });

  const byDay = new Map<string, Slot[]>();
  for (const slot of query.data ?? []) {
    const key = localTime(slot.starts_at, location.timezone).day;
    byDay.set(key, [...(byDay.get(key) ?? []), slot]);
  }

  function changeDay(next: string) {
    setDay(next);
    onChange(null);
  }

  function changeFitIn(next: { day?: string; time?: string; practitioner?: string }) {
    const time = next.time ?? fitInTime;
    const who = next.practitioner ?? fitInPractitioner;
    const date = next.day ?? day;
    setFitInTime(time);
    setFitInPractitioner(who);
    setDay(date);
    onChange(
      date && time && who
        ? { startsAt: zonedInstant(date, time, location.timezone), practitionerId: Number(who), fitIn: true }
        : null,
    );
  }

  return (
    <fieldset className="grid gap-3">
      <legend className="label mb-2">{t("schedule.slots.legend", { zone: location.timezone })}</legend>
      <label className="flex items-start gap-2 text-sm">
        <input
          checked={fitIn}
          className="mt-1"
          onChange={(event) => {
            setFitIn(event.target.checked);
            onChange(null);
          }}
          type="checkbox"
        />
        <span>
          {t("schedule.slots.fitIn")}
          <span className="field-hint block">{t("schedule.slots.fitInHint")}</span>
        </span>
      </label>
      <div className="flex flex-wrap items-end gap-2">
        <label className="grid gap-1">
          <span className="label">{t(fitIn ? "schedule.slots.day" : "schedule.slots.from")}</span>
          <input
            className="field"
            min={today}
            onChange={(event) => (fitIn ? changeFitIn({ day: event.target.value }) : changeDay(event.target.value))}
            required
            type="date"
            value={day}
          />
        </label>
        {fitIn ? (
          <>
            <label className="grid gap-1">
              <span className="label">{t("schedule.slots.time")}</span>
              <input
                className="field"
                onChange={(event) => changeFitIn({ time: event.target.value })}
                type="time"
                value={fitInTime}
              />
            </label>
            <label className="grid min-w-48 flex-1 gap-1">
              <span className="label">{t("schedule.practitioner")}</span>
              <select
                className="field"
                onChange={(event) => changeFitIn({ practitioner: event.target.value })}
                value={fitInPractitioner}
              >
                <option value="">{t("schedule.choose")}</option>
                {setup.practitioners.map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </select>
            </label>
          </>
        ) : (
          <button className="btn-secondary" onClick={() => changeDay(addDays(day, DAYS_SHOWN))} type="button">
            {t("schedule.slots.nextDays")}
          </button>
        )}
      </div>

      {fitIn ? null : (
        <div aria-busy={query.isFetching} aria-live="polite" className="grid max-h-72 gap-4 overflow-y-auto pr-1" tabIndex={0}>
          {query.isError ? <p className="field-error">{clinicErrorMessage(query.error)}</p> : null}
          {query.isPending && day ? <p className="field-hint">{t("schedule.slots.loading")}</p> : null}
          {query.data?.length === 0 ? <p className="text-sm text-slate-600">{t("schedule.slots.none")}</p> : null}
          {[...byDay].map(([key, slots]) => (
            <div key={key}>
              <h3 className="text-sm font-bold">
                {formatDay(key, locale, { weekday: "long", day: "numeric", month: "long" })}
              </h3>
              <div className="mt-2 flex flex-wrap gap-2">
                {slots.map((slot) => {
                  const selected = value?.startsAt === slot.starts_at && value.practitionerId === slot.practitioner.id;
                  return (
                    <button
                      aria-pressed={selected}
                      className="slot-chip"
                      key={`${slot.starts_at}-${slot.practitioner.id}`}
                      onClick={() =>
                        onChange({ startsAt: slot.starts_at, practitionerId: slot.practitioner.id, fitIn: false })
                      }
                      type="button"
                    >
                      <span className="tabular-number font-bold">
                        {formatClock(slot.starts_at, location.timezone, locale)}
                      </span>
                      {practitionerId ? null : <span className="text-xs">{slot.practitioner.name}</span>}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </fieldset>
  );
}
