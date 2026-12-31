import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../../context/AuthContext";
import { acceptUpload, downloadUpload, fetchReceivedUploads, portalErrorMessage, rejectUpload } from "../../services/portalAdmin";
import type { ReceivedUpload } from "../../types/portalAdmin";
import { formatDateTime } from "../../utils/formatters";
import EmptyState from "../EmptyState";
import FormField from "../FormField";

/** Nada que o paciente manda entra no prontuário sem alguém abrir, conferir e dar nome. */
export default function ReceivedUploads() {
  const { t } = useTranslation();
  const query = useQuery({ queryKey: ["portal", "uploads"], queryFn: fetchReceivedUploads });
  return (
    <div className="grid max-w-3xl gap-4">
      {query.isError ? <p className="field-error" role="alert">{portalErrorMessage(query.error)}</p> : null}
      {query.data?.length === 0 ? <EmptyState description={t("portalAdmin.uploads.noneHint")} title={t("portalAdmin.uploads.none")} /> : null}
      <ul className="grid gap-4">{query.data?.map((item) => <Upload item={item} key={item.id} />)}</ul>
    </div>
  );
}

function Upload({ item }: { item: ReceivedUpload }) {
  const { t } = useTranslation();
  const { can } = useAuth();
  const client = useQueryClient();
  const keeps = can("patient.write");
  const [title, setTitle] = useState(item.title);
  const [reason, setReason] = useState("");
  const done = () => client.invalidateQueries({ queryKey: ["portal", "uploads"] });
  const open = useMutation({ mutationFn: () => downloadUpload(item.id) });
  const accept = useMutation({ mutationFn: () => acceptUpload(item.id, title.trim()), onSuccess: done });
  const reject = useMutation({ mutationFn: () => rejectUpload(item.id, reason.trim()), onSuccess: done });
  const failure = open.error ?? accept.error ?? reject.error;
  const busy = accept.isPending || reject.isPending;
  return (
    <li className="surface-card grid gap-4 p-4 sm:p-5">
      <div>
        <h2 className="font-bold">{item.title}</h2>
        <p className="text-sm text-slate-700">{t("portalAdmin.from", { patient: item.patient_name, sender: item.sent_by, date: formatDateTime(item.created_at) })} {t("portal.uploads.pages", { count: item.pages })}</p>
        {item.note ? <p className="mt-2 max-w-[75ch] whitespace-pre-wrap leading-7">{item.note}</p> : null}
      </div>
      <button className="btn-secondary justify-self-start" disabled={open.isPending} onClick={() => open.mutate()} type="button">{t("portalAdmin.uploads.open")}</button>
      {keeps ? <form className="grid gap-3 border-t border-slate-200 pt-4 sm:grid-cols-[1fr_auto] sm:items-start" onSubmit={(event: FormEvent) => { event.preventDefault(); accept.mutate(); }}>
        <FormField hint={t("portalAdmin.uploads.titleHint")} label={t("portalAdmin.uploads.title")}><input className="field" maxLength={180} minLength={2} onChange={(event) => setTitle(event.target.value)} required value={title} /></FormField>
        <button className="btn-primary sm:mt-5.5" disabled={busy || !open.isSuccess} type="submit">{t("portalAdmin.uploads.accept")}</button>
      </form> : <p className="border-t border-slate-200 pt-4 text-sm">{t("portalAdmin.uploads.cannotKeep")}</p>}
      {open.isSuccess || !keeps ? null : <p className="field-hint">{t("portalAdmin.uploads.openFirst")}</p>}
      <details>
        <summary className="flex min-h-11 cursor-pointer items-center text-sm font-bold text-ocean">{t("portalAdmin.uploads.refuse")}</summary>
        <form className="grid gap-3" onSubmit={(event: FormEvent) => { event.preventDefault(); reject.mutate(); }}>
          <FormField hint={t("portalAdmin.uploads.reasonHint")} label={t("portalAdmin.uploads.reason")}><input className="field" maxLength={300} minLength={3} onChange={(event) => setReason(event.target.value)} required value={reason} /></FormField>
          <button className="btn-secondary justify-self-start" disabled={busy} type="submit">{t("portalAdmin.uploads.reject")}</button>
        </form>
      </details>
      {failure ? <p className="field-error" role="alert">{portalErrorMessage(failure)}</p> : null}
    </li>
  );
}
