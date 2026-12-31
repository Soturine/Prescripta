import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { fetchClinicSetup } from "../../services/clinic";
import {
  fetchPortalSettings, fetchPublishedTerms, fetchTermAnswers, offerInPortal, portalErrorMessage, publishTerm, retireTerm, savePortalSettings,
} from "../../services/portalAdmin";
import type { PortalSettings, PublishedTerm, TermPayload } from "../../types/portalAdmin";
import { formatDateTime } from "../../utils/formatters";
import FormField from "../FormField";
import Badge from "../ui/Badge";

export default function Rules() {
  const settings = useQuery({ queryKey: ["portal", "settings"], queryFn: fetchPortalSettings });
  return (
    <div className="grid max-w-3xl gap-8">
      {settings.data ? <SettingsForm current={settings.data} /> : null}
      <Offered />
      <Terms />
    </div>
  );
}

function SettingsForm({ current }: { current: PortalSettings }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [form, setForm] = useState({ hours: String(current.cancel_notice_hours), contact: current.contact ?? "", sender: current.sender_name ?? "" });
  const save = useMutation({
    mutationFn: () => savePortalSettings({ cancel_notice_hours: Number(form.hours), contact: form.contact.trim() || null, sender_name: form.sender.trim() || null }),
    onSuccess: (saved) => client.setQueryData(["portal", "settings"], saved),
  });
  const change = (next: Partial<typeof form>) => { save.reset(); setForm({ ...form, ...next }); };
  return (
    <form className="grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); save.mutate(); }}>
      <h2 className="text-lg font-bold">{t("portalAdmin.rules.title")}</h2>
      <FormField hint={t("portalAdmin.rules.hoursHint")} label={t("portalAdmin.rules.hours")}>
        <input className="field sm:w-40" max={168} min={0} onChange={(event) => change({ hours: event.target.value })} required type="number" value={form.hours} />
      </FormField>
      <FormField hint={t("portalAdmin.rules.contactHint")} label={t("portalAdmin.rules.contact")}>
        <input className="field" maxLength={300} onChange={(event) => change({ contact: event.target.value })} value={form.contact} />
      </FormField>
      <FormField hint={t("portalAdmin.rules.senderHint")} label={t("portalAdmin.rules.sender")}>
        <input className="field" maxLength={60} onChange={(event) => change({ sender: event.target.value })} value={form.sender} />
      </FormField>
      {save.isError ? <p className="field-error" role="alert">{portalErrorMessage(save.error)}</p> : null}
      <div className="flex flex-wrap items-center gap-3">
        <button className="btn-primary" disabled={save.isPending} type="submit">{t("portalAdmin.rules.save")}</button>
        <span aria-live="polite" className="text-sm font-bold text-emerald-800">{save.isSuccess ? t("portalAdmin.rules.saved") : null}</span>
      </div>
    </form>
  );
}

function Offered() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const setup = useQuery({ queryKey: ["clinic", "setup"], queryFn: fetchClinicSetup });
  const change = useMutation({
    mutationFn: ({ id, offered }: { id: number; offered: boolean }) => offerInPortal(id, offered),
    onSettled: () => client.invalidateQueries({ queryKey: ["clinic", "setup"] }),
  });
  return (
    <fieldset className="grid gap-1 border-t border-slate-200 pt-6" disabled={change.isPending}>
      <legend className="float-left text-lg font-bold">{t("portalAdmin.offered.title")}</legend>
      <p className="field-hint clear-both">{t("portalAdmin.offered.hint")}</p>
      {setup.data?.services.length === 0 ? <p>{t("schedule.setup.none")}</p> : null}
      {setup.data?.services.map((service) => (
        <label className="flex min-h-11 items-center gap-3 text-sm" key={service.id}>
          <input checked={service.portal_bookable} onChange={(event) => change.mutate({ id: service.id, offered: event.target.checked })} type="checkbox" />
          {service.name}
        </label>
      ))}
      {change.isError ? <p className="field-error" role="alert">{portalErrorMessage(change.error)}</p> : null}
    </fieldset>
  );
}

const TERMS = ["portal", "terms"];

function Terms() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [editing, setEditing] = useState<PublishedTerm | "new" | null>(null);
  const query = useQuery({ queryKey: TERMS, queryFn: fetchPublishedTerms });
  const retire = useMutation({ mutationFn: retireTerm, onSettled: () => client.invalidateQueries({ queryKey: TERMS }) });
  const current = query.data?.filter((term) => !term.retired_at) ?? [];
  const old = query.data?.filter((term) => term.retired_at) ?? [];
  return (
    <section className="grid gap-4 border-t border-slate-200 pt-6">
      <div>
        <h2 className="text-lg font-bold">{t("portalAdmin.terms.title")}</h2>
        <p className="max-w-[72ch] text-sm leading-6 text-slate-700">{t("portalAdmin.terms.intro")}</p>
      </div>
      {query.data && !current.length ? <p>{t("portalAdmin.terms.none")}</p> : null}
      <ul className="grid gap-3">
        {current.map((term) => (
          <li className="surface-card grid gap-2 p-4" key={term.id}>
            <div className="flex flex-wrap items-center gap-2"><h3 className="font-bold">{term.title}</h3><Badge>{t(`portalAdmin.terms.kinds.${term.kind}`)}</Badge></div>
            <p className="text-sm text-slate-700">{term.purpose}</p>
            <p className="text-sm text-slate-600">
              {t("portal.terms.version", { version: term.version, date: formatDateTime(term.published_at) })}.{" "}
              {t(term.kind === "notice" ? "portalAdmin.terms.readBy" : "portalAdmin.terms.acceptedBy", { accepted: term.accepted, declined: term.declined })}
            </p>
            <details><summary className="flex min-h-11 cursor-pointer items-center text-sm font-bold text-ocean">{t("portalAdmin.terms.see")}</summary><p className="max-w-[75ch] whitespace-pre-wrap text-sm leading-6">{term.body}</p></details>
            {term.accepted + term.declined ? <Answers term={term} /> : null}
            <div className="flex flex-wrap gap-2">
              <button className="btn-secondary" onClick={() => setEditing(term)} type="button">{t("portalAdmin.terms.change")}</button>
              <button className="btn-secondary text-danger" disabled={retire.isPending} onClick={() => { if (window.confirm(t("portalAdmin.terms.confirmRetire", { title: term.title }))) retire.mutate(term.id); }} type="button">{t("portalAdmin.terms.retire")}</button>
            </div>
          </li>
        ))}
      </ul>
      {old.length ? <p className="text-sm text-slate-600">{t("portalAdmin.terms.old", { count: old.length })}</p> : null}
      {query.error ?? retire.error ? <p className="field-error" role="alert">{portalErrorMessage(query.error ?? retire.error)}</p> : null}
      {editing ? (
        <TermForm base={editing === "new" ? null : editing} key={editing === "new" ? "new" : editing.id} onDone={() => setEditing(null)} />
      ) : <button className="btn-secondary justify-self-start" onClick={() => setEditing("new")} type="button">{t("portalAdmin.terms.new")}</button>}
    </section>
  );
}

function Answers({ term }: { term: PublishedTerm }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const query = useQuery({ queryKey: [...TERMS, term.id, "answers"], queryFn: () => fetchTermAnswers(term.id), enabled: open });
  return (
    <div>
      <button aria-expanded={open} className="flex min-h-11 items-center text-sm font-bold text-ocean" onClick={() => setOpen(!open)} type="button">{t("portalAdmin.terms.who")}</button>
      {open && query.error ? <p className="field-error" role="alert">{portalErrorMessage(query.error)}</p> : null}
      {open ? (
        <ul className="divide-y divide-slate-200 border-y border-slate-200 text-sm empty:hidden">
          {query.data?.map((item, index) => (
            <li className="flex flex-wrap justify-between gap-2 py-2" key={index}>
              <span className="font-bold">{item.name}</span>
              <span>{t(`portalAdmin.terms.answers.${term.kind === "notice" ? "read" : item.accepted ? "yes" : "no"}`, { date: formatDateTime(item.created_at) })}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function TermForm({ base, onDone }: { base: PublishedTerm | null; onDone: () => void }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [form, setForm] = useState<TermPayload>({ kind: base?.kind ?? "notice", title: base?.title ?? "", purpose: base?.purpose ?? "", body: base?.body ?? "" });
  const publish = useMutation({
    mutationFn: () => publishTerm({ ...form, replaces: base?.id }),
    onSuccess: (terms) => { client.setQueryData(TERMS, terms); onDone(); },
  });
  return (
    <form className="surface-card grid gap-4 p-4 sm:p-5" onSubmit={(event: FormEvent) => { event.preventDefault(); if (window.confirm(t(`portalAdmin.terms.confirm.${form.kind}`))) publish.mutate(); }}>
      <h3 className="font-bold">{base ? t("portalAdmin.terms.newVersion", { title: base.title }) : t("portalAdmin.terms.new")}</h3>
      {base ? null : (
        <FormField hint={t(`portalAdmin.terms.kindHints.${form.kind}`)} label={t("portalAdmin.terms.kind")}>
          <select className="field" onChange={(event) => setForm({ ...form, kind: event.target.value as TermPayload["kind"] })} value={form.kind}>
            <option value="notice">{t("portalAdmin.terms.kinds.notice")}</option>
            <option value="consent">{t("portalAdmin.terms.kinds.consent")}</option>
          </select>
        </FormField>
      )}
      <FormField label={t("portalAdmin.terms.name")}><input className="field" maxLength={180} minLength={2} onChange={(event) => setForm({ ...form, title: event.target.value })} required value={form.title} /></FormField>
      <FormField hint={t("portalAdmin.terms.purposeHint")} label={t("portalAdmin.terms.purpose")}><input className="field" maxLength={300} minLength={3} onChange={(event) => setForm({ ...form, purpose: event.target.value })} required value={form.purpose} /></FormField>
      <FormField hint={t("portalAdmin.terms.bodyHint")} label={t("portalAdmin.terms.body")}><textarea className="field" maxLength={20_000} minLength={20} onChange={(event) => setForm({ ...form, body: event.target.value })} required rows={8} value={form.body} /></FormField>
      {publish.isError ? <p className="field-error" role="alert">{portalErrorMessage(publish.error)}</p> : null}
      <div className="flex flex-wrap gap-2">
        <button className="btn-primary" disabled={publish.isPending} type="submit">{t("portalAdmin.terms.publish")}</button>
        <button className="btn-secondary" onClick={onDone} type="button">{t("common.cancel")}</button>
      </div>
    </form>
  );
}
