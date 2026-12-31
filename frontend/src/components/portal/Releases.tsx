import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type SyntheticEvent } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../../context/AuthContext";
import { lastDay } from "../../portal/when";
import { portalErrorMessage, shareOnPortal, withdrawShare } from "../../services/portalAdmin";
import { formatDateTime } from "../../utils/formatters";
import FormField from "../FormField";
import { sharesKey, useShares } from "./release";
import { ReleaseForm, type ReleaseOptions } from "./ReleaseButton";

/** O que este paciente vê no portal agora, quem alcança e o que ficou de fora. */
export default function Releases({ patientId }: { patientId: number }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const client = useQueryClient();
  const { allowed, query } = useShares(patientId);
  const withdraw = useMutation({ mutationFn: withdrawShare, onSettled: () => client.invalidateQueries({ queryKey: sharesKey(patientId) }) });
  if (!allowed) return null;
  return (
    <section aria-labelledby="portal-releases" className="surface-card grid gap-4 p-5 sm:p-6">
      <div>
        <h2 className="text-xl font-bold" id="portal-releases">{t("portalAdmin.releases.title")}</h2>
        <p className="mt-1 max-w-[68ch] text-sm leading-6 text-slate-600">{t("portalAdmin.releases.hint")}</p>
      </div>
      {query.isError ? <p className="field-error" role="alert">{portalErrorMessage(query.error)}</p> : null}
      {query.data?.length === 0 ? <p className="text-sm">{t("portalAdmin.releases.none")}</p> : null}
      <ul className="divide-y divide-slate-200 border-y border-slate-200 empty:hidden">
        {query.data?.map((share) => (
          <li className="flex flex-wrap items-start justify-between gap-3 py-4" key={share.id}>
            <div className="grid min-w-0 gap-1 text-sm">
              <p className="text-base font-bold">{share.title}</p>
              <p className="text-slate-700">{t("portalAdmin.releases.by", { kind: t(`portalAdmin.releases.kinds.${share.kind}`), name: share.shared_by_name, date: formatDateTime(share.created_at) })}</p>
              <p>{share.viewers.length ? t("portalAdmin.releases.viewers", { names: share.viewers.join(", ") }) : t(share.with_representatives ? "portalAdmin.releases.noViewers" : "portalAdmin.releases.onlyPatient")}</p>
              <p>{share.first_opened_at ? t("portalAdmin.releases.opened", { date: formatDateTime(share.first_opened_at) }) : t("portalAdmin.releases.unopened")}</p>
              {share.valid_until ? <p>{t("portalAdmin.access.until", { date: lastDay(share.valid_until, user!.organization.timezone) })}</p> : null}
              {share.withheld_fields.length ? <p className="font-bold">{t("portalAdmin.releases.withheld", { fields: share.withheld_fields.join(", ") })}</p> : null}
              {share.newer_addenda ? <p className="font-bold text-amber-800">{t("portalAdmin.releases.newer", { count: share.newer_addenda })}</p> : null}
            </div>
            <button className="btn-secondary text-danger" disabled={withdraw.isPending} onClick={() => { if (window.confirm(t("portalAdmin.releases.confirmWithdraw", { title: share.title }))) withdraw.mutate(share.id); }} type="button">{t("portalAdmin.releases.withdraw")}</button>
          </li>
        ))}
      </ul>
      {withdraw.isError ? <p className="field-error" role="alert">{portalErrorMessage(withdraw.error)}</p> : null}
      <Guidance patientId={patientId} />
    </section>
  );
}

function Guidance({ patientId }: { patientId: number }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [form, setForm] = useState({ title: "", text: "" });
  const [round, setRound] = useState(0);
  const [open, setOpen] = useState(false);
  const release = useMutation({
    mutationFn: (options: ReleaseOptions) => shareOnPortal({ patient_id: patientId, title: form.title.trim(), text: form.text.trim(), ...options }),
    onSuccess: () => { setForm({ title: "", text: "" }); setRound(round + 1); return client.invalidateQueries({ queryKey: sharesKey(patientId) }); },
  });
  return (
    <details onToggle={(event: SyntheticEvent<HTMLDetailsElement>) => setOpen(event.currentTarget.open)}>
      <summary className="flex min-h-11 cursor-pointer items-center font-bold text-ocean">{t("portalAdmin.guidance.title")}</summary>
      {open ? <ReleaseForm error={release.error} key={round} onSubmit={release.mutate} patientId={patientId} pending={release.isPending}>
        <p className="max-w-[72ch] text-sm leading-6 text-slate-700">{t("portalAdmin.guidance.hint")}</p>
        <FormField label={t("portalAdmin.guidance.name")}><input className="field" maxLength={180} minLength={2} onChange={(event) => setForm({ ...form, title: event.target.value })} required value={form.title} /></FormField>
        <FormField label={t("portalAdmin.guidance.text")}><textarea className="field" maxLength={10_000} onChange={(event) => setForm({ ...form, text: event.target.value })} required rows={5} value={form.text} /></FormField>
      </ReleaseForm> : null}
    </details>
  );
}
