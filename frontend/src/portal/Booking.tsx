import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import FormField from "../components/FormField";
import { localTime } from "../utils/zonedTime";
import { book, fetchBookingOptions, fetchSlots } from "./client";
import Screen, { Loaded, Problem } from "./Screen";
import { usePerson, useSession, useTitle } from "./session";
import type { BookingOptions, PortalSlots } from "./types";
import { clock, dayAndTime, longDay } from "./when";

export default function Booking() {
  const { t } = useTranslation();
  const { me } = useSession();
  const person = usePerson();
  const options = useQuery({ queryKey: ["options", person.patient_id], queryFn: () => fetchBookingOptions(person.patient_id) });
  const title = useTitle(t("portal.booking.title"));
  return (
    <Screen back={`/portal/${me.institution_id}`} title={title}>
      <Loaded query={options}>
        {(found) => found.services.length && found.locations.length && !me.read_only
          ? <Form options={found} />
          : <p>{t("portal.booking.unavailable")}</p>}
      </Loaded>
    </Screen>
  );
}

function Form({ options }: { options: BookingOptions }) {
  const { t } = useTranslation();
  const { me } = useSession();
  const person = usePerson();
  const client = useQueryClient();
  const [service, setService] = useState(options.services.length === 1 ? options.services[0].id : 0);
  const [location, setLocation] = useState(options.locations.length === 1 ? options.locations[0].id : 0);
  // Cada página começa onde o servidor parou; voltar refaz o caminho.
  const [pages, setPages] = useState(() => [localTime(new Date(), me.timezone).day]);
  const from = pages[pages.length - 1];
  const turn = (next: string[]) => { setPages(next); setSlot(null); };
  const [who, setWho] = useState(0);
  const [slot, setSlot] = useState<PortalSlots["slots"][number] | null>(null);
  const slots = useQuery({
    queryKey: ["slots", person.patient_id, service, location, from],
    queryFn: () => fetchSlots(person.patient_id, { service_id: service, location_id: location, date_from: from }),
    enabled: Boolean(service && location),
    staleTime: 0,
  });
  const ask = useMutation({
    mutationFn: () => book(person.patient_id, { service_id: service, location_id: location, practitioner_id: slot!.practitioner_id, starts_at: slot!.starts_at }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["appointments"] }),
    onError: () => { setSlot(null); return slots.refetch(); },
  });

  if (ask.data) {
    return (
      <div className="grid justify-items-start gap-4" role="status">
        <h2>{t("portal.booking.sentTitle")}</h2>
        <p>{dayAndTime(ask.data.starts_at, ask.data.timezone)}</p>
        <p>{t("portal.booking.sentBody")}</p>
        <Link className="btn-primary" to={`/portal/${me.institution_id}`}>{t("portal.booking.seeMine")}</Link>
      </div>
    );
  }

  const choice = (legend: string, items: { id: number; label: string }[], value: number, change: (id: number) => void) => (
    <fieldset className="portal-choices">
      <legend>{legend}</legend>
      {items.map((item) => (
        <label key={item.id}>
          <input checked={value === item.id} name={legend} onChange={() => { change(item.id); turn(pages.slice(0, 1)); }} type="radio" />
          {item.label}
        </label>
      ))}
    </fieldset>
  );

  return (
    <form className="grid gap-7" onSubmit={(event) => { event.preventDefault(); if (slot) ask.mutate(); }}>
      {choice(t("portal.booking.service"), options.services.map((item) => ({ id: item.id, label: t("portal.booking.minutes", { name: item.name, count: item.duration_minutes }) })), service, setService)}
      {choice(t("portal.booking.location"), options.locations.map((item) => ({ id: item.id, label: item.name })), location, setLocation)}
      {service && location ? (
        <section className="grid gap-4">
          <h2>{t("portal.booking.when")}</h2>
          <Loaded query={slots}>
            {(found) => {
              const people = new Map(found.slots.map((item) => [item.practitioner_id, item.practitioner_name]));
              const shown = who && people.has(who) ? found.slots.filter((item) => item.practitioner_id === who) : found.slots;
              return (
              <>
                {people.size > 1 ? (
                  <FormField label={t("portal.booking.who")}>
                    <select className="field" onChange={(event) => { setWho(Number(event.target.value)); setSlot(null); }} value={people.has(who) ? who : 0}>
                      <option value={0}>{t("portal.booking.anyone")}</option>
                      {[...people].map(([id, name]) => <option key={id} value={id}>{name}</option>)}
                    </select>
                  </FormField>
                ) : null}
                {shown.length ? <Slots chosen={slot} found={{ ...found, slots: shown }} onChoose={setSlot} /> : <p>{t("portal.booking.noSlots")}</p>}
                <div className="portal-actions">
                  {pages.length > 1 ? <button className="btn-secondary" onClick={() => turn(pages.slice(0, -1))} type="button">{t("portal.booking.earlier")}</button> : null}
                  <button className="btn-secondary" onClick={() => turn([...pages, found.next_from])} type="button">{t("portal.booking.later")}</button>
                </div>
              </>
              );
            }}
          </Loaded>
        </section>
      ) : null}
      <Problem error={ask.error} />
      <div className="grid gap-3">
        <p aria-live="polite">{slot && slots.data ? t("portal.booking.chosen", { when: dayAndTime(slot.starts_at, slots.data.timezone), name: slot.practitioner_name }) : t("portal.booking.choose")}</p>
        <button className="btn-primary" disabled={!slot || ask.isPending} type="submit">{t("portal.booking.submit")}</button>
        <p className="field-hint">{t("portal.booking.noSymptoms")}</p>
      </div>
    </form>
  );
}

function Slots({ found, chosen, onChoose }: { found: PortalSlots; chosen: PortalSlots["slots"][number] | null; onChoose: (slot: PortalSlots["slots"][number]) => void }) {
  const { t } = useTranslation();
  const days = new Map<string, PortalSlots["slots"]>();
  for (const slot of found.slots) {
    const day = localTime(slot.starts_at, found.timezone).day;
    days.set(day, [...(days.get(day) ?? []), slot]);
  }
  // Um dia aberto por vez: no telefone, catorze dias de horários virariam uma parede de botões.
  return [...days].map(([day, slots], index) => (
    <details key={day} name="day" open={index === 0}>
      <summary>
        <strong>{longDay(slots[0].starts_at, found.timezone)}</strong>
        <span className="portal-meta">{t("portal.booking.free", { count: slots.length })}</span>
      </summary>
      <div className="portal-slots">
        {slots.map((slot) => (
          <button
            aria-pressed={chosen === slot} className="slot-chip" key={`${slot.starts_at}-${slot.practitioner_id}`}
            onClick={() => onChoose(slot)} type="button"
          >
            <span className="tabular-number font-bold">{clock(slot.starts_at, found.timezone)}</span>
            <span>{slot.practitioner_name}</span>
          </button>
        ))}
      </div>
    </details>
  ));
}
