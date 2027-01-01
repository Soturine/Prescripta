import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { useAuth } from "../../context/AuthContext";
import { currentLocale } from "../../i18n";
import {
  changeSeries,
  clinicErrorMessage,
  fetchAppointmentEvents,
  finishEncounter,
  rescheduleAppointment,
  startEncounter,
  transitionAppointment,
} from "../../services/clinic";
import {
  REASON_CODES,
  type Appointment,
  type AppointmentAction,
  type AppointmentStatus,
  type ClinicSetup,
  type ReasonCode,
} from "../../types/clinic";
import { formatClock, formatDay, localTime } from "../../utils/zonedTime";
import Modal from "../ui/Modal";
import SlotPicker, { type ChosenSlot } from "./SlotPicker";
import StatusTag from "./StatusTag";

import { useNow } from "./useNow";

const KEEP_ACCESS_DAYS = [30, 90, 180];

const DIRECT_ACTIONS: Partial<Record<AppointmentStatus, AppointmentAction[]>> = {
  requested: ["approve"],
  scheduled: ["confirm", "check_in", "no_show"],
  confirmed: ["check_in", "no_show"],
};
const MOVABLE: AppointmentStatus[] = ["requested", "scheduled", "confirmed"];
const CANCELLABLE: AppointmentStatus[] = [...MOVABLE, "checked_in"];

/** A tela só oferece o que o estado permite; quem decide é o servidor. */
export default function AppointmentDialog({
  appointment,
  setup,
  onChange,
  onClose,
  onSeriesChange,
}: {
  appointment: Appointment;
  setup: ClinicSetup;
  onChange: (appointment: Appointment) => void;
  onClose: () => void;
  onSeriesChange: (summary: string) => void;
}) {
  const { t } = useTranslation();
  const { can, user } = useAuth();
  const queryClient = useQueryClient();
  const locale = currentLocale();
  const zone = appointment.location.timezone;
  const [mode, setMode] = useState<"view" | "reschedule" | "cancel">("view");
  const [reason, setReason] = useState<ReasonCode | "">("");
  const [slot, setSlot] = useState<ChosenSlot | null>(null);
  const [followUp, setFollowUp] = useState("");
  const [keepDays, setKeepDays] = useState("");
  const [rest, setRest] = useState(false);
  const { day } = localTime(appointment.starts_at, zone);
  const now = useNow();
  const isPast = new Date(appointment.starts_at).getTime() <= now;
  const isToday = localTime(now, zone).day === day;

  const events = useQuery({
    queryKey: ["clinic", "events", appointment.id, appointment.version],
    queryFn: () => fetchAppointmentEvents(appointment.id),
  });
  const change = useMutation({
    mutationFn: (run: () => Promise<Appointment>) => run(),
    onSuccess: async (updated) => {
      setMode("view");
      setReason("");
      setSlot(null);
      onChange(updated);
      await queryClient.invalidateQueries({ queryKey: ["clinic"] });
    },
    // Sem esperar a releitura: sem rede, o aviso demoraria o tempo de ela falhar também.
    onError: () => { void queryClient.invalidateQueries({ queryKey: ["clinic"] }); },
  });

  const bulk = useMutation({
    mutationFn: (payload: Parameters<typeof changeSeries>[2]) => changeSeries(appointment, mode === "cancel" ? "cancel" : "move", payload),
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({ queryKey: ["clinic"] });
      onSeriesChange(
        [
          t(mode === "cancel" ? "schedule.series.cancelled" : "schedule.series.moved", { count: result.changed }),
          result.kept.length ? t("schedule.series.kept", { count: result.kept.length }) : "",
        ].join(" ").trim(),
      );
    },
    // Sem esperar a releitura: sem rede, o aviso demoraria o tempo de ela falhar também.
    onError: () => { void queryClient.invalidateQueries({ queryKey: ["clinic"] }); },
  });
  const failure = change.error ?? bulk.error;
  const busy = change.isPending || bulk.isPending;

  /** Outra intenção começa do zero: "esta e as próximas" não pode valer de novo sem ser escolhida. */
  const goBack = () => {
    setMode("view");
    setReason("");
    setSlot(null);
    setRest(false);
    change.reset();
    bulk.reset();
  };

  const manages = can("schedule.manage");
  const conducts = can("encounter.conduct") && user?.id === appointment.practitioner.id;
  const direct = (manages ? DIRECT_ACTIONS[appointment.status] ?? [] : []).filter((action) =>
    action === "check_in" ? isToday : action === "no_show" ? isPast : true,
  );

  return (
    <Modal
      description={t("schedule.detail.when", {
        date: formatDay(day, locale, { dateStyle: "full" }),
        start: formatClock(appointment.starts_at, zone, locale),
        end: formatClock(appointment.ends_at, zone, locale),
        zone,
      })}
      onClose={onClose}
      open
      title={appointment.patient.name}
    >
      <div className="grid gap-5">
        <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-5 gap-y-2 text-sm">
          <dt className="text-slate-600">{t("schedule.status")}</dt>
          <dd><StatusTag status={appointment.status} /></dd>
          <dt className="text-slate-600">{t("schedule.service")}</dt>
          <dd>{appointment.service.name}</dd>
          <dt className="text-slate-600">{t("schedule.practitioner")}</dt>
          <dd>{appointment.practitioner.name}</dd>
          <dt className="text-slate-600">{t("schedule.location")}</dt>
          <dd>{[appointment.location.name, appointment.resource?.name].filter(Boolean).join(", ")}</dd>
          <dt className="text-slate-600">{t("schedule.reminder")}</dt>
          <dd>{t(appointment.reminder_opt_in ? "schedule.reminderOn" : "schedule.reminderOff")}</dd>
          {appointment.series ? (
            <>
              <dt className="text-slate-600">{t("schedule.series.title")}</dt>
              <dd>
                {t("schedule.series.position", { position: appointment.series.position, total: appointment.series.count })}
                {", "}
                {t("schedule.series.every", { count: appointment.series.every_weeks }).toLocaleLowerCase(locale)}
                {appointment.series.detached ? <span className="block text-slate-600">{t("schedule.series.detached")}</span> : null}
              </dd>
            </>
          ) : null}
          {appointment.encounter?.follow_up_days ? (
            <>
              <dt className="text-slate-600">{t("schedule.followUp")}</dt>
              <dd>{t("common.days", { value: appointment.encounter.follow_up_days })}</dd>
            </>
          ) : null}
        </dl>

        {failure ? <p className="field-error" role="alert">{clinicErrorMessage(failure)}</p> : null}
        {mode === "view" ? (
          <div className="flex flex-wrap gap-2">
            {direct.map((action, index) => (
              <button
                className={index === 0 ? "btn-primary" : "btn-secondary"}
                disabled={change.isPending}
                key={action}
                onClick={() => change.mutate(() => transitionAppointment(appointment, action))}
                type="button"
              >
                {t(`schedule.actions.${action}`)}
              </button>
            ))}
            {manages && MOVABLE.includes(appointment.status) ? (
              <button className="btn-secondary" onClick={() => setMode("reschedule")} type="button">
                {t("schedule.actions.reschedule")}
              </button>
            ) : null}
            {manages && CANCELLABLE.includes(appointment.status) ? (
              <button className="btn-secondary" onClick={() => setMode("cancel")} type="button">
                {t("schedule.actions.cancel")}
              </button>
            ) : null}
            {conducts && appointment.status === "checked_in" ? (
              <button
                className="btn-primary"
                disabled={change.isPending}
                onClick={() => change.mutate(() => startEncounter(appointment))}
                type="button"
              >
                {t("schedule.actions.start_encounter")}
              </button>
            ) : null}
          </div>
        ) : null}

        {conducts && appointment.status === "in_progress" && appointment.encounter ? (
          <form
            className="subtle-panel grid gap-3 p-4"
            onSubmit={(event) => {
              event.preventDefault();
              const encounterId = appointment.encounter!.id;
              change.mutate(() => finishEncounter(encounterId, {
                follow_up_days: followUp ? Number(followUp) : null,
                keep_access_days: keepDays ? Number(keepDays) : null,
              }));
            }}
          >
            <p className="text-sm">
              {t("schedule.detail.encounterOpen")}{" "}
              <Link className="font-bold text-ocean underline" to={`/patients/${appointment.patient.id}`}>
                {t("schedule.detail.openChart")}
              </Link>
              {can("record.write") ? (
                <Link className="ml-4 font-bold text-ocean underline" to={`/patients/${appointment.patient.id}/records?encounter=${appointment.encounter.id}`}>
                  {t("schedule.detail.record")}
                </Link>
              ) : null}
            </p>
            <label className="grid gap-1">
              <span className="label">{t("schedule.detail.followUpDays")}</span>
              <input
                className="field max-w-40"
                inputMode="numeric"
                max={730}
                min={1}
                onChange={(event) => setFollowUp(event.target.value)}
                type="number"
                value={followUp}
              />
            </label>
            <label className="grid gap-1">
              <span className="label">{t("schedule.detail.keepAccess")}</span>
              <select className="field max-w-80" onChange={(event) => setKeepDays(event.target.value)} value={keepDays}>
                <option value="">{t("schedule.detail.keepAccessNo")}</option>
                {KEEP_ACCESS_DAYS.map((days) => (
                  <option key={days} value={days}>{t("schedule.detail.keepAccessDays", { days })}</option>
                ))}
              </select>
              <span className="field-hint">{t("schedule.detail.keepAccessHint")}</span>
            </label>
            <button className="btn-primary w-fit" disabled={change.isPending} type="submit">
              {t("schedule.actions.finish_encounter")}
            </button>
          </form>
        ) : null}

        {mode !== "view" ? (
          <form
            className="subtle-panel grid gap-4 p-4"
            onSubmit={(event) => {
              event.preventDefault();
              if (!reason) return;
              change.reset();
              bulk.reset();
              if (rest && appointment.series) {
                if (mode === "cancel") bulk.mutate({ reason_code: reason });
                else if (slot) bulk.mutate({ reason_code: reason, starts_at: slot.startsAt, practitioner_id: slot.practitionerId });
                return;
              }
              if (mode === "cancel") change.mutate(() => transitionAppointment(appointment, "cancel", reason));
              else if (slot) {
                change.mutate(() =>
                  rescheduleAppointment(appointment.id, {
                    starts_at: slot.startsAt,
                    practitioner_id: slot.practitionerId,
                    expected_version: appointment.version,
                    reason_code: reason,
                    fit_in: slot.fitIn,
                  }),
                );
              }
            }}
          >
            {mode === "reschedule" ? (
              <>
                <p className="text-sm">{t("schedule.detail.keepsOldSlot")}</p>
                <SlotPicker
                  initialDay={day}
                  location={appointment.location}
                  onChange={setSlot}
                  practitionerId={appointment.practitioner.id}
                  serviceId={appointment.service.id}
                  setup={setup}
                  value={slot}
                />
              </>
            ) : null}
            {appointment.series && MOVABLE.includes(appointment.status) ? (
              <fieldset>
                <legend className="label mb-1">{t("schedule.series.scope")}</legend>
                <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
                  {[false, true].map((all) => (
                    <label className="flex min-h-9 items-center gap-2" key={String(all)}>
                      <input checked={rest === all} name="series-scope" onChange={() => setRest(all)} type="radio" />
                      {t(all ? "schedule.series.thisAndNext" : "schedule.series.onlyThis")}
                    </label>
                  ))}
                </div>
                {rest ? <p className="field-hint mt-1">{t(mode === "cancel" ? "schedule.series.cancelHint" : "schedule.series.moveHint")}</p> : null}
              </fieldset>
            ) : null}
            <label className="grid gap-1">
              <span className="label">{t("schedule.detail.reason")}</span>
              <select className="field" onChange={(event) => setReason(event.target.value as ReasonCode)} required value={reason}>
                <option value="">{t("schedule.choose")}</option>
                {REASON_CODES.map((code) => <option key={code} value={code}>{t(`schedule.reasons.${code}`)}</option>)}
              </select>
              <span className="field-hint">{t("schedule.detail.reasonHint")}</span>
            </label>
            <div className="flex flex-wrap gap-2">
              <button
                className={mode === "cancel" ? "btn-danger" : "btn-primary"}
                disabled={!reason || (mode === "reschedule" && !slot) || busy}
                type="submit"
              >
                {t(mode === "cancel" ? "schedule.actions.confirmCancel" : "schedule.actions.confirmReschedule")}
              </button>
              <button className="btn-secondary" onClick={goBack} type="button">
                {t("schedule.actions.back")}
              </button>
            </div>
          </form>
        ) : null}

        <section>
          <h3 className="text-sm font-bold">{t("schedule.detail.history")}</h3>
          {events.isError ? <p className="field-error mt-2">{clinicErrorMessage(events.error)}</p> : null}
          <ol className="mt-2 grid gap-2 text-sm">
            {events.data?.map((event) => (
              <li className="grid gap-x-4 sm:grid-cols-[11rem_minmax(0,1fr)]" key={event.id}>
                <time className="tabular-number text-slate-600" dateTime={event.occurred_at}>
                  {new Intl.DateTimeFormat(locale, { dateStyle: "short", timeStyle: "short", timeZone: zone }).format(new Date(event.occurred_at))}
                </time>
                <span>
                  {t(`schedule.events.${event.action}`)}
                  {event.reason_code ? `: ${t(`schedule.reasons.${event.reason_code}`)}` : ""}
                  {typeof event.details.previous_starts_at === "string" ? (
                    <span className="block text-slate-600">
                      {t("schedule.detail.previously", {
                        when: new Intl.DateTimeFormat(locale, { dateStyle: "short", timeStyle: "short", timeZone: zone }).format(new Date(event.details.previous_starts_at)),
                      })}
                    </span>
                  ) : null}
                </span>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </Modal>
  );
}
