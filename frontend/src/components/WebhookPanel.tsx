import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { EVENTS, fetchDeliveries, fetchWebhooks, removeWebhook, resumeWebhook, saveWebhook, testWebhook, type Connection, type Delivery, type WebhookEvent } from "../services/connections";
import { codedMessage } from "../services/errors";
import { formatDateTime } from "../utils/formatters";
import CopyLink from "./CopyLink";
import FormField from "./FormField";
import LoadingState from "./LoadingState";
import Badge from "./ui/Badge";
import { nothingToShow } from "../services/network";

const KEY = ["webhooks"];

/** Avisos de uma conexão. Só aparece quando quem opera a instalação liberou algum endereço. */
export default function WebhookPanel({ connection: { id, name, scopes } }: { connection: Connection }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const overview = useQuery({ queryKey: KEY, queryFn: fetchWebhooks });
  const [editing, setEditing] = useState<{ url: string; events: WebhookEvent[] } | null>(null);
  const [watching, setWatching] = useState(false);
  const refresh = () => client.invalidateQueries({ queryKey: KEY });
  const save = useMutation({ mutationFn: (form: { url: string; events: WebhookEvent[] }) => saveWebhook(id, form), onSuccess: () => { setEditing(null); return refresh(); } });
  const act = useMutation({ mutationFn: (run: (id: number) => Promise<unknown>) => run(id), onSettled: refresh });
  if (!overview.data) return null;

  const { hosts, webhooks } = overview.data;
  const webhook = webhooks.find((item) => item.connection_id === id);
  if (!webhook && !hosts.length) return null;
  const possible = (Object.keys(EVENTS) as WebhookEvent[]).filter((event) => scopes.includes(EVENTS[event]));
  if (!webhook && !possible.length) return null;
  const edit = () => { save.reset(); setEditing({ url: webhook?.url ?? "", events: webhook?.events ?? possible }); };
  const failure = save.error ?? act.error;

  return (
    <div className="grid gap-3 border-t border-slate-200 pt-3">
      {save.data?.secret ? <CopyLink hint={t("webhooks.secretHint")} label={t("webhooks.secret")} link={save.data.secret} /> : null}
      {webhook ? (
        <>
          <p className="flex flex-wrap items-center gap-2 text-sm">
            <span className="break-all">{t("webhooks.goesTo", { url: webhook.url })}</span>
            <Badge tone={webhook.paused_at ? "warning" : "success"}>{t(webhook.paused_at ? "webhooks.paused" : "webhooks.on")}</Badge>
          </p>
          {webhook.paused_at ? <p className="text-sm text-slate-600">{t("webhooks.pausedHint", { date: formatDateTime(webhook.paused_at) })}</p> : null}
          <div className="flex flex-wrap gap-2">
            {webhook.paused_at ? <button aria-label={t("webhooks.resumeOf", { name })} className="btn-primary" disabled={act.isPending} onClick={() => act.mutate(resumeWebhook)} type="button">{t("webhooks.resume")}</button> : null}
            <button aria-label={t("webhooks.testOf", { name })} className="btn-secondary" disabled={act.isPending} onClick={() => { setWatching(true); act.mutate(testWebhook); }} type="button">{t("webhooks.test")}</button>
            <button aria-expanded={watching} aria-label={t("webhooks.watchOf", { name })} className="btn-secondary" onClick={() => setWatching(!watching)} type="button">{t("webhooks.watch")}</button>
            {hosts.length ? <button aria-label={t("webhooks.editOf", { name })} className="btn-secondary" onClick={edit} type="button">{t("webhooks.edit")}</button> : null}
            <button aria-label={t("webhooks.removeOf", { name })} className="btn-secondary" disabled={act.isPending} onClick={() => { if (window.confirm(t("webhooks.confirmRemove", { name }))) { save.reset(); setWatching(false); act.mutate(removeWebhook); } }} type="button">{t("webhooks.remove")}</button>
          </div>
          {watching ? <Deliveries id={id} /> : null}
        </>
      ) : editing ? null : <button aria-label={t("webhooks.startOf", { name })} className="btn-secondary justify-self-start" onClick={edit} type="button">{t("webhooks.start")}</button>}
      {editing ? (
        <form className="grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); save.mutate(editing); }}>
          <FormField hint={t("webhooks.addressHint", { hosts: hosts.join(", ") })} label={t("webhooks.address")}>
            <input className="field" maxLength={500} onChange={(event) => setEditing({ ...editing, url: event.target.value })} placeholder={`https://${hosts[0]}/`} required type="url" value={editing.url} />
          </FormField>
          <fieldset className="grid gap-2">
            <legend className="label mb-1">{t("webhooks.tellWhen")}</legend>
            {possible.map((name) => (
              <label className="flex min-h-11 items-center gap-3 text-sm" key={name}>
                <input checked={editing.events.includes(name)} className="h-5 w-5" onChange={(event) => setEditing({ ...editing, events: event.target.checked ? [...editing.events, name] : editing.events.filter((item) => item !== name) })} type="checkbox" />
                {t(`webhooks.events.${eventKey(name)}`)}
              </label>
            ))}
          </fieldset>
          <p className="text-sm text-slate-600">{t("webhooks.noData")}</p>
          <div className="flex flex-wrap gap-3">
            <button className="btn-primary" disabled={!editing.events.length || save.isPending} type="submit">{t(save.isPending ? "common.saving" : "webhooks.save")}</button>
            <button className="btn-secondary" onClick={() => { save.reset(); setEditing(null); }} type="button">{t("common.cancel")}</button>
          </div>
        </form>
      ) : null}
      {failure ? <p className="field-error" role="alert">{codedMessage(failure, "webhooks.errors")}</p> : null}
    </div>
  );
}

const eventKey = (event: string) => event.replace(".", "_");

function Deliveries({ id }: { id: number }) {
  const { t } = useTranslation();
  // A entrega acontece em outro processo: enquanto a lista está aberta, ela é relida.
  const list = useQuery({ queryKey: [...KEY, id], queryFn: () => fetchDeliveries(id), refetchInterval: 15_000 });
  const why = (item: Delivery) => item.problem === "refused" ? t("webhooks.problems.refused", { code: item.response_code }) : item.problem ? t(`webhooks.problems.${item.problem}`) : null;
  if (list.isPending) return <LoadingState label={t("common.loading")} />;
  if (!list.data || nothingToShow(list)) return <p className="field-error" role="alert">{codedMessage(list.error, "webhooks.errors")}</p>;
  if (!list.data.length) return <p className="text-sm text-slate-600">{t("webhooks.none")}</p>;
  return (
    <ul className="grid gap-2">
      {list.data.map((item) => (
        <li className="text-sm" key={item.message_id}>
          <span className="font-semibold">{t(`webhooks.events.${eventKey(item.event)}`)}</span>{" "}
          <span>{t(`webhooks.states.${item.status === "pending" && item.attempts ? "again" : item.status}`, { date: formatDateTime(item.finished_at ?? item.next_attempt_at ?? item.created_at) })}</span>{" "}
          {why(item) ? <span className="text-slate-600">{why(item)}</span> : null}
        </li>
      ))}
    </ul>
  );
}
