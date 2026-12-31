import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { bookAppointment, bookSeries, clinicErrorMessage, createInvite, isConflict, joinWaitlist } from "../../services/clinic";
import type { Appointment, BookingPayload, ClinicLocation, ClinicSetup, Named, SeriesPlan, WaitlistEntry } from "../../types/clinic";
import { publicLink } from "../../utils/publicLink";
import FormField from "../FormField";
import Modal from "../ui/Modal";
import PatientPicker from "./PatientPicker";
import SeriesDates from "./SeriesDates";
import SlotPicker, { type ChosenSlot } from "./SlotPicker";

// Mesmos limites do servidor, que é quem recusa: até 60 datas em até dois anos.
const MAX_DATES = 60;
const MAX_WEEKS = 104;

export default function BookingDialog({
  setup,
  location,
  initialDay,
  waiting,
  onClose,
  onBooked,
}: {
  setup: ClinicSetup;
  location: ClinicLocation;
  initialDay: string;
  waiting?: WaitlistEntry;
  onClose: () => void;
  onBooked: (appointment: Appointment, total: number) => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [patient, setPatient] = useState<Named | null>(waiting?.patient ?? null);
  const [serviceId, setServiceId] = useState(waiting ? String(waiting.service.id) : "");
  const [practitionerId, setPractitionerId] = useState(waiting?.practitioner ? String(waiting.practitioner.id) : "");
  const [resourceId, setResourceId] = useState("");
  const [reminder, setReminder] = useState(false);
  const [slot, setChosen] = useState<ChosenSlot | null>(null);
  const [everyWeeks, setEveryWeeks] = useState(0);
  const [count, setCount] = useState("4");
  const [skipped, setSkipped] = useState<string[]>([]);
  const [ready, setReady] = useState<number | null>(null);
  // Repetir o mesmo pedido (duplo clique, rede caída) usa a mesma chave e não duplica a reserva.
  const attempt = useRef({ signature: "", key: "" });
  const rooms = setup.resources.filter((item) => item.location_id === location.id);

  // Outra data de partida muda todas as outras: o que foi pulado precisa ser decidido de novo.
  function setSlot(next: ChosenSlot | null) {
    setChosen(next);
    setSkipped([]);
  }
  const size = Number(count);
  const repeats = everyWeeks > 0 && slot !== null && !slot.fitIn;
  const sizeFits = Number.isInteger(size) && size >= 2 && size <= MAX_DATES && everyWeeks * (size - 1) <= MAX_WEEKS;

  const booking = useMutation({
    mutationFn: async (payload: BookingPayload | SeriesPlan) => {
      const signature = JSON.stringify(payload);
      if (attempt.current.signature !== signature) attempt.current = { signature, key: crypto.randomUUID() };
      return "count" in payload ? bookSeries(payload, attempt.current.key) : [await bookAppointment(payload, attempt.current.key)];
    },
    onSuccess: async (booked) => {
      await queryClient.invalidateQueries({ queryKey: ["clinic"] });
      onBooked(booked[0], booked.length);
    },
    // Se outra pessoa ocupou a vaga, a lista precisa refletir isso antes da próxima escolha.
    onError: (error) => {
      if (isConflict(error) && !repeats) setSlot(null);
      return queryClient.invalidateQueries({ queryKey: ["clinic", "slots"] });
    },
  });
  const wait = useMutation({
    mutationFn: joinWaitlist,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["clinic", "waitlist"] }),
  });
  const invite = useMutation({ mutationFn: createInvite });

  const request = patient && serviceId
    ? { patient_id: patient.id, service_id: Number(serviceId), location_id: location.id }
    : null;
  const common = request && slot
    ? {
        ...request,
        practitioner_id: slot.practitionerId,
        resource_id: resourceId ? Number(resourceId) : null,
        starts_at: slot.startsAt,
        reminder_opt_in: reminder,
      }
    : null;
  const plan: SeriesPlan | null = common && repeats && sizeFits
    ? { ...common, every_weeks: everyWeeks, count: size, skip_dates: skipped }
    : null;

  return (
    <Modal
      description={t("schedule.booking.description", { location: location.name })}
      onClose={onClose}
      open
      title={t("schedule.booking.title")}
    >
      <form
        className="grid gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          if (!common || !slot) return;
          if (plan) booking.mutate(plan);
          else booking.mutate({ ...common, fit_in: slot.fitIn, waitlist_id: waiting?.id ?? null });
        }}
      >
        <PatientPicker onChange={setPatient} value={patient} />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="grid gap-1">
            <span className="label">{t("schedule.service")}</span>
            <select
              className="field"
              onChange={(event) => {
                setServiceId(event.target.value);
                setSlot(null);
              }}
              required
              value={serviceId}
            >
              <option value="">{t("schedule.choose")}</option>
              {setup.services.map((item) => (
                <option key={item.id} value={item.id}>
                  {t("schedule.serviceOption", { name: item.name, minutes: item.duration_minutes })}
                </option>
              ))}
            </select>
          </label>
          <label className="grid gap-1">
            <span className="label">{t("schedule.practitioner")}</span>
            <select
              className="field"
              onChange={(event) => {
                setPractitionerId(event.target.value);
                setSlot(null);
              }}
              value={practitionerId}
            >
              <option value="">{t("schedule.anyPractitioner")}</option>
              {setup.practitioners.map((item) => (
                <option key={item.id} value={item.id}>{item.name}</option>
              ))}
            </select>
          </label>
        </div>

        {serviceId ? (
          <SlotPicker
            initialDay={initialDay}
            key={`${serviceId}-${practitionerId}`}
            location={location}
            onChange={setSlot}
            practitionerId={practitionerId ? Number(practitionerId) : null}
            serviceId={Number(serviceId)}
            setup={setup}
            value={slot}
          />
        ) : (
          <p className="field-hint">{t("schedule.booking.serviceFirst")}</p>
        )}

        {rooms.length ? (
          <label className="grid gap-1">
            <span className="label">{t("schedule.room")}</span>
            <select className="field" onChange={(event) => setResourceId(event.target.value)} value={resourceId}>
              <option value="">{t("schedule.noRoom")}</option>
              {rooms.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </label>
        ) : null}

        {slot && !slot.fitIn && !waiting ? (
          <div className="grid gap-3">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <FormField label={t("schedule.series.repeat")}>
                <select className="field" onChange={(event) => { setEveryWeeks(Number(event.target.value)); setSkipped([]); }} value={everyWeeks}>
                  <option value={0}>{t("schedule.series.never")}</option>
                  {[1, 2, 3, 4].map((weeks) => <option key={weeks} value={weeks}>{t("schedule.series.every", { count: weeks })}</option>)}
                </select>
              </FormField>
              {repeats ? (
                <FormField error={sizeFits ? undefined : t("schedule.series.countLimit", { max: Math.min(MAX_DATES, Math.floor(MAX_WEEKS / everyWeeks) + 1) })} label={t("schedule.series.count")}>
                  <input className="field" inputMode="numeric" max={MAX_DATES} min={2} onChange={(event) => { setCount(event.target.value); setSkipped([]); }} type="number" value={count} />
                </FormField>
              ) : null}
            </div>
            {plan ? <SeriesDates onReady={setReady} onSkip={setSkipped} plan={plan} /> : null}
          </div>
        ) : null}

        <label className="flex items-start gap-2 text-sm">
          <input checked={reminder} className="mt-1" onChange={(event) => setReminder(event.target.checked)} type="checkbox" />
          <span>
            {t("schedule.booking.reminder")}
            <span className="field-hint block">{t("schedule.booking.reminderHint")}</span>
          </span>
        </label>

        <div aria-live="polite" className="grid gap-2 empty:hidden">
          {[booking, wait, invite].map((mutation, index) =>
            mutation.isError ? <p className="field-error" key={index}>{clinicErrorMessage(mutation.error)}</p> : null,
          )}
          {wait.isSuccess ? <p className="text-sm font-bold">{t("schedule.waitlist.joined")}</p> : null}
          {invite.data ? (
            <label className="grid gap-1">
              <span className="label">{t("schedule.booking.inviteLink")}</span>
              <input
                className="field"
                onFocus={(event) => event.target.select()}
                readOnly
                value={publicLink("/booking", invite.data.token)}
              />
              <span className="field-hint">{t("schedule.booking.inviteHint")}</span>
            </label>
          ) : null}
        </div>

        <div className="flex flex-wrap gap-2">
          <button className="btn-primary" disabled={!common || (repeats && (!plan || !ready)) || booking.isPending} type="submit">
            {booking.isPending ? t("schedule.booking.saving") : plan && ready ? t("schedule.series.submit", { count: ready }) : t("schedule.booking.submit")}
          </button>
          {waiting ? null : (
            <button
              className="btn-secondary"
              disabled={!request || wait.isPending || wait.isSuccess}
              onClick={() =>
                request && wait.mutate({ ...request, practitioner_id: practitionerId ? Number(practitionerId) : null })
              }
              type="button"
            >
              {t("schedule.waitlist.join")}
            </button>
          )}
          {setup.public_booking_enabled ? (
            <button
              className="btn-secondary"
              disabled={!request || !practitionerId || invite.isPending}
              onClick={() => request && invite.mutate({ ...request, practitioner_id: Number(practitionerId) })}
              type="button"
            >
              {t("schedule.booking.invite")}
            </button>
          ) : null}
        </div>
      </form>
    </Modal>
  );
}
