import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Share2 } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../../context/AuthContext";
import { fetchAudience, portalErrorMessage, shareOnPortal } from "../../services/portalAdmin";
import type { PortalShare } from "../../types/portalAdmin";
import { localTime } from "../../utils/zonedTime";
import FormField from "../FormField";
import Modal from "../ui/Modal";
import { sharesKey, useShares } from "./release";

type Target = { patientId: number; title: string } & ({ documentId: number; recordId?: never } | { recordId: number; documentId?: never });

/** Um toque nunca libera sozinho: antes, a pessoa vê o que vai aparecer, para quem e até quando. */
export default function ReleaseButton({ patientId, title, documentId, recordId }: Target) {
  const { t } = useTranslation();
  const { allowed, query } = useShares(patientId);
  const [open, setOpen] = useState(false);
  if (!allowed || !query.data) return null;
  const current = query.data.find((share) => (documentId ? share.document_id === documentId : share.record_id === recordId));
  // Um complemento posterior não aparece sozinho: quem liberou decide se a versão nova toma o lugar.
  if (current && !current.newer_addenda) return <p className="self-center text-sm font-bold text-emerald-800">{t("portalAdmin.release.released")}</p>;
  return (
    <>
      <button className="btn-secondary" onClick={() => setOpen(true)} type="button"><Share2 aria-hidden="true" className="h-4 w-4" />{t(current ? "portalAdmin.release.again" : "portalAdmin.release.action")}</button>
      <Modal description={title} onClose={() => setOpen(false)} open={open} title={t("portalAdmin.release.title")}>
        {open ? <Confirm current={current} onDone={() => setOpen(false)} patientId={patientId} target={documentId ? { document_id: documentId } : { record_id: recordId }} /> : null}
      </Modal>
    </>
  );
}

function Confirm({ current, patientId, target, onDone }: { current?: PortalShare; patientId: number; target: { document_id?: number; record_id?: number }; onDone: () => void }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const release = useMutation({
    mutationFn: (options: ReleaseOptions) => shareOnPortal({ patient_id: patientId, ...target, ...options, replaces: current?.id }),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: sharesKey(patientId) }); onDone(); },
  });
  return (
    <div className="grid gap-4">
      <p className="text-sm leading-6">{t(target.record_id ? "portalAdmin.release.recordBody" : "portalAdmin.release.documentBody")}</p>
      <ReleaseForm current={current} error={release.error} onSubmit={release.mutate} patientId={patientId} pending={release.isPending} recordId={target.record_id} />
    </div>
  );
}

export type ReleaseOptions = { with_representatives: boolean; valid_until: string | null };

type ReleaseFormProps = {
  patientId: number;
  recordId?: number;
  current?: PortalShare;
  onSubmit: (options: ReleaseOptions) => void;
  pending: boolean;
  error: unknown;
  children?: ReactNode;
};

export function ReleaseForm({ patientId, recordId, current, onSubmit, pending, error, children }: ReleaseFormProps) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const zone = user!.organization.timezone;
  const [others, setOthers] = useState(current?.with_representatives ?? false);
  // O prazo é gravado como o começo do dia seguinte.
  const [until, setUntil] = useState(() => (current?.valid_until ? localTime(Date.parse(current.valid_until) - 1000, zone).day : ""));
  const [today] = useState(() => localTime(new Date(), zone).day);
  const audience = useQuery({ queryKey: ["portal", "audience", patientId, recordId ?? null], queryFn: () => fetchAudience(patientId, recordId), staleTime: 0 });
  const readers = audience.data ? [...audience.data.patient, ...(others ? audience.data.others : [])] : [];
  return (
    <form className="grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); onSubmit({ with_representatives: others, valid_until: until || null }); }}>
      {children}
      <label className="flex items-start gap-3 text-sm">
        <input checked={others} className="mt-1" onChange={(event) => setOthers(event.target.checked)} type="checkbox" />
        <span>{t("portalAdmin.release.others")}<span className="field-hint block">{t("portalAdmin.release.othersHint")}</span></span>
      </label>
      <FormField hint={t("portalAdmin.release.untilHint")} label={t("portalAdmin.release.until")}>
        <input className="field sm:w-56" min={today} onChange={(event) => setUntil(event.target.value)} type="date" value={until} />
      </FormField>
      {audience.data ? (
        <div aria-live="polite" className="grid gap-1 rounded-lg bg-slate-50 p-3 text-sm">
          <p className="font-bold">{readers.length ? t("portalAdmin.release.readers", { names: readers.join(", ") }) : t("portalAdmin.release.noReaders")}</p>
          {audience.data.withheld_fields.length ? <p className="font-bold">{t("portalAdmin.releases.withheld", { fields: audience.data.withheld_fields.join(", ") })}</p> : null}
          <p>{t("portalAdmin.release.later")}</p>
        </div>
      ) : null}
      {error ?? audience.error ? <p className="field-error" role="alert">{portalErrorMessage(error ?? audience.error)}</p> : null}
      <button className="btn-primary justify-self-start" disabled={pending || !audience.data} type="submit">{t("portalAdmin.release.confirm")}</button>
    </form>
  );
}
