import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../../context/AuthContext";
import { lastDay } from "../../portal/when";
import { createPortalPasswordLink, endPortalAccess, fetchPortalAccess, inviteToPortal, portalErrorMessage, portalLink } from "../../services/portalAdmin";
import type { Named } from "../../types/clinic";
import { RELATIONS, SCOPES, type PortalAccess, type Relation, type Scope } from "../../types/portalAdmin";
import { formatDateTime } from "../../utils/formatters";
import { addDays, localTime } from "../../utils/zonedTime";
import CopyLink from "../CopyLink";
import FormField from "../FormField";
import PatientPicker from "../schedule/PatientPicker";

/** Quem entra no portal por um paciente. Não mostra nada do prontuário: é trabalho de recepção. */
export default function Access() {
  const { t } = useTranslation();
  const [patient, setPatient] = useState<Named | null>(null);
  return (
    <div className="grid max-w-3xl gap-6">
      <PatientPicker onChange={setPatient} value={patient} />
      {patient ? <People key={patient.id} patient={patient} /> : <p className="text-sm text-slate-600">{t("portalAdmin.access.choose")}</p>}
    </div>
  );
}

function People({ patient }: { patient: Named }) {
  const { t } = useTranslation();
  const query = useQuery({ queryKey: ["portal", "access", patient.id], queryFn: () => fetchPortalAccess(patient.id) });
  return (
    <>
      <section className="grid gap-3">
        <h2 className="text-lg font-bold">{t("portalAdmin.access.title", { name: patient.name })}</h2>
        {query.isError ? <p className="field-error" role="alert">{portalErrorMessage(query.error)}</p> : null}
        {query.data?.length === 0 ? <p>{t("portalAdmin.access.none")}</p> : null}
        <ul className="divide-y divide-slate-200 border-y border-slate-200 empty:hidden">
          {query.data?.map((item) => <Row item={item} key={`${item.kind}-${item.id}`} />)}
        </ul>
      </section>
      <Invite patient={patient} />
    </>
  );
}

function Row({ item }: { item: PortalAccess }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const client = useQueryClient();
  const organization = user!.organization;
  const end = useMutation({ mutationFn: () => endPortalAccess(item), onSettled: () => client.invalidateQueries({ queryKey: ["portal", "access"] }) });
  const password = useMutation({ mutationFn: () => createPortalPasswordLink(item.id) });
  const question = t(item.kind === "link" ? "portalAdmin.access.confirmEnd" : "portalAdmin.access.confirmCancel", { name: item.name });
  return (
    <li className="grid gap-3 py-4">
      <div className="grid gap-1">
        <p className="font-bold">{item.name}</p>
        <p className="break-all text-sm">{item.email}</p>
        <p className="text-sm text-slate-700">
          {t(`portalAdmin.relations.${item.relation}`)}
          {item.relation === "self" ? null : `: ${item.scopes.map((scope) => t(`portalAdmin.scopes.${scope}`)).join(", ")}`}
        </p>
        {item.basis ? <p className="text-sm text-slate-700">{t("portalAdmin.access.basisGiven", { basis: item.basis })}</p> : null}
        {item.valid_until ? <p className="text-sm text-slate-700">{t("portalAdmin.access.until", { date: lastDay(item.valid_until, organization.timezone) })}</p> : null}
        {item.kind === "invitation" ? <p className="text-sm font-bold">{t("portalAdmin.access.waiting", { date: formatDateTime(item.expires_at!) })}</p> : null}
        {item.blocked ? <p className="text-sm font-bold text-danger">{t("portalAdmin.access.blocked")}</p> : null}
      </div>
      <div className="flex flex-wrap gap-2">
        {item.kind === "link" ? <button className="btn-secondary" disabled={password.isPending} onClick={() => password.mutate()} type="button">{t("portalAdmin.access.passwordLink")}</button> : null}
        <button className="btn-secondary text-danger" disabled={end.isPending} onClick={() => { if (window.confirm(question)) end.mutate(); }} type="button">
          {t(item.kind === "link" ? "portalAdmin.access.end" : "portalAdmin.access.cancelInvite")}
        </button>
      </div>
      {password.data ? <CopyLink hint={t("portalAdmin.access.passwordHint")} label={t("portalAdmin.access.passwordFor", { name: item.name })} link={portalLink(organization.id, "senha", password.data.token)} /> : null}
      {end.error ?? password.error ? <p className="field-error" role="alert">{portalErrorMessage(end.error ?? password.error)}</p> : null}
    </li>
  );
}

const BLANK = { name: "", email: "", relation: "self" as Relation, scopes: [...SCOPES] as Scope[], basis: "", valid_until: "" };

function Invite({ patient }: { patient: Named }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const client = useQueryClient();
  const organization = user!.organization;
  const [form, setForm] = useState({ ...BLANK, name: patient.name });
  const [today] = useState(() => localTime(new Date(), organization.timezone).day);
  const other = form.relation !== "self";
  const invite = useMutation({
    mutationFn: () =>
      inviteToPortal({
        patient_id: patient.id, name: form.name, email: form.email.trim(), relation: form.relation, scopes: other ? form.scopes : [...SCOPES],
        basis: other ? form.basis : null, valid_until: other ? form.valid_until : null,
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["portal", "access"] }),
  });
  const change = (next: Partial<typeof BLANK>) => { invite.reset(); setForm({ ...form, ...next }); };

  return (
    <section className="surface-card grid gap-4 p-4 sm:p-5">
      <h2 className="text-lg font-bold">{t("portalAdmin.invite.title")}</h2>
      {invite.data ? (
        <CopyLink hint={t("portalAdmin.invite.linkHint")} label={t("portalAdmin.invite.link", { name: form.name })} link={portalLink(organization.id, "convite", invite.data.token)} />
      ) : null}
      <form className="grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); invite.mutate(); }}>
        <fieldset className="grid gap-2">
          <legend className="label mb-2">{t("portalAdmin.invite.who")}</legend>
          {RELATIONS.map((relation) => (
            <label className="flex min-h-11 items-center gap-3 text-sm" key={relation}>
              <input checked={form.relation === relation} name="relation" onChange={() => change({ relation, name: relation === "self" ? patient.name : form.name === patient.name ? "" : form.name })} type="radio" />
              {t(`portalAdmin.relations.${relation}`)}
            </label>
          ))}
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField label={t("portalAdmin.invite.name")}><input className="field" maxLength={160} minLength={2} onChange={(event) => change({ name: event.target.value })} required value={form.name} /></FormField>
          <FormField hint={t("portalAdmin.invite.emailHint")} label={t("auth.email")}><input className="field" onChange={(event) => change({ email: event.target.value })} required type="email" value={form.email} /></FormField>
        </div>
        {other ? (
          <>
            <FormField hint={t("portalAdmin.invite.basisHint")} label={t("portalAdmin.invite.basis")}>
              <input className="field" maxLength={300} onChange={(event) => change({ basis: event.target.value })} required value={form.basis} />
            </FormField>
            <FormField hint={t("portalAdmin.invite.untilHint")} label={t("portalAdmin.invite.until")}>
              <input className="field" max={addDays(today, 365)} min={today} onChange={(event) => change({ valid_until: event.target.value })} required type="date" value={form.valid_until} />
            </FormField>
            <fieldset className="grid gap-1">
              <legend className="label mb-1">{t("portalAdmin.invite.scopes")}</legend>
              {SCOPES.map((scope) => (
                <label className="flex min-h-11 items-center gap-3 text-sm" key={scope}>
                  <input checked={form.scopes.includes(scope)} onChange={(event) => change({ scopes: event.target.checked ? [...form.scopes, scope] : form.scopes.filter((item) => item !== scope) })} type="checkbox" />
                  {t(`portalAdmin.scopes.${scope}`)}
                </label>
              ))}
            </fieldset>
          </>
        ) : null}
        {invite.isError ? <p className="field-error" role="alert">{portalErrorMessage(invite.error)}</p> : null}
        <button className="btn-primary justify-self-start" disabled={invite.isPending} type="submit">{t("portalAdmin.invite.submit")}</button>
      </form>
    </section>
  );
}
