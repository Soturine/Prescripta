import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";

import PlatformBilling from "../components/billing/PlatformBilling";
import FormField from "../components/FormField";
import InvitationLink from "../components/InvitationLink";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import PlanUsageMeter from "../components/PlanUsageMeter";
import Badge from "../components/ui/Badge";
import Modal from "../components/ui/Modal";
import StatusPanel from "../components/ui/StatusPanel";
import Tabs from "../components/ui/Tabs";
import { useAuth } from "../context/AuthContext";
import {
  createPlatformOrganization,
  fetchPlans,
  fetchPlatformOrganizations,
  invitePlatformAdmin,
  organizationErrorMessage,
  PLATFORM_PAGE_SIZE,
  updatePlatformPlan,
  updatePlatformStatus,
} from "../services/organization";
import {
  COUNTRIES,
  LIMITS,
  MODULES,
  ORGANIZATION_KINDS,
  type Country,
  type Module,
  type OrganizationKind,
  type OrganizationStatus,
  type Plan,
  type PlanChoice,
  type PlatformOrganization,
} from "../types/organization";

/** Espelha o que o servidor aceita; ele continua sendo quem recusa. */
const NEXT: Record<OrganizationStatus, OrganizationStatus[]> = {
  active: ["suspended", "archived"],
  suspended: ["active", "archived"],
  archived: ["active"],
  deletion_requested: ["active", "suspended"],
  purged: [],
};
const TONES = { active: "success", suspended: "warning", archived: "neutral", deletion_requested: "danger", purged: "neutral" } as const;
const NEW = { id: "", name: "", kind: "multiprofessional" as OrganizationKind, country: "BR" as Country, plan: "clinic", admin_name: "", admin_email: "" };

const TABS = ["organizations", "billing"] as const;

export default function Platform() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "billing" ? "billing" : "organizations";
  const plans = useQuery({ queryKey: ["platform-plans"], queryFn: fetchPlans, staleTime: Infinity });
  return (
    <div className="grid gap-6">
      <PageHeader description={t("platform.description")} title={t("platform.title")} />
      <Tabs label={t("billing.platform.tabsLabel")} onChange={(value) => setParams({ tab: value }, { replace: true })} options={TABS.map((id) => ({ id, label: t(`billing.platform.${id === "billing" ? "tab" : "organizations"}`) }))} value={tab} />
      <div aria-labelledby={`tab-${tab}`} className="min-w-0" role="tabpanel">{tab === "billing" ? <PlatformBilling plans={plans.data ?? []} /> : <Organizations plans={plans.data ?? []} />}</div>
    </div>
  );
}

function Organizations({ plans }: { plans: Plan[] }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [managedId, setManagedId] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["platform-organizations", search, page],
    queryFn: () => fetchPlatformOrganizations(search, page),
    placeholderData: keepPreviousData,
  });
  const refresh = () => client.invalidateQueries({ queryKey: ["platform-organizations"] });
  const pages = Math.max(1, Math.ceil((list.data?.total ?? 0) / PLATFORM_PAGE_SIZE));
  const managed = list.data?.items.find((item) => item.id === managedId);

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <label className="grid min-w-0 max-w-xl flex-1 basis-64 gap-1.5">
          <span className="label">{t("platform.search")}</span>
          <input className="field" maxLength={100} onChange={(event) => { setSearch(event.target.value); setPage(1); }} type="search" value={search} />
        </label>
        <button className="btn-primary" onClick={() => setCreating(true)} type="button"><Plus aria-hidden="true" className="h-4 w-4" />{t("platform.new")}</button>
      </div>
      {list.isPending ? <LoadingState label={t("common.loading")} /> : null}
      {list.isError ? <StatusPanel actions={<button className="btn-secondary" onClick={() => void list.refetch()} type="button">{t("common.tryAgain")}</button>} title={t("platform.loadError")} tone="danger" /> : null}
      {list.data?.items.length === 0 ? <p>{t("platform.empty")}</p> : null}
      <ul className="grid gap-3">
        {list.data?.items.map((item) => (
          <li className="surface-card grid gap-4 p-4 sm:p-5" key={item.id}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <h2 className="font-bold">{item.name}</h2>
                <p className="text-sm text-slate-600">{t("platform.summary", { id: item.id, kind: t(`organization.kinds.${item.kind}`), plan: t(`organization.plans.${item.plan}`) })}</p>
              </div>
              <Badge tone={item.status === "active" && item.access === "read_only" ? "warning" : TONES[item.status]}>{t(item.status === "active" && item.access === "read_only" ? "platform.trialEnded" : `organization.statuses.${item.status}`)}</Badge>
            </div>
            <PlanUsageMeter plan={item} />
            <button aria-label={t("platform.manageOf", { name: item.name })} className="btn-secondary justify-self-start" onClick={() => setManagedId(item.id)} type="button">{t("platform.manage")}</button>
          </li>
        ))}
      </ul>
      {pages > 1 ? (
        <nav aria-label={t("platform.pages")} className="flex items-center gap-3">
          <button className="btn-secondary" disabled={page === 1} onClick={() => setPage(page - 1)} type="button">{t("platform.previous")}</button>
          <span className="tabular-number">{t("platform.pageOf", { page, pages })}</span>
          <button className="btn-secondary" disabled={page >= pages} onClick={() => setPage(page + 1)} type="button">{t("platform.next")}</button>
        </nav>
      ) : null}

      <Modal description={t("platform.newDescription")} onClose={() => setCreating(false)} open={creating} title={t("platform.new")}>
        {creating ? <CreateOrganization onChange={refresh} plans={plans} /> : null}
      </Modal>
      <Modal onClose={() => setManagedId(null)} open={Boolean(managed)} title={managed?.name ?? ""}>
        {managed && plans.length ? <ManageOrganization key={managed.id} onChange={refresh} organization={managed} plans={plans} /> : null}
      </Modal>
    </div>
  );
}

function CreateOrganization({ onChange, plans }: { onChange: () => Promise<void>; plans: Plan[] }) {
  const { t } = useTranslation();
  const [form, setForm] = useState(NEW);
  const create = useMutation({
    mutationFn: () => createPlatformOrganization({ ...form, modules: {}, limits: {}, trial_ends_on: null }),
    onSuccess: onChange,
  });
  if (create.data) {
    const { emailed, invitation, token } = create.data.admin_invitation;
    return <InvitationLink email={invitation.email} emailed={emailed} token={token} />;
  }
  const text = (field: "name" | "admin_name") => ({
    className: "field", maxLength: 160, minLength: 2, required: true, value: form[field],
    onChange: (event: { target: { value: string } }) => setForm({ ...form, [field]: event.target.value }),
  });
  return (
    <form className="grid gap-4 sm:grid-cols-2" onSubmit={(event: FormEvent) => { event.preventDefault(); create.mutate(); }}>
      <FormField label={t("organization.name")}><input {...text("name")} /></FormField>
      <FormField hint={t("platform.idHint")} label={t("platform.id")}><input className="field" maxLength={63} minLength={3} onChange={(event) => setForm({ ...form, id: event.target.value.toLowerCase() })} pattern="[a-z0-9][a-z0-9\-]*[a-z0-9]" required value={form.id} /></FormField>
      <FormField label={t("organization.kind")}>
        <select className="field" onChange={(event) => setForm({ ...form, kind: event.target.value as OrganizationKind })} value={form.kind}>
          {ORGANIZATION_KINDS.map((kind) => <option key={kind} value={kind}>{t(`organization.kinds.${kind}`)}</option>)}
        </select>
      </FormField>
      <FormField hint={t("platform.countryHint")} label={t("organization.country")}>
        <select className="field" onChange={(event) => setForm({ ...form, country: event.target.value as Country })} value={form.country}>
          {COUNTRIES.map((country) => <option key={country} value={country}>{t(`countries.${country}`)}</option>)}
        </select>
      </FormField>
      <PlanSelect onChange={(plan) => setForm({ ...form, plan })} plans={plans} value={form.plan} />
      <FormField label={t("platform.adminName")}><input {...text("admin_name")} /></FormField>
      <FormField label={t("platform.adminEmail")}><input className="field" onChange={(event) => setForm({ ...form, admin_email: event.target.value })} required type="email" value={form.admin_email} /></FormField>
      {create.isError ? <p className="field-error sm:col-span-2" role="alert">{organizationErrorMessage(create.error)}</p> : null}
      <button className="btn-primary justify-self-end sm:col-span-2" disabled={create.isPending} type="submit">{t(create.isPending ? "common.saving" : "platform.create")}</button>
    </form>
  );
}

function PlanSelect({ onChange, plans, value }: { onChange: (plan: string) => void; plans: Plan[]; value: string }) {
  const { t } = useTranslation();
  return (
    <FormField label={t("platform.plan")}>
      <select className="field" onChange={(event) => onChange(event.target.value)} value={value}>
        {plans.map(({ code }) => <option key={code} value={code}>{t(`organization.plans.${code}`)}</option>)}
      </select>
    </FormField>
  );
}

function ManageOrganization({ onChange, organization, plans }: { onChange: () => Promise<void>; organization: PlatformOrganization; plans: Plan[] }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const [choice, setChoice] = useState<PlanChoice>({
    plan: organization.plan,
    modules: organization.module_overrides,
    limits: organization.limit_overrides,
    trial_ends_on: organization.trial_ends_on,
  });
  const [reason, setReason] = useState("");
  const [admin, setAdmin] = useState({ name: "", email: "" });
  const plan = plans.find(({ code }) => code === choice.plan);
  const save = useMutation({ mutationFn: () => updatePlatformPlan(organization.id, choice), onSuccess: onChange });
  const change = useMutation({ mutationFn: (status: OrganizationStatus) => updatePlatformStatus(organization.id, status, reason), onSuccess: async () => { setReason(""); await onChange(); } });
  const invite = useMutation({ mutationFn: () => invitePlatformAdmin(organization.id, admin) });

  function toggle(module: Module, on: boolean) {
    const modules = { ...choice.modules };
    // Igual ao plano não é exceção: some da lista e acompanha o plano se ele mudar.
    if (plan?.modules.includes(module) === on) delete modules[module];
    else modules[module] = on;
    setChoice({ ...choice, modules });
  }
  function limit(name: (typeof LIMITS)[number], value: string) {
    const limits = { ...choice.limits };
    if (value === "") delete limits[name];
    else limits[name] = Number(value);
    setChoice({ ...choice, limits });
  }

  return (
    <div className="grid gap-8">
      <form className="grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); save.mutate(); }}>
        <PlanSelect onChange={(code) => setChoice({ ...choice, plan: code })} plans={plans} value={choice.plan} />
        <fieldset className="grid gap-2 sm:grid-cols-2">
          <legend className="label mb-2">{t("platform.modules")}</legend>
          {MODULES.map((module) => (
            <label className="flex min-h-11 items-center gap-3 rounded-lg border border-slate-200 px-3 text-sm" key={module}>
              <input checked={choice.modules[module] ?? plan?.modules.includes(module) ?? false} className="h-4 w-4 accent-ocean" onChange={(event) => toggle(module, event.target.checked)} type="checkbox" />
              {t(`organization.modules.${module}`)}
            </label>
          ))}
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-2">
          {LIMITS.map((name) => (
            <FormField hint={plan?.limits[name] === undefined ? t("platform.planUnlimited") : t("platform.planLimit", { limit: plan.limits[name] })} key={name} label={t(`organization.limits.${name}`)}>
              <input className="field" min={0} onChange={(event) => limit(name, event.target.value)} type="number" value={choice.limits[name] ?? ""} />
            </FormField>
          ))}
          <FormField hint={t("platform.trialHint")} label={t("platform.trial")}><input className="field" onChange={(event) => setChoice({ ...choice, trial_ends_on: event.target.value || null })} type="date" value={choice.trial_ends_on ?? ""} /></FormField>
        </div>
        <p className="text-sm text-slate-600">{t("platform.reduceNote")}</p>
        {save.isError ? <p className="field-error" role="alert">{organizationErrorMessage(save.error)}</p> : null}
        <div className="flex items-center gap-3">
          <button className="btn-primary" disabled={save.isPending} type="submit">{t(save.isPending ? "common.saving" : "platform.savePlan")}</button>
          <span aria-live="polite" className="text-sm">{save.isSuccess ? t("platform.planSaved") : null}</span>
        </div>
      </form>

      {organization.id === user?.institution_id || organization.status === "purged" ? null : (
        <div className="grid gap-4 border-t border-slate-200 pt-6">
          <h3 className="font-bold">{t("platform.status", { status: t(`organization.statuses.${organization.status}`) })}</h3>
          <p className="text-sm text-slate-600">{t("platform.statusNote")}</p>
          <FormField label={t("organization.reason")}><input className="field" maxLength={300} onChange={(event) => setReason(event.target.value)} value={reason} /></FormField>
          {change.isError ? <p className="field-error" role="alert">{organizationErrorMessage(change.error)}</p> : null}
          <div className="flex flex-wrap gap-2">
            {NEXT[organization.status].map((status) => (
              <button className="btn-secondary" disabled={reason.trim().length < 3 || change.isPending} key={status} onClick={() => change.mutate(status)} type="button">{t(`platform.actions.${status}`)}</button>
            ))}
          </div>
        </div>
      )}

      {organization.access === "full" && !organization.usage.users ? (
        <div className="grid gap-4 border-t border-slate-200 pt-6">
          <h3 className="font-bold">{t("platform.inviteAdmin")}</h3>
          {invite.data ? <InvitationLink email={invite.data.invitation.email} emailed={invite.data.emailed} token={invite.data.token} /> : (
            <form className="grid gap-4 sm:grid-cols-2" onSubmit={(event: FormEvent) => { event.preventDefault(); invite.mutate(); }}>
              <FormField label={t("platform.adminName")}><input className="field" maxLength={160} minLength={2} onChange={(event) => setAdmin({ ...admin, name: event.target.value })} required value={admin.name} /></FormField>
              <FormField label={t("platform.adminEmail")}><input className="field" onChange={(event) => setAdmin({ ...admin, email: event.target.value })} required type="email" value={admin.email} /></FormField>
              {invite.isError ? <p className="field-error sm:col-span-2" role="alert">{organizationErrorMessage(invite.error)}</p> : null}
              <button className="btn-secondary justify-self-start" disabled={invite.isPending} type="submit">{t("invitations.create")}</button>
            </form>
          )}
        </div>
      ) : null}
    </div>
  );
}
