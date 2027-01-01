import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../context/AuthContext";
import { approveConnection, fetchConnections, requestConnection, revokeConnection, SCOPES, scopeKey, type Connection } from "../services/connections";
import { codedMessage } from "../services/errors";
import { formatDateTime } from "../utils/formatters";
import CopyLink from "./CopyLink";
import FormField from "./FormField";
import LoadingState from "./LoadingState";
import Badge from "./ui/Badge";
import StatusPanel from "./ui/StatusPanel";
import WebhookPanel from "./WebhookPanel";

const TONES = { waiting: "warning", active: "success", expired: "neutral", revoked: "neutral" } as const;
const EMPTY = { name: "", purpose: "", scopes: [] as string[], days: 90 };

/** `everyone`: quem administra vê e aprova as conexões da organização inteira. */
export default function Connections({ everyone = false }: { everyone?: boolean }) {
  const { t } = useTranslation();
  const { can } = useAuth();
  const client = useQueryClient();
  const list = useQuery({ queryKey: ["connections"], queryFn: fetchConnections });
  const refresh = () => client.invalidateQueries({ queryKey: ["connections"] });
  const [form, setForm] = useState<typeof EMPTY | null>(null);
  const request = useMutation({
    mutationFn: requestConnection,
    onSuccess: async () => { setForm(null); await refresh(); },
  });
  const approve = useMutation({ mutationFn: approveConnection, onSettled: refresh });
  const revoke = useMutation({ mutationFn: revokeConnection, onSettled: refresh });
  const failure = approve.error ?? revoke.error;
  const allowed = Object.keys(SCOPES).filter((scope) => can(SCOPES[scope]));
  const shown = (list.data ?? []).filter((item) => everyone || item.mine);
  const open = (item: Connection) => item.status === "waiting" || item.status === "active";

  return (
    <section aria-labelledby="connections" className="surface-card grid gap-5 p-4 sm:p-5">
      <div>
        <h2 className="text-lg font-bold" id="connections">{t("connections.title")}</h2>
        <p className="mt-1 max-w-[72ch] text-sm text-slate-600">{t(everyone ? "connections.allDescription" : "connections.mineDescription")}</p>
      </div>
      {request.data ? <CopyLink hint={t("connections.tokenHint")} label={t("connections.token")} link={request.data.token} /> : null}
      {list.isPending ? <LoadingState label={t("common.loading")} /> : null}
      {list.isError ? <StatusPanel actions={<button className="btn-secondary" onClick={() => void list.refetch()} type="button">{t("common.tryAgain")}</button>} title={t("connections.loadError")} tone="danger" /> : null}
      {list.data && !shown.length ? <p className="text-sm text-slate-600">{t("connections.empty")}</p> : null}
      {shown.length ? (
        <ul className="grid gap-3">
          {shown.map((item) => (
            <li className="subtle-panel grid gap-2 p-4" key={item.id}>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="font-bold">{item.name}</h3>
                <Badge tone={TONES[item.status]}>{t(`connections.states.${item.status}`)}</Badge>
              </div>
              <p className="text-sm">{item.purpose}</p>
              <ul className="list-disc pl-5 text-sm text-slate-600">{item.scopes.map((scope) => <li key={scope}>{t(`connections.scopes.${scopeKey(scope)}`)}</li>)}</ul>
              <p className="text-sm text-slate-600">
                {t("connections.about", { owner: item.owner, date: formatDateTime(item.expires_at) })}{" "}
                {item.last_used_at ? t("connections.used", { date: formatDateTime(item.last_used_at) }) : t("connections.neverUsed")}
              </p>
              {open(item) ? (
                <div className="flex flex-wrap gap-2">
                  {everyone && item.status === "waiting" ? <button aria-label={t("connections.approveOf", { name: item.name })} className="btn-primary" disabled={approve.isPending} onClick={() => { revoke.reset(); approve.mutate(item.id); }} type="button">{t("connections.approve")}</button> : null}
                  <button aria-label={t("connections.revokeOf", { name: item.name })} className="btn-secondary" disabled={revoke.isPending} onClick={() => { if (window.confirm(t("connections.confirmRevoke", { name: item.name }))) { approve.reset(); revoke.mutate(item.id); } }} type="button">{t("connections.revoke")}</button>
                </div>
              ) : null}
              {everyone && open(item) ? <WebhookPanel connection={item} /> : null}
            </li>
          ))}
        </ul>
      ) : null}
      {failure ? <p className="field-error" role="alert">{codedMessage(failure, "connections.errors")}</p> : null}
      {everyone ? null : form ? (
        <form className="grid gap-4 border-t border-slate-200 pt-5 sm:grid-cols-2" onSubmit={(event: FormEvent) => { event.preventDefault(); request.mutate(form); }}>
          <FormField label={t("connections.name")}><input className="field" maxLength={120} minLength={2} onChange={(event) => setForm({ ...form, name: event.target.value })} required value={form.name} /></FormField>
          <FormField label={t("connections.days")}><input className="field" max={365} min={1} onChange={(event) => setForm({ ...form, days: event.target.valueAsNumber || 0 })} required type="number" value={form.days || ""} /></FormField>
          <div className="sm:col-span-2"><FormField hint={t("connections.purposeHint")} label={t("connections.purpose")}><input className="field" maxLength={240} minLength={5} onChange={(event) => setForm({ ...form, purpose: event.target.value })} required value={form.purpose} /></FormField></div>
          <fieldset className="grid gap-2 sm:col-span-2">
            <legend className="label mb-1">{t("connections.may")}</legend>
            {allowed.map((scope) => (
              <label className="flex min-h-11 items-center gap-3 text-sm" key={scope}>
                <input checked={form.scopes.includes(scope)} className="h-5 w-5" onChange={(event) => setForm({ ...form, scopes: event.target.checked ? [...form.scopes, scope] : form.scopes.filter((item) => item !== scope) })} type="checkbox" />
                {t(`connections.scopes.${scopeKey(scope)}`)}
              </label>
            ))}
          </fieldset>
          {request.isError ? <p className="field-error sm:col-span-2" role="alert">{codedMessage(request.error, "connections.errors")}</p> : null}
          <div className="flex flex-wrap gap-3 sm:col-span-2">
            <button className="btn-primary" disabled={!form.scopes.length || request.isPending} type="submit">{t(request.isPending ? "common.saving" : "connections.send")}</button>
            <button className="btn-secondary" onClick={() => { request.reset(); setForm(null); }} type="button">{t("common.cancel")}</button>
          </div>
        </form>
      ) : allowed.length ? <button className="btn-secondary justify-self-start" onClick={() => { request.reset(); setForm(EMPTY); }} type="button">{t("connections.ask")}</button> : null}
    </section>
  );
}
