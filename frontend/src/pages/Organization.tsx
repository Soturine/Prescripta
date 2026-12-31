import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import SubscriptionPanel from "../components/billing/SubscriptionPanel";
import Connections from "../components/Connections";
import ForeignCatalogNotice from "../components/ForeignCatalogNotice";
import FormField from "../components/FormField";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import PlanUsageMeter from "../components/PlanUsageMeter";
import Badge from "../components/ui/Badge";
import StatusPanel from "../components/ui/StatusPanel";
import { useAuth } from "../context/AuthContext";
import { SUPPORTED_LOCALES } from "../i18n";
import { cancelDeletion, exportOrganization, fetchPlanUsage, organizationErrorMessage, requestDeletion, updateOrganization } from "../services/organization";
import { COUNTRIES, MODULES, type Country, ORGANIZATION_KINDS, type OrganizationKind } from "../types/organization";
import { formatDateTime } from "../utils/formatters";

const zones = Intl.supportedValuesOf("timeZone");

export default function Organization() {
  const { t } = useTranslation();
  const { can, refresh, user } = useAuth();
  const client = useQueryClient();
  const organization = user!.organization;
  const [form, setForm] = useState({ name: organization.name, kind: organization.kind, country: organization.country, timezone: organization.timezone, locale: organization.locale });
  const plan = useQuery({ queryKey: ["organization-plan"], queryFn: fetchPlanUsage });
  const save = useMutation({ mutationFn: () => updateOrganization(form), onSuccess: refresh });
  const reload = async () => {
    await refresh();
    await client.invalidateQueries({ queryKey: ["organization-plan"] });
  };
  const readOnly = organization.access !== "full";

  return (
    <div className="grid gap-6 lg:gap-8">
      <PageHeader description={t("organization.description")} title={t("organization.title")} />

      <section aria-labelledby="organization-data" className="surface-card grid gap-4 p-4 sm:p-5">
        <h2 className="text-lg font-bold" id="organization-data">{t("organization.data")}</h2>
        <form className="grid gap-4 sm:grid-cols-2" onSubmit={(event: FormEvent) => { event.preventDefault(); save.mutate(); }}>
          <FormField label={t("organization.name")}><input className="field" disabled={readOnly} maxLength={160} minLength={2} onChange={(event) => setForm({ ...form, name: event.target.value })} required value={form.name} /></FormField>
          <FormField label={t("organization.kind")}>
            <select className="field" disabled={readOnly} onChange={(event) => setForm({ ...form, kind: event.target.value as OrganizationKind })} value={form.kind}>
              {ORGANIZATION_KINDS.map((kind) => <option key={kind} value={kind}>{t(`organization.kinds.${kind}`)}</option>)}
            </select>
          </FormField>
          <FormField hint={t("organization.countryHint")} label={t("organization.country")}>
            <select className="field" disabled={readOnly} onChange={(event) => setForm({ ...form, country: event.target.value as Country })} value={form.country}>
              {COUNTRIES.map((country) => <option key={country} value={country}>{t(`countries.${country}`)}</option>)}
            </select>
          </FormField>
          <FormField label={t("organization.timezone")}>
            <select className="field" disabled={readOnly} onChange={(event) => setForm({ ...form, timezone: event.target.value })} value={form.timezone}>
              {[...new Set([form.timezone, ...zones])].map((zone) => <option key={zone}>{zone}</option>)}
            </select>
          </FormField>
          <FormField hint={t("organization.localeHint")} label={t("organization.locale")}>
            <select className="field" disabled={readOnly} onChange={(event) => setForm({ ...form, locale: event.target.value })} value={form.locale}>
              {SUPPORTED_LOCALES.map((locale) => <option key={locale} value={locale}>{t(`locale.${locale}`)}</option>)}
            </select>
          </FormField>
          <ForeignCatalogNotice className="sm:col-span-2" />
          <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
            <button className="btn-primary" disabled={readOnly || save.isPending} type="submit">{t(save.isPending ? "common.saving" : "organization.save")}</button>
            <span aria-live="polite" className="text-sm">{save.isSuccess ? t("organization.saved") : null}</span>
            {save.isError ? <p className="field-error" role="alert">{organizationErrorMessage(save.error)}</p> : null}
          </div>
        </form>
      </section>

      <section aria-labelledby="organization-plan" className="surface-card grid gap-5 p-4 sm:p-5">
        <div>
          <h2 className="text-lg font-bold" id="organization-plan">{t("organization.plan")}</h2>
          <p className="mt-1 max-w-[72ch] text-sm text-slate-600">{t("organization.planDescription")}</p>
        </div>
        {plan.isPending ? <LoadingState label={t("common.loading")} /> : null}
        {plan.isError ? <StatusPanel actions={<button className="btn-secondary" onClick={() => void plan.refetch()} type="button">{t("common.tryAgain")}</button>} title={t("organization.planError")} tone="danger" /> : null}
        {plan.data ? (
          <>
            <p className="font-bold">{t(`organization.plans.${plan.data.plan}`)}</p>
            <PlanUsageMeter plan={plan.data} />
            <ul className="flex flex-wrap gap-2">
              {MODULES.map((module) => {
                const on = plan.data.modules.includes(module);
                return <li key={module}><Badge tone={on ? "success" : "neutral"}>{t(on ? "organization.moduleOn" : "organization.moduleOff", { module: t(`organization.modules.${module}`) })}</Badge></li>;
              })}
            </ul>
          </>
        ) : null}
      </section>

      {can("subscription.manage") && !organization.operates_platform ? <SubscriptionPanel /> : null}

      <Connections everyone />
      {can("organization.export") ? <DataSection onChange={reload} purgeAfter={plan.data?.purge_after ?? null} /> : null}
    </div>
  );
}

function DataSection({ onChange, purgeAfter }: { onChange: () => Promise<void>; purgeAfter: string | null }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [reason, setReason] = useState("");
  const confirmation = () => ({ password, ...(code ? { mfa_code: code } : {}) });
  const clear = () => { setPassword(""); setCode(""); };
  const download = useMutation({ mutationFn: () => exportOrganization(confirmation()), onSettled: clear });
  const remove = useMutation({ mutationFn: () => requestDeletion({ ...confirmation(), reason }), onSuccess: onChange, onSettled: clear });
  const undo = useMutation({ mutationFn: cancelDeletion, onSuccess: onChange });
  const failure = [download, remove, undo].find((item) => item.isError)?.error;
  const asked = user?.organization.status === "deletion_requested";
  const ready = password.length > 0 && (!user?.mfa_enabled || code.length > 0);
  const run = (action: { mutate: () => void }) => { [download, remove, undo].forEach((item) => item.reset()); action.mutate(); };

  return (
    <section aria-labelledby="organization-export" className="surface-card grid gap-5 p-4 sm:p-5">
      <div>
        <h2 className="text-lg font-bold" id="organization-export">{t("organization.export")}</h2>
        <p className="mt-1 max-w-[72ch] text-sm text-slate-600">{t("organization.exportDescription")}</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <FormField hint={t("organization.passwordHint")} label={t("account.currentPassword")}><input autoComplete="current-password" className="field" onChange={(event) => setPassword(event.target.value)} type="password" value={password} /></FormField>
        {user?.mfa_enabled ? <FormField label={t("auth.mfa")}><input autoComplete="one-time-code" className="field" maxLength={24} onChange={(event) => setCode(event.target.value)} value={code} /></FormField> : null}
      </div>
      <button className="btn-secondary justify-self-start" disabled={!ready || download.isPending} onClick={() => run(download)} type="button">{t(download.isPending ? "organization.exporting" : "organization.exportAction")}</button>
      {failure ? <p className="field-error" role="alert">{organizationErrorMessage(failure)}</p> : null}

      {user?.organization.operates_platform ? null : (
        <div className="grid gap-4 border-t border-slate-200 pt-5">
          <div>
            <h3 className="font-bold">{t("organization.deletion")}</h3>
            <p className="mt-1 max-w-[72ch] text-sm text-slate-600">{t("organization.deletionDescription")}</p>
          </div>
          {asked ? (
            <>
              <p className="font-semibold" role="status">{t("organization.deletionAsked", { date: purgeAfter ? formatDateTime(purgeAfter) : "" })}</p>
              <button className="btn-primary justify-self-start" disabled={undo.isPending} onClick={() => run(undo)} type="button">{t("organization.undoDeletion")}</button>
            </>
          ) : (
            <>
              <FormField label={t("organization.reason")}><input className="field" maxLength={300} onChange={(event) => setReason(event.target.value)} value={reason} /></FormField>
              <button
                className="btn-danger justify-self-start"
                disabled={!ready || reason.trim().length < 3 || remove.isPending}
                onClick={() => { if (window.confirm(t("organization.confirmDeletion", { name: user?.organization.name }))) run(remove); }}
                type="button"
              >
                {t("organization.askDeletion")}
              </button>
            </>
          )}
        </div>
      )}
    </section>
  );
}
