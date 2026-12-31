import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../../context/AuthContext";
import { currentLocale } from "../../i18n";
import { clinicErrorMessage, createSetupItem, dispatchReminders, removeSetupItem } from "../../services/clinic";
import type { ClinicLocation, ClinicSetup } from "../../types/clinic";
import { addDays, formatDay, localTime, zonedInstant } from "../../utils/zonedTime";

type Resource = Parameters<typeof removeSetupItem>[0];
type Fields = Record<string, string>;

const TIMEZONES = typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [];

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="grid min-w-32 flex-1 gap-1"><span className="label">{label}</span>{children}</label>;
}

/** Uma seção por cadastro: o que existe, como tirar de uso e como acrescentar. */
function Section({
  resource,
  title,
  hint,
  items,
  build,
  children,
}: {
  resource: Resource;
  title: string;
  hint?: string;
  items: { id: number; label: string }[];
  build: (fields: Fields) => Record<string, unknown>;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["clinic"] });
  const [form, setForm] = useState(0);
  const create = useMutation({
    mutationFn: (payload: Record<string, unknown>) => createSetupItem<{ affected_appointments?: number }>(resource, payload),
    onSuccess: async () => {
      setForm((current) => current + 1);
      await refresh();
    },
  });
  const remove = useMutation({ mutationFn: (id: number) => removeSetupItem(resource, id), onSuccess: refresh });
  const error = create.error ?? remove.error;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const entries = [...new FormData(event.currentTarget)].map(([key, value]) => [key, String(value)]);
    create.mutate(build(Object.fromEntries(entries)));
  }

  return (
    <section className="grid gap-3 border-t border-slate-200 pt-5">
      <div>
        <h2 className="text-lg font-bold">{title}</h2>
        {hint ? <p className="field-hint">{hint}</p> : null}
      </div>
      {items.length ? (
        <ul className="grid gap-1">
          {items.map((item) => (
            <li className="flex items-center justify-between gap-3 text-sm" key={item.id}>
              <span>{item.label}</span>
              <button className="btn-secondary" disabled={remove.isPending} onClick={() => remove.mutate(item.id)} type="button">
                {t("schedule.setup.remove")}<span className="sr-only"> {item.label}</span>
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-slate-600">{t("schedule.setup.none")}</p>
      )}
      <form aria-label={t("schedule.setup.addTo", { title })} className="flex flex-wrap items-end gap-3" key={form} onSubmit={submit}>
        {children}
        <button className="btn-primary" disabled={create.isPending} type="submit">{t("schedule.setup.add")}</button>
      </form>
      <div aria-live="polite">
        {error ? <p className="field-error">{clinicErrorMessage(error)}</p> : null}
        {create.data?.affected_appointments ? (
          <p className="text-sm font-bold text-amber-800">{t("schedule.setup.affected", { count: create.data.affected_appointments })}</p>
        ) : null}
      </div>
    </section>
  );
}

export default function Configuration({ setup, location }: { setup: ClinicSetup; location: ClinicLocation | null }) {
  const { t } = useTranslation();
  const locale = currentLocale();
  const { user } = useAuth();
  const reminders = useMutation({ mutationFn: dispatchReminders });
  const nameOf = (id: number | null) => setup.practitioners.find((item) => item.id === id)?.name ?? "";
  // 04/01/2027 é segunda-feira: basta somar o índice do dia.
  const weekday = (index: number) => formatDay(addDays("2027-01-04", index), locale, { weekday: "long" });
  const practitioners = setup.practitioners.map((item) => <option key={item.id} value={item.id}>{item.name}</option>);

  return (
    <div className="grid gap-6">
      <Section
        build={(fields) => ({ name: fields.name, timezone: fields.timezone })}
        hint={t("schedule.setup.locationsHint")}
        items={setup.locations.map((item) => ({ id: item.id, label: t("schedule.setup.locationItem", item) }))}
        resource="locations"
        title={t("schedule.setup.locations")}
      >
        <Field label={t("schedule.setup.name")}><input className="field" maxLength={120} minLength={2} name="name" required /></Field>
        <Field label={t("schedule.setup.timezone")}>
          <input className="field" defaultValue={user?.organization.timezone} list="timezones" name="timezone" required />
        </Field>
        <datalist id="timezones">{TIMEZONES.map((item) => <option key={item} value={item} />)}</datalist>
      </Section>
      <Section
        build={(fields) => ({
          name: fields.name,
          duration_minutes: Number(fields.duration),
          buffer_minutes: Number(fields.buffer),
        })}
        hint={t("schedule.setup.servicesHint")}
        items={setup.services.map((item) => ({ id: item.id, label: t("schedule.setup.serviceItem", { name: item.name, duration: item.duration_minutes, buffer: item.buffer_minutes }) }))}
        resource="services"
        title={t("schedule.setup.services")}
      >
        <Field label={t("schedule.setup.name")}><input className="field" maxLength={120} minLength={2} name="name" required /></Field>
        <Field label={t("schedule.setup.duration")}><input className="field" defaultValue={30} max={480} min={5} name="duration" required type="number" /></Field>
        <Field label={t("schedule.setup.buffer")}><input className="field" defaultValue={0} max={120} min={0} name="buffer" required type="number" /></Field>
      </Section>
      {location ? (
        <>
          <Section
            build={(fields) => ({ name: fields.name, location_id: location.id })}
            items={setup.resources.filter((item) => item.location_id === location.id).map((item) => ({ id: item.id, label: item.name }))}
            resource="resources"
            title={t("schedule.setup.rooms", { location: location.name })}
          >
            <Field label={t("schedule.setup.name")}><input className="field" maxLength={120} minLength={2} name="name" required /></Field>
          </Section>
          <Section
            build={(fields) => ({
              practitioner_id: Number(fields.practitioner),
              location_id: location.id,
              weekday: Number(fields.weekday),
              start_time: fields.start,
              end_time: fields.end,
              valid_from: fields.from,
              valid_until: fields.until || null,
            })}
            hint={t("schedule.setup.availabilityHint", { zone: location.timezone })}
            items={setup.availabilities.filter((item) => item.location_id === location.id).map((item) => ({
              id: item.id,
              label: t("schedule.setup.availabilityItem", {
                name: nameOf(item.practitioner_id),
                weekday: weekday(item.weekday),
                start: item.start_time.slice(0, 5),
                end: item.end_time.slice(0, 5),
              }),
            }))}
            resource="availabilities"
            title={t("schedule.setup.availability", { location: location.name })}
          >
            <Field label={t("schedule.practitioner")}>
              <select className="field" defaultValue="" name="practitioner" required><option value="">{t("schedule.choose")}</option>{practitioners}</select>
            </Field>
            <Field label={t("schedule.setup.weekday")}>
              <select className="field" name="weekday">{[0, 1, 2, 3, 4, 5, 6].map((index) => <option key={index} value={index}>{weekday(index)}</option>)}</select>
            </Field>
            <Field label={t("schedule.setup.start")}><input className="field" name="start" required type="time" /></Field>
            <Field label={t("schedule.setup.end")}><input className="field" name="end" required type="time" /></Field>
            <Field label={t("schedule.setup.validFrom")}><input className="field" defaultValue={localTime(new Date(), location.timezone).day} name="from" required type="date" /></Field>
            <Field label={t("schedule.setup.validUntil")}><input className="field" name="until" type="date" /></Field>
          </Section>
          <Section
            build={(fields) => ({
              practitioner_id: fields.practitioner ? Number(fields.practitioner) : null,
              location_id: location.id,
              kind: fields.kind,
              starts_at: zonedInstant(fields.startDay, fields.start, location.timezone),
              ends_at: zonedInstant(fields.endDay, fields.end, location.timezone),
            })}
            hint={t("schedule.setup.blocksHint")}
            items={setup.blocks.filter((item) => item.location_id === null || item.location_id === location.id).map((item) => ({
              id: item.id,
              label: t("schedule.setup.blockItem", {
                kind: t(`schedule.blockKinds.${item.kind}`),
                who: nameOf(item.practitioner_id) || t("schedule.everyone"),
                start: new Intl.DateTimeFormat(locale, { dateStyle: "short", timeStyle: "short", timeZone: location.timezone }).format(new Date(item.starts_at)),
                end: new Intl.DateTimeFormat(locale, { dateStyle: "short", timeStyle: "short", timeZone: location.timezone }).format(new Date(item.ends_at)),
              }),
            }))}
            resource="blocks"
            title={t("schedule.setup.blocks", { location: location.name })}
          >
            <Field label={t("schedule.setup.kind")}>
              <select className="field" name="kind">{(["block", "vacation", "holiday"] as const).map((kind) => <option key={kind} value={kind}>{t(`schedule.blockKinds.${kind}`)}</option>)}</select>
            </Field>
            <Field label={t("schedule.practitioner")}>
              <select className="field" name="practitioner"><option value="">{t("schedule.everyone")}</option>{practitioners}</select>
            </Field>
            <Field label={t("schedule.setup.startDay")}><input className="field" name="startDay" required type="date" /></Field>
            <Field label={t("schedule.setup.start")}><input className="field" name="start" required type="time" /></Field>
            <Field label={t("schedule.setup.endDay")}><input className="field" name="endDay" required type="date" /></Field>
            <Field label={t("schedule.setup.end")}><input className="field" name="end" required type="time" /></Field>
          </Section>
        </>
      ) : null}
      <section className="grid gap-3 border-t border-slate-200 pt-5">
        <div>
          <h2 className="text-lg font-bold">{t("schedule.setup.reminders")}</h2>
          <p className="field-hint max-w-[72ch]">{t("schedule.setup.remindersHint")}</p>
        </div>
        <button className="btn-secondary w-fit" disabled={reminders.isPending} onClick={() => reminders.mutate()} type="button">
          {t("schedule.setup.dispatch")}
        </button>
        <p aria-live="polite" className="text-sm font-bold empty:hidden">
          {reminders.data ? t("schedule.setup.dispatched", { sent: reminders.data.sent, cancelled: reminders.data.cancelled }) : ""}
          {reminders.isError ? clinicErrorMessage(reminders.error) : ""}
        </p>
      </section>
    </div>
  );
}
