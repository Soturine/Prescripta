import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Share2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../../context/AuthContext";
import { portalErrorMessage, shareOnPortal } from "../../services/portalAdmin";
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
  if (current) return <p className="self-center text-sm font-bold text-emerald-800">{t("portalAdmin.release.released")}</p>;
  return (
    <>
      <button className="btn-secondary" onClick={() => setOpen(true)} type="button"><Share2 aria-hidden="true" className="h-4 w-4" />{t("portalAdmin.release.action")}</button>
      <Modal description={title} onClose={() => setOpen(false)} open={open} title={t("portalAdmin.release.title")}>
        {open ? <Confirm onDone={() => setOpen(false)} patientId={patientId} target={documentId ? { document_id: documentId } : { record_id: recordId }} /> : null}
      </Modal>
    </>
  );
}

function Confirm({ patientId, target, onDone }: { patientId: number; target: { document_id?: number; record_id?: number }; onDone: () => void }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const release = useMutation({
    mutationFn: (options: ReleaseOptions) => shareOnPortal({ patient_id: patientId, ...target, ...options }),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: sharesKey(patientId) }); onDone(); },
  });
  return (
    <div className="grid gap-4">
      <p className="text-sm leading-6">{t(target.record_id ? "portalAdmin.release.recordBody" : "portalAdmin.release.documentBody")}</p>
      <ReleaseForm error={release.error} pending={release.isPending} onSubmit={release.mutate} />
    </div>
  );
}

export type ReleaseOptions = { with_representatives: boolean; valid_until: string | null };

export function ReleaseForm({ onSubmit, pending, error, children }: { onSubmit: (options: ReleaseOptions) => void; pending: boolean; error: unknown; children?: React.ReactNode }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const [others, setOthers] = useState(false);
  const [until, setUntil] = useState("");
  const [today] = useState(() => localTime(new Date(), user!.organization.timezone).day);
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
      {error ? <p className="field-error" role="alert">{portalErrorMessage(error)}</p> : null}
      <button className="btn-primary justify-self-start" disabled={pending} type="submit">{t("portalAdmin.release.confirm")}</button>
    </form>
  );
}
