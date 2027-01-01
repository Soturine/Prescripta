import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MailPlus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { PROFESSIONAL_TEMPLATES } from "../config/professionalProfiles";
import { createInvitation, fetchInvitations, organizationErrorMessage, revokeInvitation } from "../services/organization";
import type { Invitation } from "../types/organization";
import type { UserRole } from "../types/user";
import { formatDateTime, formatRole } from "../utils/formatters";
import FormField from "./FormField";
import InvitationLink from "./InvitationLink";
import Modal from "./ui/Modal";

const EMPTY = { name: "", email: "", role: "medico" as UserRole };
const pending = (item: Invitation) =>
  !item.accepted_at && !item.revoked_at && new Date(item.expires_at) > new Date();

export default function Invitations() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const query = useQuery({ queryKey: ["invitations"], queryFn: fetchInvitations });
  const refresh = () => client.invalidateQueries({ queryKey: ["invitations"] });
  const invite = useMutation({
    mutationFn: createInvitation,
    onSuccess: async () => { setForm(EMPTY); await refresh(); },
  });
  const revoke = useMutation({ mutationFn: revokeInvitation, onSettled: refresh });
  const waiting = (query.data ?? []).filter(pending);

  return (
    <section aria-labelledby="invitations-title" className="surface-card grid gap-4 p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold" id="invitations-title">{t("invitations.title")}</h2>
          <p className="mt-1 max-w-[72ch] text-sm text-slate-600">{t("invitations.description")}</p>
        </div>
        <button className="btn-primary" onClick={() => { invite.reset(); setOpen(true); }} type="button"><MailPlus aria-hidden="true" className="h-4 w-4" />{t("invitations.new")}</button>
      </div>
      {query.isError ? <p className="field-error" role="alert">{t("invitations.loadError")}</p> : null}
      {query.isSuccess && !waiting.length ? <p className="text-sm text-slate-600">{t("invitations.empty")}</p> : null}
      {waiting.length ? (
        <ul className="grid divide-y divide-slate-200">
          {waiting.map((item) => (
            <li className="flex flex-wrap items-center justify-between gap-3 py-3" key={item.id}>
              <div className="min-w-0">
                <p className="truncate font-bold">{item.name}</p>
                <p className="break-all text-sm text-slate-600">{item.email}</p>
                <p className="text-sm text-slate-600">{t("invitations.waiting", { role: formatRole(item.role), date: formatDateTime(item.expires_at) })}</p>
                {item.mail ? <p className={item.mail === "dead" ? "text-sm font-bold text-danger" : "text-sm text-slate-600"}>{t(`invitations.mail.${item.mail}`)}</p> : null}
              </div>
              <button aria-label={t("invitations.revokeOf", { name: item.name })} className="btn-secondary" disabled={revoke.isPending} onClick={() => revoke.mutate(item.id)} type="button">{t("invitations.revoke")}</button>
            </li>
          ))}
        </ul>
      ) : null}

      <Modal description={t("invitations.modalDescription")} onClose={() => setOpen(false)} open={open} title={t("invitations.new")}>
        {invite.data ? (
          <div className="grid gap-4">
            <InvitationLink email={invite.data.invitation.email} emailed={invite.data.emailed} token={invite.data.token} />
            <button className="btn-primary justify-self-end" onClick={() => { setOpen(false); invite.reset(); }} type="button">{t("invitations.done")}</button>
          </div>
        ) : (
          <form className="grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); invite.mutate(form); }}>
            <FormField label={t("patientForm.name")}><input className="field" maxLength={160} minLength={2} onChange={(event) => setForm({ ...form, name: event.target.value })} required value={form.name} /></FormField>
            <FormField label={t("patientForm.email")}><input className="field" onChange={(event) => setForm({ ...form, email: event.target.value })} required type="email" value={form.email} /></FormField>
            <FormField hint={t(`profileDescriptions.${form.role}`)} label={t("invitations.role")}>
              <select className="field" onChange={(event) => setForm({ ...form, role: event.target.value as UserRole })} value={form.role}>
                {Object.keys(PROFESSIONAL_TEMPLATES).map((role) => <option key={role} value={role}>{formatRole(role)}</option>)}
              </select>
            </FormField>
            {invite.isError ? <p className="field-error" role="alert">{organizationErrorMessage(invite.error)}</p> : null}
            <button className="btn-primary justify-self-end" disabled={invite.isPending} type="submit">{t(invite.isPending ? "invitations.creating" : "invitations.create")}</button>
          </form>
        )}
      </Modal>
    </section>
  );
}
