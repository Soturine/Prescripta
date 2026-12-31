import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { changeAppointment, fetchAppointments, saveCalendar } from "./client";
import Screen, { Loaded, Problem } from "./Screen";
import { usePerson, useSession, useTitle } from "./session";
import type { PortalAppointment } from "./types";
import { clock, dayAndTime, longDay, onDay } from "./when";

const OPEN = ["requested", "scheduled", "confirmed", "checked_in", "in_progress"];
const isComing = (item: PortalAppointment) => OPEN.includes(item.status) && !item.is_over;

/** Um horário que passou sem desfecho não continua "esperando" nem "marcado". */
function statusOf(item: PortalAppointment): string {
  if (!item.is_over || !OPEN.includes(item.status)) return item.status;
  return item.status === "requested" ? "unanswered" : "over";
}

export default function Appointments() {
  const { t } = useTranslation();
  const { me } = useSession();
  const person = usePerson();
  const query = useQuery({ queryKey: ["appointments", person.patient_id], queryFn: () => fetchAppointments(person.patient_id) });
  const title = useTitle(t("portal.appointments.title"));
  return (
    <Screen title={title}>
      <Loaded query={query}>
        {(items) => {
          // O servidor manda do mais novo para o mais antigo; o que ainda vem se lê na ordem do calendário.
          const coming = items.filter(isComing).reverse();
          const past = items.filter((item) => !isComing(item));
          const suggested = past.find((item) => item.status === "completed")?.return_suggested_on;
          return (
            <>
              {coming.length ? <Card item={coming[0]} key={coming[0].id} /> : <p>{t("portal.appointments.none")}</p>}
              {suggested && coming.length === 0 ? <p className="portal-note">{t("portal.appointments.returnOn", { date: onDay(suggested) })}</p> : null}
              {me.read_only ? null : <Link className={coming.length ? "btn-secondary" : "btn-primary"} to="marcar">{t("portal.appointments.ask")}</Link>}
              {coming.length > 1 ? (
                <section>
                  <h2>{t("portal.appointments.later")}</h2>
                  {coming.slice(1).map((item) => (
                    <details key={item.id}>
                      <summary>
                        <strong>{dayAndTime(item.starts_at, item.timezone)}</strong>
                        <span className="portal-meta">{t(`portal.appointments.status.${item.status}`)}</span>
                      </summary>
                      <Card item={item} />
                    </details>
                  ))}
                </section>
              ) : null}
              {past.length ? (
                <details className="portal-past">
                  <summary>{t("portal.appointments.past", { count: past.length })}</summary>
                  <ul className="portal-list">
                    {past.map((item) => (
                      <li key={item.id}>
                        <strong>{dayAndTime(item.starts_at, item.timezone)}</strong>
                        <span>{t("portal.appointments.with", { service: item.service_name, name: item.practitioner_name })}</span>
                        <span className="portal-meta">{t(`portal.appointments.status.${statusOf(item)}`)}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              ) : null}
            </>
          );
        }}
      </Loaded>
    </Screen>
  );
}

/** O cartão de retorno que a recepção preenche à mão: dia, hora, com quem e onde, cada um na sua linha. */
function Card({ item }: { item: PortalAppointment }) {
  const { t } = useTranslation();
  const { me } = useSession();
  const client = useQueryClient();
  const [leaving, setLeaving] = useState(false);
  const change = useMutation({
    mutationFn: (action: "confirm" | "cancel") => changeAppointment(item, action),
    onSettled: () => { setLeaving(false); return client.invalidateQueries({ queryKey: ["appointments"] }); },
  });
  const calendar = useMutation({ mutationFn: () => saveCalendar(item.id) });
  const rows = [
    ["day", longDay(item.starts_at, item.timezone)],
    ["time", clock(item.starts_at, item.timezone)],
    ["who", t("portal.appointments.with", { service: item.service_name, name: item.practitioner_name })],
    ["where", item.location_name],
  ];
  const editable = !me.read_only;

  return (
    <article aria-label={dayAndTime(item.starts_at, item.timezone)} className="portal-card" data-status={item.status}>
      <p className="portal-card__status">{t(`portal.appointments.status.${item.status}`)}</p>
      <dl>
        {rows.map(([key, value]) => (
          <div data-row={key} key={key}><dt>{t(`portal.appointments.card.${key}`)}</dt><dd>{value}</dd></div>
        ))}
      </dl>
      {leaving ? (
        <div className="portal-actions" role="group" aria-label={t("portal.appointments.sure")}>
          <p>{t("portal.appointments.sure")}</p>
          <button autoFocus className="btn-secondary" onClick={() => setLeaving(false)} type="button">{t("portal.appointments.keep")}</button>
          <button className="btn-danger" disabled={change.isPending} onClick={() => change.mutate("cancel")} type="button">{t("portal.appointments.cancelNow")}</button>
        </div>
      ) : (
        <div className="portal-actions">
          {editable && item.can_confirm ? <button className="btn-primary" disabled={change.isPending} onClick={() => change.mutate("confirm")} type="button">{t("portal.appointments.confirm")}</button> : null}
          {item.status === "requested" ? null : <button className="btn-secondary" disabled={calendar.isPending} onClick={() => calendar.mutate()} type="button">{t("portal.appointments.calendar")}</button>}
          {editable && item.can_cancel ? <button className="btn-secondary" onClick={() => setLeaving(true)} type="button">{t(item.status === "requested" ? "portal.appointments.withdraw" : "portal.appointments.cancel")}</button> : null}
        </div>
      )}
      {editable && !item.can_cancel && ["scheduled", "confirmed"].includes(item.status) ? (
        <p className="portal-meta">{t("portal.appointments.tooLate", { count: me.cancel_notice_hours })}</p>
      ) : null}
      <Problem error={change.error ?? calendar.error} />
    </article>
  );
}
