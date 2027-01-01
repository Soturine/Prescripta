import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import EmptyState from "../components/EmptyState";
import FormField from "../components/FormField";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import TemplatePacks from "../components/records/TemplatePacks";
import FormBuilder, { RECORDING_PROFESSIONS } from "../components/records/FormBuilder";
import Badge from "../components/ui/Badge";
import StatusPanel from "../components/ui/StatusPanel";
import { useAuth } from "../context/AuthContext";
import { fetchUsers } from "../services/api";
import {
  changeRetention,
  changeTemplate,
  createFromStarter,
  createTemplate,
  fetchCustody,
  fetchStarters,
  fetchTemplates,
  recordErrorMessage,
  saveTemplateDraft,
  transferCustody,
} from "../services/records";
import type { Custody, RecordForm, RecordTemplate, TemplatePayload } from "../types/record";
import type { Profession } from "../types/user";
import { translateCode } from "../utils/formatters";
import { emptyField, newKey } from "../utils/recordForm";

export default function RecordTemplates() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const [editing, setEditing] = useState<RecordTemplate | "new" | null>(null);
  const templates = useQuery({ queryKey: ["record-templates"], queryFn: fetchTemplates });
  return (
    <div className="grid gap-6 lg:gap-8">
      <PageHeader
        actions={editing ? undefined : <button className="btn-primary" onClick={() => setEditing("new")} type="button">{t("templates.create")}</button>}
        description={t("templates.description")}
        title={t("templates.title")}
      />
      {editing ? (
        <Editor key={editing === "new" ? "new" : editing.id} onClose={() => setEditing(null)} template={editing === "new" ? null : editing} />
      ) : (
        <>
          <section aria-labelledby="templates-own" className="grid gap-3">
            <h2 className="text-lg font-bold" id="templates-own">{t("templates.own")}</h2>
            {templates.isPending ? <LoadingState label={t("common.loading")} /> : null}
            {templates.isError ? <StatusPanel actions={<button className="btn-secondary" onClick={() => void templates.refetch()} type="button">{t("common.tryAgain")}</button>} title={t("templates.loadError")} tone="danger" /> : null}
            {templates.data?.length === 0 ? <EmptyState description={t("templates.emptyHint")} title={t("templates.empty")} /> : null}
            {templates.data?.map((template) => <TemplateRow key={template.id} onEdit={() => setEditing(template)} template={template} />)}
          </section>
          <Starters taken={(templates.data ?? []).map((item) => item.title)} />
          <TemplatePacks templates={templates.data ?? []} />
          {can("organization.manage") ? <CustodySection /> : null}
        </>
      )}
    </div>
  );
}

function TemplateRow({ onEdit, template }: { onEdit: () => void; template: RecordTemplate }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const act = useMutation({ mutationFn: (action: "publish" | "archive" | "restore") => changeTemplate(template.id, action), onSuccess: () => client.invalidateQueries({ queryKey: ["record-templates"] }) });
  return (
    <article className="surface-card grid gap-3 p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-bold">{template.title}</h3>
          <p className="text-sm text-slate-600">{template.profession ? translateCode("professions", template.profession) : t("templates.anyProfession")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {template.record_class === "restricted" ? <Badge tone="ai">{t("records.classes.restricted")}</Badge> : null}
          {template.active ? null : <Badge>{t("templates.archived")}</Badge>}
          {template.published ? <Badge tone="success">{t("templates.publishedVersion", { number: template.published.number })}</Badge> : null}
          {template.draft ? <Badge tone="warning">{t("templates.draftVersion", { number: template.draft.number })}</Badge> : null}
        </div>
      </div>
      {act.isError ? <p className="field-error" role="alert">{recordErrorMessage(act.error)}</p> : null}
      <div className="flex flex-wrap gap-2">
        {template.draft ? <button className="btn-primary" disabled={act.isPending} onClick={() => act.mutate("publish")} type="button">{t("templates.publish")}</button> : null}
        <button className="btn-secondary" onClick={onEdit} type="button">{t("templates.edit")}</button>
        <button className="btn-secondary" disabled={act.isPending} onClick={() => act.mutate(template.active ? "archive" : "restore")} type="button">{t(template.active ? "templates.archive" : "templates.restore")}</button>
      </div>
      <Retention template={template} />
    </article>
  );
}

function Retention({ template }: { template: RecordTemplate }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [years, setYears] = useState(template.retention_years?.toString() ?? "");
  const [basis, setBasis] = useState(template.retention_basis ?? "");
  const save = useMutation({ mutationFn: () => changeRetention(template.id, years ? Number(years) : null, basis || null), onSuccess: () => client.invalidateQueries({ queryKey: ["record-templates"] }) });
  return (
    <details>
      <summary className="flex min-h-11 cursor-pointer items-center text-sm font-bold text-ocean">
        {template.retention_years ? t("records.keptFor", { count: template.retention_years }) : t("templates.noRetention")}
      </summary>
      <form className="mt-2 grid gap-3" onSubmit={(event: FormEvent) => { event.preventDefault(); save.mutate(); }}>
        <p className="max-w-[72ch] text-sm text-slate-600">{t("templates.retentionHint")}</p>
        <div className="grid gap-3 sm:grid-cols-[10rem_minmax(0,1fr)_auto] sm:items-end">
          <FormField label={t("templates.retentionYears")}><input className="field" max={100} min={1} onChange={(event) => setYears(event.target.value)} type="number" value={years} /></FormField>
          <FormField label={t("templates.retentionBasis")}><input className="field" maxLength={200} onChange={(event) => setBasis(event.target.value)} value={basis} /></FormField>
          <button className="btn-secondary" disabled={save.isPending} type="submit">{t("templates.saveRetention")}</button>
        </div>
        {save.isError ? <p className="field-error" role="alert">{recordErrorMessage(save.error)}</p> : null}
      </form>
    </details>
  );
}

function Starters({ taken }: { taken: string[] }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const starters = useQuery({ queryKey: ["record-starters"], queryFn: fetchStarters });
  const use = useMutation({ mutationFn: createFromStarter, onSuccess: () => client.invalidateQueries({ queryKey: ["record-templates"] }) });
  const left = starters.data?.filter((item) => !taken.includes(item.title)) ?? [];
  if (!left.length) return null;
  return (
    <section aria-labelledby="templates-starters" className="grid gap-3">
      <div>
        <h2 className="text-lg font-bold" id="templates-starters">{t("templates.starters")}</h2>
        <p className="mt-1 max-w-[72ch] text-sm text-slate-600">{t("templates.startersHint")}</p>
      </div>
      {use.isError ? <p className="field-error" role="alert">{recordErrorMessage(use.error)}</p> : null}
      <ul className="surface-card divide-y divide-slate-200">
        {left.map((item) => (
          <li className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-5" key={item.key}>
            <span>
              <strong className="block">{item.title}</strong>
              <span className="text-sm text-slate-600">
                {item.profession ? translateCode("professions", item.profession) : t("templates.anyProfession")}
                {", "}
                {t("templates.fieldCount", { count: item.form.sections.reduce((total, section) => total + section.fields.length, 0) })}
              </span>
            </span>
            <button aria-label={t("templates.useStarter", { title: item.title })} className="btn-secondary" disabled={use.isPending} onClick={() => use.mutate(item.key)} type="button">{t("templates.use")}</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Editor({ onClose, template }: { onClose: () => void; template: RecordTemplate | null }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const first = t("templates.newField");
  // Fica com a versão que abriu: se outra pessoa gravar depois, o servidor recusa em vez de apagar.
  const [opened] = useState(template);
  const basis = (opened?.draft ?? opened?.published)?.form_sha256 ?? "";
  const [meta, setMeta] = useState<Omit<TemplatePayload, "form">>({ title: "", profession: null, record_class: "chart", retention_years: null, retention_basis: null });
  const [form, setForm] = useState<RecordForm>(
    template?.draft?.form ?? template?.published?.form ?? { sections: [{ key: "atendimento", title: t("templates.firstSection"), fields: [emptyField(newKey(first, []), first)] }] },
  );
  const save = useMutation({
    mutationFn: () => (opened ? saveTemplateDraft(opened.id, form, basis) : createTemplate({ ...meta, form })),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["record-templates"] });
      onClose();
    },
  });
  return (
    <form className="surface-card grid gap-6 p-4 sm:p-6" onSubmit={(event: FormEvent) => { event.preventDefault(); save.mutate(); }}>
      <div>
        <h2 className="text-lg font-bold">{template ? template.title : t("templates.create")}</h2>
        <p className="mt-1 max-w-[72ch] text-sm text-slate-600">{t("templates.editHint")}</p>
      </div>
      {template ? null : (
        <div className="grid gap-4 sm:grid-cols-3">
          <FormField label={t("templates.name")}><input className="field" maxLength={200} onChange={(event) => setMeta({ ...meta, title: event.target.value })} required value={meta.title} /></FormField>
          <FormField label={t("templates.profession")}>
            <select className="field" onChange={(event) => setMeta({ ...meta, profession: (event.target.value || null) as Profession | null, record_class: "chart" })} value={meta.profession ?? ""}>
              <option value="">{t("templates.anyProfession")}</option>
              {RECORDING_PROFESSIONS.map((item) => <option key={item} value={item}>{translateCode("professions", item)}</option>)}
            </select>
          </FormField>
          {meta.profession === "psychology" ? (
            <FormField hint={t(`templates.classHints.${meta.record_class}`)} label={t("templates.recordClass")}>
              <select className="field" onChange={(event) => setMeta({ ...meta, record_class: event.target.value as TemplatePayload["record_class"] })} value={meta.record_class}>
                <option value="chart">{t("records.classes.chart")}</option>
                <option value="restricted">{t("records.classes.restricted")}</option>
              </select>
            </FormField>
          ) : null}
        </div>
      )}
      <FormBuilder form={form} onChange={setForm} />
      {save.isError ? <p className="field-error" role="alert">{recordErrorMessage(save.error)}</p> : null}
      <div className="flex flex-wrap gap-3">
        <button className="btn-primary" disabled={save.isPending} type="submit">{t("templates.saveDraft")}</button>
        <button className="btn-secondary" onClick={onClose} type="button">{t("common.cancel")}</button>
      </div>
    </form>
  );
}

function CustodySection() {
  const { t } = useTranslation();
  const custody = useQuery({ queryKey: ["record-custody"], queryFn: fetchCustody });
  if (!custody.data?.length) return null;
  return (
    <section aria-labelledby="custody" className="grid gap-3">
      <div>
        <h2 className="text-lg font-bold" id="custody">{t("templates.custody")}</h2>
        <p className="mt-1 max-w-[72ch] text-sm text-slate-600">{t("templates.custodyHint")}</p>
      </div>
      <ul className="surface-card divide-y divide-slate-200">
        {custody.data.map((item) => (
          <li className="grid gap-3 px-4 py-3 sm:px-5" key={item.user_id}>
            <span className="flex flex-wrap items-center gap-3">
              <strong>{item.name}</strong>
              <span className="text-sm text-slate-600">{t("templates.custodyCount", { count: item.records })}</span>
              {item.active ? null : <Badge tone="warning">{t("templates.left")}</Badge>}
            </span>
            {item.active ? null : <Transfer origin={item} />}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Transfer({ origin }: { origin: Custody }) {
  const { t } = useTranslation();
  const { can } = useAuth();
  const client = useQueryClient();
  const [target, setTarget] = useState("");
  const [reason, setReason] = useState("");
  const users = useQuery({ queryKey: ["users"], queryFn: fetchUsers, enabled: can("user.manage") });
  const keepers = users.data?.filter((item) => item.is_active && item.capabilities.includes("record.restricted")) ?? [];
  const move = useMutation({
    mutationFn: () => transferCustody({ from_user_id: origin.user_id, to_user_id: Number(target), reason }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["record-custody"] }),
  });
  if (users.data && !keepers.length) return <p className="text-sm text-slate-600">{t("templates.noKeeper")}</p>;
  return (
    <form className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] sm:items-end" onSubmit={(event: FormEvent) => { event.preventDefault(); move.mutate(); }}>
      <FormField label={t("templates.newKeeper")}>
        <select className="field" onChange={(event) => setTarget(event.target.value)} required value={target}>
          <option value="">{t("templates.choose")}</option>
          {keepers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </FormField>
      <FormField label={t("records.reason")}><input className="field" maxLength={300} minLength={3} onChange={(event) => setReason(event.target.value)} required value={reason} /></FormField>
      <button className="btn-primary" disabled={move.isPending} type="submit">{t("templates.transfer")}</button>
      {move.isError ? <p className="field-error sm:col-span-3" role="alert">{recordErrorMessage(move.error)}</p> : null}
    </form>
  );
}
