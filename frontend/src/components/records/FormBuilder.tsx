import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { PROFESSIONAL_TEMPLATES } from "../../config/professionalProfiles";
import type { FieldType, FormFieldDefinition, RecordForm } from "../../types/record";
import type { Profession } from "../../types/user";
import { translateCode } from "../../utils/formatters";
import { emptyField, formFields, newKey, optionsFrom, tidyRules } from "../../utils/recordForm";
import FormField from "../FormField";

const TYPES: FieldType[] = ["text", "long_text", "number", "date", "yes_no", "choice", "multi_choice"];
const CHOICES: FieldType[] = ["choice", "multi_choice"];

/** Profissões que registram atendimento, na ordem do cadastro de contas. */
export const RECORDING_PROFESSIONS = [
  ...new Set(Object.values(PROFESSIONAL_TEMPLATES).filter((item) => item.capabilities.includes("record.write")).map((item) => item.profession)),
];

export default function FormBuilder({ form, onChange: write }: { form: RecordForm; onChange: (form: RecordForm) => void }) {
  const { t } = useTranslation();
  const onChange = (next: RecordForm) => write(tidyRules(next));
  const all = formFields(form);
  const setSection = (index: number, change: Partial<RecordForm["sections"][number]>) =>
    onChange({ sections: form.sections.map((section, at) => (at === index ? { ...section, ...change } : section)) });

  return (
    <div className="grid gap-6">
      {form.sections.map((section, sectionIndex) => (
        <fieldset className="grid gap-4 rounded-2xl border border-slate-200 p-4" key={section.key}>
          <legend className="px-2 text-sm font-bold">{t("templates.section", { number: sectionIndex + 1 })}</legend>
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-60 flex-1"><FormField label={t("templates.sectionTitle")}><input className="field" maxLength={200} onChange={(event) => setSection(sectionIndex, { title: event.target.value })} required value={section.title} /></FormField></div>
            {form.sections.length > 1 ? <button className="btn-secondary" onClick={() => onChange({ sections: form.sections.filter((_, at) => at !== sectionIndex) })} type="button">{t("templates.removeSection")}</button> : null}
          </div>
          <ul className="grid gap-2">
            {section.fields.map((field, index) => (
              <FieldEditor
                earlier={all.slice(0, all.indexOf(field))}
                field={field}
                first={index === 0}
                key={field.key}
                last={index === section.fields.length - 1}
                onChange={(next) => setSection(sectionIndex, { fields: section.fields.map((item, at) => (at === index ? next : item)) })}
                onMove={(step) => {
                  const fields = [...section.fields];
                  [fields[index], fields[index + step]] = [fields[index + step], fields[index]];
                  setSection(sectionIndex, { fields });
                }}
                onRemove={section.fields.length > 1 ? () => setSection(sectionIndex, { fields: section.fields.filter((_, at) => at !== index) }) : undefined}
              />
            ))}
          </ul>
          <AddField onAdd={(label) => setSection(sectionIndex, { fields: [...section.fields, emptyField(newKey(label, all.map((field) => field.key)), label)] })} />
        </fieldset>
      ))}
      <button
        className="btn-secondary justify-self-start"
        onClick={() => {
          const title = t("templates.section", { number: form.sections.length + 1 });
          const label = t("templates.newField");
          onChange({ sections: [...form.sections, { key: newKey(title, form.sections.map((item) => item.key)), title, fields: [emptyField(newKey(label, all.map((field) => field.key)), label)] }] });
        }}
        type="button"
      >
        <Plus aria-hidden="true" className="h-4 w-4" />{t("templates.addSection")}
      </button>
    </div>
  );
}

function AddField({ onAdd }: { onAdd: (label: string) => void }) {
  const { t } = useTranslation();
  const [label, setLabel] = useState("");
  const add = () => { if (label.trim()) { onAdd(label.trim()); setLabel(""); } };
  return (
    <div className="flex flex-wrap items-end gap-3">
      <div className="min-w-60 flex-1">
        <FormField label={t("templates.addFieldLabel")}>
          <input className="field" maxLength={200} onChange={(event) => setLabel(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); add(); } }} value={label} />
        </FormField>
      </div>
      <button className="btn-secondary" disabled={!label.trim()} onClick={add} type="button"><Plus aria-hidden="true" className="h-4 w-4" />{t("templates.addField")}</button>
    </div>
  );
}

type FieldEditorProps = {
  earlier: FormFieldDefinition[];
  field: FormFieldDefinition;
  first: boolean;
  last: boolean;
  onChange: (field: FormFieldDefinition) => void;
  onMove: (step: 1 | -1) => void;
  onRemove: (() => void) | undefined;
};

function FieldEditor({ earlier, field, first, last, onChange, onMove, onRemove }: FieldEditorProps) {
  const { t } = useTranslation();
  const [options, setOptions] = useState(field.options.map((option) => option.label).join("\n"));
  const controls = earlier.filter((item) => item.type === "yes_no" || CHOICES.includes(item.type));
  const rule = field.show_if;
  const origin = rule ? controls.find((item) => item.key === rule.field) : undefined;
  const valuesOf = (item: FormFieldDefinition) =>
    item.type === "yes_no" ? [{ value: true, label: t("common.yes") }, { value: false, label: t("common.no") }] : item.options;

  return (
    <li className="relative rounded-xl border border-slate-200">
      <details>
        <summary className="flex min-h-14 cursor-pointer flex-wrap items-center gap-x-3 py-2 pr-40 pl-3">
          <strong className="min-w-0 truncate">{field.label || t("templates.newField")}</strong>
          <span className="text-sm text-slate-600">{t(`templates.types.${field.type}`)}</span>
          {field.required ? <span className="text-sm text-slate-600">{t("templates.required")}</span> : null}
          {field.visible_to.length ? <span className="text-sm text-slate-600">{t("templates.reserved")}</span> : null}
        </summary>
        <div className="grid gap-4 border-t border-slate-200 p-3 sm:grid-cols-2">
          <FormField label={t("templates.fieldLabel")}><input className="field" maxLength={200} onChange={(event) => onChange({ ...field, label: event.target.value })} required value={field.label} /></FormField>
          <FormField label={t("templates.fieldType")}>
            <select
              className="field"
              onChange={(event) => {
                const type = event.target.value as FieldType;
                onChange({ ...field, type, options: CHOICES.includes(type) ? field.options : [], unit: null, minimum: null, maximum: null });
              }}
              value={field.type}
            >
              {TYPES.map((type) => <option key={type} value={type}>{t(`templates.types.${type}`)}</option>)}
            </select>
          </FormField>
          {CHOICES.includes(field.type) ? (
            <div className="sm:col-span-2"><FormField hint={t("templates.optionsHint")} label={t("templates.options")}><textarea className="field" onBlur={() => onChange({ ...field, options: optionsFrom(options, field.options) })} onChange={(event) => setOptions(event.target.value)} required rows={4} value={options} /></FormField></div>
          ) : null}
          {field.type === "number" ? (
            <div className="grid grid-cols-3 gap-3 sm:col-span-2">
              <FormField label={t("templates.unit")}><input className="field" maxLength={20} onChange={(event) => onChange({ ...field, unit: event.target.value || null })} value={field.unit ?? ""} /></FormField>
              <FormField label={t("templates.minimum")}><input className="field" onChange={(event) => onChange({ ...field, minimum: event.target.value === "" ? null : Number(event.target.value) })} step="any" type="number" value={field.minimum ?? ""} /></FormField>
              <FormField label={t("templates.maximum")}><input className="field" onChange={(event) => onChange({ ...field, maximum: event.target.value === "" ? null : Number(event.target.value) })} step="any" type="number" value={field.maximum ?? ""} /></FormField>
            </div>
          ) : null}
          <FormField label={t("templates.help")}><input className="field" maxLength={300} onChange={(event) => onChange({ ...field, help: event.target.value || null })} value={field.help ?? ""} /></FormField>
          <label className="flex min-h-11 items-center gap-2 self-end text-sm font-bold">
            <input checked={field.required} onChange={(event) => onChange({ ...field, required: event.target.checked })} type="checkbox" />
            {t("templates.mustAnswer")}
          </label>
          {controls.length ? (
            <FormField label={t("templates.showWhen")}>
              <select
                className="field"
                onChange={(event) => {
                  const chosen = controls.find((item) => item.key === event.target.value);
                  const [value] = chosen ? valuesOf(chosen) : [];
                  onChange({ ...field, show_if: chosen && value ? { field: chosen.key, is_any_of: [value.value] } : null });
                }}
                value={rule?.field ?? ""}
              >
                <option value="">{t("templates.always")}</option>
                {controls.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
              </select>
            </FormField>
          ) : null}
          {origin && rule ? (
            <fieldset className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <legend className="label mb-1">{t("templates.isAnyOf")}</legend>
              {valuesOf(origin).map((option) => (
                <label className="flex min-h-9 items-center gap-2 text-sm" key={String(option.value)}>
                  <input
                    checked={rule.is_any_of.includes(option.value)}
                    onChange={(event) => {
                      const next = event.target.checked ? [...rule.is_any_of, option.value] : rule.is_any_of.filter((item) => item !== option.value);
                      if (next.length) onChange({ ...field, show_if: { ...rule, is_any_of: next } });
                    }}
                    type="checkbox"
                  />
                  {option.label}
                </label>
              ))}
            </fieldset>
          ) : null}
          <fieldset className="sm:col-span-2">
            <legend className="label mb-1">{t("templates.visibleTo")}</legend>
            <p className="field-hint mb-2">{t("templates.visibleToHint")}</p>
            <div className="flex flex-wrap gap-x-4 gap-y-2">
              {RECORDING_PROFESSIONS.map((profession: Profession) => (
                <label className="flex min-h-9 items-center gap-2 text-sm" key={profession}>
                  <input
                    checked={field.visible_to.includes(profession)}
                    onChange={(event) => onChange({ ...field, visible_to: event.target.checked ? [...field.visible_to, profession] : field.visible_to.filter((item) => item !== profession) })}
                    type="checkbox"
                  />
                  {translateCode("professions", profession)}
                </label>
              ))}
            </div>
          </fieldset>
        </div>
      </details>
      <div className="absolute top-1 right-2 flex gap-1">
        <button aria-label={t("templates.moveUp", { field: field.label })} className="icon-button" disabled={first} onClick={() => onMove(-1)} type="button"><ArrowUp aria-hidden="true" className="h-4 w-4" /></button>
        <button aria-label={t("templates.moveDown", { field: field.label })} className="icon-button" disabled={last} onClick={() => onMove(1)} type="button"><ArrowDown aria-hidden="true" className="h-4 w-4" /></button>
        <button aria-label={t("templates.removeField", { field: field.label })} className="icon-button" disabled={!onRemove} onClick={onRemove} type="button"><Trash2 aria-hidden="true" className="h-4 w-4" /></button>
      </div>
    </li>
  );
}
