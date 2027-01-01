import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LockKeyhole } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";

import FormField from "../components/FormField";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import ReleaseButton from "../components/portal/ReleaseButton";
import RecordFormFields from "../components/records/RecordFormFields";
import RecordReading from "../components/records/RecordReading";
import Badge from "../components/ui/Badge";
import StatusPanel from "../components/ui/StatusPanel";
import { useAuth } from "../context/AuthContext";
import { useUnsavedWork } from "../hooks/useUnsavedWork";
import { refused } from "../services/network";
import { addToRecord, discardRecord, fetchRecord, recordErrorMessage, recordFieldProblems, saveRecord, signRecord } from "../services/records";
import type { Absences, AddendumPayload, Answers, ClinicalRecord } from "../types/record";
import { formatDateTime, translateCode } from "../utils/formatters";
import { contentToSend, formFields } from "../utils/recordForm";

function put<T>(previous: Record<string, T>, key: string, value: T | undefined) {
  const next = { ...previous };
  if (value === undefined) delete next[key];
  else next[key] = value;
  return next;
}

export default function RecordPage() {
  const { t } = useTranslation();
  const recordId = Number(useParams().recordId);
  const query = useQuery({ queryKey: ["records", recordId], queryFn: () => fetchRecord(recordId), retry: false, refetchOnWindowFocus: false, refetchOnReconnect: false, gcTime: 0 });
  if (query.isPending) return <LoadingState label={t("common.loading")} />;
  // Uma recarga que falha não pode fechar a tela de quem está escrevendo.
  if (!query.data && !refused(query.error)) return <StatusPanel title={t("records.loadError")} tone="danger">{recordErrorMessage(query.error)}</StatusPanel>;
  if (!query.data) return <StatusPanel title={t("records.notFound")} tone="warning">{t("records.noAccessHint")}</StatusPanel>;
  const record = query.data;
  return (
    <div className="grid gap-6">
      <PageHeader
        actions={
          <>
            <Link className="btn-secondary" to={`/patients/${record.patient_id}/records`}>{t("records.allOfPatient")}</Link>
            {record.status === "signed" && record.record_class === "chart" ? <ReleaseButton patientId={record.patient_id} recordId={record.id} title={record.title} /> : null}
          </>
        }
        description={t(record.status === "signed" ? "records.signedBy" : "records.startedBy", {
          name: record.author_name,
          profession: translateCode("professions", record.author_profession),
          date: formatDateTime(record.signed_at ?? record.created_at),
        })}
        title={record.title}
      />
      <p className="text-lg font-bold text-ink">{t("records.patient", { name: record.patient_name })}</p>
      <div className="flex flex-wrap gap-2">
        <Badge tone={record.status === "signed" ? "success" : "warning"}>{t(`records.status.${record.status}`)}</Badge>
        {record.record_class === "restricted" ? <Badge icon={<LockKeyhole aria-hidden="true" className="h-3.5 w-3.5" />} tone="ai">{t("records.classes.restricted")}</Badge> : null}
        <Badge>{t("records.formVersion", { number: record.template_version })}</Badge>
        {record.retention_years ? <Badge>{t("records.keptFor", { count: record.retention_years })}</Badge> : null}
      </div>
      {record.record_class === "restricted" ? <StatusPanel title={t("records.restrictedTitle")}>{t("records.restrictedBody")}</StatusPanel> : null}
      {record.integrity === "broken" ? <StatusPanel title={t("records.brokenTitle")} tone="critical">{t("records.brokenBody")}</StatusPanel> : null}
      {record.hidden_fields.length ? <StatusPanel title={t("records.hiddenFields", { count: record.hidden_fields.length })} /> : null}
      {record.status === "draft" ? <Draft key={record.id} record={record} /> : <Signed record={record} />}
    </div>
  );
}

const AUTOSAVE_MS = 5_000;

function Draft({ record }: { record: ClinicalRecord }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const navigate = useNavigate();
  const [answers, setAnswers] = useState<Answers>(record.answers);
  const [absences, setAbsences] = useState<Absences>(record.absences);
  const [dirty, setDirty] = useState(false);
  // A versão acompanha o texto desta tela. Se viesse da rede, um texto antigo passaria por atual.
  const version = useRef(record.version);
  const edits = useRef(0);
  const sending = useRef<Promise<ClinicalRecord> | null>(null);

  const store = (updated: ClinicalRecord) => client.setQueryData(["records", record.id], updated);
  const send = async (): Promise<ClinicalRecord> => {
    // Um envio por vez: o segundo parte da versão que o primeiro gravou.
    if (sending.current) await sending.current.catch(() => undefined);
    const sent = edits.current;
    sending.current = saveRecord({ id: record.id, version: version.current }, { ...contentToSend(record.form, answers, absences), document_ids: record.document_ids });
    try {
      const updated = await sending.current;
      version.current = updated.version;
      store(updated);
      if (edits.current === sent) setDirty(false);
      return updated;
    } finally {
      sending.current = null;
    }
  };
  const save = useMutation({ mutationFn: send });
  const sign = useMutation({
    mutationFn: async () => signRecord(await send()),
    onSuccess: async (signed) => {
      store(signed);
      await client.invalidateQueries({ queryKey: ["records", "own"] });
      await client.invalidateQueries({ queryKey: ["records", "patient"] });
    },
  });
  const discard = useMutation({
    mutationFn: () => discardRecord(record.id),
    onSuccess: async () => {
      setDirty(false);
      navigate("/records");
      client.removeQueries({ queryKey: ["records", record.id] });
      await client.invalidateQueries({ queryKey: ["records"] });
    },
  });
  const failure = [save, sign, discard].find((item) => item.isError)?.error;
  const problems = failure ? recordFieldProblems(failure) : {};
  const busy = save.isPending || sign.isPending || discard.isPending;
  const run = (action: { mutate: () => void }) => { [save, sign, discard].forEach((item) => item.reset()); action.mutate(); };
  const touched = () => {
    edits.current += 1;
    setDirty(true);
    if (!save.isPending) save.reset();
  };

  useUnsavedWork(dirty, () => save.mutateAsync());
  const { mutate: autosave } = save;
  useEffect(() => {
    if (!dirty || busy) return;
    const timer = setTimeout(() => autosave(), AUTOSAVE_MS);
    return () => clearTimeout(timer);
  }, [absences, answers, autosave, busy, dirty]);

  return (
    <form className="surface-card grid gap-6 p-4 sm:p-6" noValidate onSubmit={(event: FormEvent) => { event.preventDefault(); run(save); }}>
      <fieldset className="contents" disabled={sign.isPending || discard.isPending}>
        <RecordFormFields
          absences={absences}
          answers={answers}
          form={record.form}
          onAbsence={(key, value) => { setAbsences((previous) => put(previous, key, value)); touched(); }}
          onAnswer={(key, value) => { setAnswers((previous) => put(previous, key, value)); touched(); }}
          problems={problems}
        />
      </fieldset>
      <div className="grid gap-3 border-t border-slate-200 pt-5">
        {failure ? <p className="field-error" role="alert">{recordErrorMessage(failure)}</p> : null}
        <p className="max-w-[72ch] text-sm text-slate-600">{t("records.signHint")}</p>
        <div className="flex flex-wrap items-center gap-3">
          <button className="btn-primary" disabled={busy} onClick={() => { if (window.confirm(t("records.confirmSign"))) run(sign); }} type="button">{t("records.sign")}</button>
          <button className="btn-secondary" disabled={busy} type="submit">{t(save.isPending ? "common.saving" : "records.saveDraft")}</button>
          <button className="btn-secondary text-danger" disabled={busy} onClick={() => { if (window.confirm(t("records.confirmDiscard"))) run(discard); }} type="button">{t("records.discard")}</button>
          <span aria-live="polite" className="text-sm text-slate-600">{save.isPending ? t("common.saving") : dirty ? t("records.unsaved") : save.isSuccess ? t("records.saved") : null}</span>
        </div>
      </div>
    </form>
  );
}

function Signed({ record }: { record: ClinicalRecord }) {
  const { t } = useTranslation();
  const { can } = useAuth();
  return (
    <>
      <RecordReading record={record} />
      {can("record.write") ? <AddendumForm record={record} /> : null}
      <p className="max-w-[72ch] text-sm text-slate-600">{t("records.signatureMeaning")}</p>
    </>
  );
}

function AddendumForm({ record }: { record: ClinicalRecord }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const blank: AddendumPayload = { kind: "addendum", field_key: null, text: "", reason: null };
  const [form, setForm] = useState(blank);
  const add = useMutation({
    mutationFn: () => addToRecord(record.id, form),
    onSuccess: async (updated) => {
      client.setQueryData(["records", record.id], updated);
      setForm(blank);
      await client.invalidateQueries({ queryKey: ["records", "patient"] });
    },
  });
  useUnsavedWork(Boolean(form.text.trim()) && !add.isPending);
  return (
    <details className="surface-card p-4 sm:p-5">
      <summary className="flex min-h-11 cursor-pointer items-center font-bold text-ocean">{t("records.addSomething")}</summary>
      <form className="mt-4 grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); add.mutate(); }}>
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField hint={record.author_is_me ? undefined : t("records.onlyAuthorCorrects")} label={t("records.kind")}>
            <select className="field" onChange={(event) => setForm({ ...form, kind: event.target.value as AddendumPayload["kind"], reason: null })} value={form.kind}>
              <option value="addendum">{t("records.kinds.addendum")}</option>
              {record.author_is_me ? <option value="correction">{t("records.kinds.correction")}</option> : null}
            </select>
          </FormField>
          <FormField label={t("records.aboutField")}>
            <select className="field" onChange={(event) => setForm({ ...form, field_key: event.target.value || null })} value={form.field_key ?? ""}>
              <option value="">{t("records.wholeRecord")}</option>
              {formFields(record.form).map((field) => <option key={field.key} value={field.key}>{field.label}</option>)}
            </select>
          </FormField>
        </div>
        <FormField label={t("records.text")}><textarea className="field" maxLength={20_000} onChange={(event) => setForm({ ...form, text: event.target.value })} required rows={4} value={form.text} /></FormField>
        {form.kind === "correction" ? <FormField label={t("records.reason")}><input className="field" maxLength={300} minLength={3} onChange={(event) => setForm({ ...form, reason: event.target.value })} required value={form.reason ?? ""} /></FormField> : null}
        {add.isError ? <p className="field-error" role="alert">{recordErrorMessage(add.error)}</p> : null}
        <button className="btn-primary justify-self-start" disabled={add.isPending || !form.text.trim()} type="submit">{t("records.add")}</button>
      </form>
    </details>
  );
}
