import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Plus, Save, Search, ShieldCheck, UserCog } from "lucide-react";
import type { FormEvent, ReactNode } from "react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";

import EmptyState from "../components/EmptyState";
import FollowUps from "../components/FollowUps";
import Invitations from "../components/Invitations";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import Badge from "../components/ui/Badge";
import Modal from "../components/ui/Modal";
import StatusPanel from "../components/ui/StatusPanel";
import { PROFESSIONAL_TEMPLATES } from "../config/professionalProfiles";
import { currentLocale } from "../i18n";
import { useAuth } from "../context/AuthContext";
import { resetUserMfa } from "../services/account";
import { organizationErrorMessage } from "../services/organization";
import { createUser, fetchUsers, updateUserClinicalProfile, updateUserRole, updateUserStatus } from "../services/api";
import type { Capability, User, UserCreatePayload, UserRole } from "../types/user";
import { formatCapability, formatDateTime, formatRole } from "../utils/formatters";

const roles = Object.keys(PROFESSIONAL_TEMPLATES) as UserRole[];

function initialUser(role: UserRole = "medico"): UserCreatePayload {
  const template = PROFESSIONAL_TEMPLATES[role];
  return {
    name: "",
    email: "",
    password: "",
    role,
    profession: template.profession,
    capabilities: [...template.capabilities],
    is_active: true,
    specialty_code: role === "medico" ? "general_practice" : null,
    specialty_codes: role === "medico" ? ["general_practice"] : [],
    credential_type: null,
    credential_code_demo: null,
    credential_region: null,
    crm_demo: null,
    crm_uf: null,
    rqe_demo: null,
    institutional_policy: {},
    sensitive_data_segments: role === "psicologo" ? ["psychological"] : [],
  };
}

export default function Users() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { can, user: currentUser } = useAuth();
  const [form, setForm] = useState<UserCreatePayload>(() => initialUser());
  const [createOpen, setCreateOpen] = useState(false);
  const [profileUser, setProfileUser] = useState<User | null>(null);
  const [profileCapabilities, setProfileCapabilities] = useState<Capability[]>([]);
  const [specialties, setSpecialties] = useState("");
  const [search, setSearch] = useState("");
  const { data: users = [], isLoading, error, refetch } = useQuery({ queryKey: ["users"], queryFn: fetchUsers });

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["users"] });
    await queryClient.invalidateQueries({ queryKey: ["audit"] });
  };
  const createMutation = useMutation({
    mutationFn: createUser,
    onSuccess: async () => { setCreateOpen(false); setForm(initialUser()); await refresh(); },
  });
  const statusMutation = useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) => updateUserStatus(id, is_active),
    onSuccess: refresh,
  });
  const profileMutation = useMutation({
    mutationFn: async ({ user, capabilities, specialty_codes }: { user: User; capabilities: Capability[]; specialty_codes: string[] }) => updateUserClinicalProfile(user.id, { capabilities, specialty_codes, specialty_code: specialty_codes[0] ?? null }),
    onSuccess: async () => { setProfileUser(null); await refresh(); },
  });
  const roleMutation = useMutation({
    mutationFn: async ({ user, role }: { user: User; role: UserRole }) => {
      await updateUserRole(user.id, role);
      const template = PROFESSIONAL_TEMPLATES[role];
      return updateUserClinicalProfile(user.id, {
        profession: template.profession,
        capabilities: template.capabilities,
        specialty_code: role === "medico" ? "general_practice" : null,
        specialty_codes: role === "medico" ? ["general_practice"] : [],
        sensitive_data_segments: role === "psicologo" ? ["psychological"] : [],
      });
    },
    onSuccess: refresh,
  });

  const mfaMutation = useMutation({ mutationFn: resetUserMfa, onSuccess: refresh });

  const filteredUsers = useMemo(() => {
    const term = search.trim().toLocaleLowerCase(currentLocale());
    return users.filter((user) => !term || `${user.name} ${user.email} ${formatRole(user.role)}`.toLocaleLowerCase(currentLocale()).includes(term));
  }, [search, users]);
  const isMedicalProfile = profileUser?.role === "medico";

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await createMutation.mutateAsync(form);
  }

  function changeFormRole(role: UserRole) {
    const defaults = initialUser(role);
    setForm((value) => ({ ...value, ...defaults, name: value.name, email: value.email, password: value.password, is_active: value.is_active }));
  }

  function openProfile(user: User) {
    setProfileUser(user);
    setProfileCapabilities([...user.capabilities]);
    setSpecialties(user.specialty_codes.join(", "));
    profileMutation.reset();
  }

  function toggleCapability(capability: Capability) {
    setProfileCapabilities((value) => value.includes(capability) ? value.filter((item) => item !== capability) : [...value, capability]);
  }

  async function changeRole(user: User, role: UserRole) {
    if (role === user.role) return;
    const confirmed = window.confirm(t("usersPage.confirmRole", { name: user.name, role: formatRole(role) }));
    if (confirmed) await roleMutation.mutateAsync({ user, role });
  }

  function resetMfa(target: User) {
    if (window.confirm(t("usersPage.confirmMfaReset", { name: target.name }))) mfaMutation.mutate(target.id);
  }

  return (
    <div className="grid gap-6 lg:gap-8">
      <PageHeader title={t("usersPage.title")} description={t("usersPage.description")} actions={<button className="btn-primary" onClick={() => setCreateOpen(true)} type="button"><Plus aria-hidden="true" className="h-4 w-4" />{t("usersPage.new")}</button>} />

      <StatusPanel title={t("usersPage.leastPrivilege")} tone="info">{t("usersPage.leastPrivilegeBody")}</StatusPanel>

      <Invitations />
      {can("access.manage") ? <FollowUps /> : null}

      <section className="surface-card p-4 sm:p-5">
        <label className="grid gap-1.5">
          <span className="label">{t("usersPage.search")}</span>
          <span className="relative max-w-xl"><Search aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" /><input className="field pl-10" onChange={(event) => setSearch(event.target.value)} placeholder={t("usersPage.searchPlaceholder")} type="search" value={search} /></span>
        </label>
      </section>

      {roleMutation.isError ? <p className="field-error" role="alert">{organizationErrorMessage(roleMutation.error)}</p> : null}
      {statusMutation.isError ? <p className="field-error" role="alert">{organizationErrorMessage(statusMutation.error)}</p> : null}
      {isLoading ? <LoadingState label={t("usersPage.loading")} /> : null}
      {error ? <StatusPanel actions={<button className="btn-secondary" onClick={() => void refetch()} type="button">{t("common.tryAgain")}</button>} title={t("usersPage.loadError")} tone="danger" /> : null}
      {!isLoading && !error && filteredUsers.length === 0 ? <EmptyState title={t("usersPage.empty")} /> : null}

      {!isLoading && !error && filteredUsers.length ? (
        <div className="grid grid-cols-1 gap-3">
          {filteredUsers.map((user) => (
            <article className="surface-card p-4 sm:p-5" key={user.id}>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(14rem,1fr)_minmax(14rem,.8fr)_minmax(13rem,.7fr)_auto] lg:items-center">
                <div className="flex items-start gap-3">
                  <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-700"><UserCog aria-hidden="true" className="h-5 w-5" /></span>
                  <div className="min-w-0"><h2 className="truncate font-bold text-ink">{user.name}</h2><p className="truncate text-xs text-slate-500">{user.email}</p><div className="mt-2 flex flex-wrap gap-2"><Badge tone={user.is_active ? "success" : "neutral"}>{user.is_active ? t("status.active") : t("status.inactive")}</Badge><Badge>{t("usersPage.capabilityCount", { count: user.capabilities.length })}</Badge></div></div>
                </div>
                <label className="grid gap-1.5"><span className="label">{t("usersPage.globalRole")}</span><select aria-label={t("usersPage.roleOf", { name: user.name })} className="field" disabled={roleMutation.isPending} onChange={(event) => void changeRole(user, event.target.value as UserRole)} value={user.role}>{roles.map((role) => <option key={role} value={role}>{formatRole(role)}</option>)}</select></label>
                <div><p className="label">{t("usersPage.professionalProfile")}</p><p className="mt-1 text-sm font-bold text-slate-700">{t(`profileDescriptions.${user.role}`)}</p><p className="mt-1 text-xs text-slate-500">{t("usersPage.createdAt", { date: formatDateTime(user.created_at) })}</p></div>
                <div className="flex flex-wrap gap-2 lg:justify-end"><button className="btn-secondary" onClick={() => openProfile(user)} type="button"><KeyRound aria-hidden="true" className="h-4 w-4" />{t("usersPage.capabilities")}</button><button className="btn-secondary" disabled={statusMutation.isPending} onClick={() => statusMutation.mutate({ id: user.id, is_active: !user.is_active })} type="button"><Save aria-hidden="true" className="h-4 w-4" />{user.is_active ? t("usersPage.deactivate") : t("usersPage.activate")}</button>{user.mfa_enabled && user.id !== currentUser?.id ? <button className="btn-secondary" disabled={mfaMutation.isPending} onClick={() => resetMfa(user)} type="button">{t("usersPage.resetMfa")}</button> : null}</div>
              </div>
            </article>
          ))}
        </div>
      ) : null}

      <Modal description={t("usersPage.newDescription")} onClose={() => setCreateOpen(false)} open={createOpen} title={t("usersPage.new")}>
        <form className="grid gap-5" onSubmit={handleCreate}>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label={t("patientForm.name")}><input className="field" onChange={(event) => setForm((value) => ({ ...value, name: event.target.value }))} required value={form.name} /></Field>
            <Field label={t("patientForm.email")}><input className="field" onChange={(event) => setForm((value) => ({ ...value, email: event.target.value }))} required type="email" value={form.email} /></Field>
            <Field label={t("usersPage.initialPassword")}><input className="field" minLength={8} onChange={(event) => setForm((value) => ({ ...value, password: event.target.value }))} required type="password" value={form.password} /></Field>
            <Field label={t("usersPage.globalRole")}><select className="field" onChange={(event) => changeFormRole(event.target.value as UserRole)} value={form.role}>{roles.map((role) => <option key={role} value={role}>{formatRole(role)}</option>)}</select></Field>
            <Field label={t("usersPage.demoCredential")}><input className="field" onChange={(event) => setForm((value) => ({ ...value, credential_code_demo: event.target.value || null }))} placeholder={t("usersPage.credentialPlaceholder")} value={form.credential_code_demo ?? ""} /></Field>
            <Field label={t("usersPage.region")}><input className="field" maxLength={20} onChange={(event) => setForm((value) => ({ ...value, credential_region: event.target.value.toUpperCase() || null }))} value={form.credential_region ?? ""} /></Field>
          </div>
          <div className="subtle-panel p-4"><p className="text-sm font-bold text-ink">{t("usersPage.templateCount", { count: form.capabilities?.length ?? 0 })}</p><p className="mt-1 text-xs leading-5 text-slate-600">{t(`profileDescriptions.${form.role}`)}</p></div>
          {createMutation.isError ? <p className="field-error" role="alert">{organizationErrorMessage(createMutation.error, t("usersPage.createError"))}</p> : null}
          <button className="btn-primary justify-self-end" disabled={createMutation.isPending} type="submit"><Plus aria-hidden="true" className="h-4 w-4" />{createMutation.isPending ? t("usersPage.creating") : t("usersPage.create")}</button>
        </form>
      </Modal>

      <Modal description={t("usersPage.capabilitiesDescription")} onClose={() => setProfileUser(null)} open={Boolean(profileUser)} title={t("usersPage.capabilitiesOf", { name: profileUser?.name ?? t("usersPage.user") })}>
        {profileUser ? (
          <div>
            {[PROFESSIONAL_TEMPLATES[profileUser.role].capabilities, PROFESSIONAL_TEMPLATES[profileUser.role].optional].map((group, index) => group.length ? (
              <fieldset className={index ? "mt-5" : ""} key={index}>
                {index ? <legend className="text-sm font-bold text-ink">{t("usersPage.frontDesk")}</legend> : null}
                {index ? <p className="mb-3 mt-1 text-xs leading-5 text-slate-600">{t("usersPage.frontDeskBody")}</p> : null}
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {group.map((capability) => (
                    <label className="flex min-h-12 items-start gap-3 rounded-xl border border-slate-200 p-3 text-sm" key={capability}><input checked={profileCapabilities.includes(capability)} className="mt-0.5 h-4 w-4 accent-ocean" onChange={() => toggleCapability(capability)} type="checkbox" /><span><span className="block font-bold text-ink">{formatCapability(capability)}</span><span className="mt-0.5 block text-xs text-slate-500">{capability}</span></span></label>
                  ))}
                </div>
              </fieldset>
            ) : null)}
            {isMedicalProfile ? <div className="mt-4"><Field label={t("usersPage.specialties")}><input className="field" onChange={(event) => setSpecialties(event.target.value)} value={specialties} /></Field></div> : null}
            {profileMutation.isError ? <p className="field-error mt-3" role="alert">{organizationErrorMessage(profileMutation.error, t("usersPage.profileError"))}</p> : null}
            <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end"><button className="btn-secondary" onClick={() => setProfileUser(null)} type="button">{t("common.cancel")}</button><button className="btn-primary" disabled={profileMutation.isPending} onClick={() => profileMutation.mutate({ user: profileUser, capabilities: profileCapabilities, specialty_codes: specialties.split(",").map((item) => item.trim()).filter(Boolean) })} type="button"><ShieldCheck aria-hidden="true" className="h-4 w-4" />{t("usersPage.save")}</button></div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="grid gap-1.5"><span className="label">{label}</span>{children}</label>;
}
