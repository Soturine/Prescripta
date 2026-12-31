import { useId } from "react";
import { useTranslation } from "react-i18next";

import type { Absence, Absences, Answer, Answers, FormFieldDefinition, RecordForm } from "../../types/record";
import { isEmpty, shownFields } from "../../utils/recordForm";

const ABSENCES: Absence[] = ["not_asked", "unknown", "declined"];

type Props = {
  form: RecordForm;
  answers: Answers;
  absences: Absences;
  problems: Record<string, string>;
  onAnswer: (key: string, value: Answer | undefined) => void;
  onAbsence: (key: string, value: Absence | undefined) => void;
};

export default function RecordFormFields({ form, answers, absences, problems, onAnswer, onAbsence }: Props) {
  const shown = shownFields(form, answers);
  return (
    <div className="grid gap-8">
      {form.sections.map((section) => {
        const fields = section.fields.filter((field) => shown.has(field.key));
        if (!fields.length) return null;
        return (
          <section aria-labelledby={`section-${section.key}`} className="grid gap-5" key={section.key}>
            <h2 className="border-b border-slate-200 pb-2 text-lg font-bold" id={`section-${section.key}`}>{section.title}</h2>
            {fields.map((field) => (
              <Field
                absence={absences[field.key]}
                field={field}
                key={field.key}
                onAbsence={(value) => onAbsence(field.key, value)}
                onAnswer={(value) => onAnswer(field.key, value)}
                problem={problems[field.key]}
                value={answers[field.key]}
              />
            ))}
          </section>
        );
      })}
    </div>
  );
}

function Field({ absence, field, onAbsence, onAnswer, problem, value }: {
  absence: Absence | undefined;
  field: FormFieldDefinition;
  onAbsence: (value: Absence | undefined) => void;
  onAnswer: (value: Answer | undefined) => void;
  problem: string | undefined;
  value: Answer | undefined;
}) {
  const { t } = useTranslation();
  const id = useId();
  const grouped = field.type === "yes_no" || field.type === "multi_choice" || field.type === "choice";
  const label = (
    <>
      {field.label}
      {field.unit ? ` (${field.unit})` : null}
      {field.required ? null : <span className="ml-2 font-normal text-slate-500">{t("records.optional")}</span>}
    </>
  );
  const described = [field.help ? `${id}-help` : null, problem ? `${id}-problem` : null].filter(Boolean).join(" ") || undefined;
  const answered = !isEmpty(value);

  return (
    <div className="grid gap-2">
      {grouped ? (
        <fieldset aria-describedby={described} className="grid gap-2">
          <legend className="label mb-1">{label}</legend>
          <Options field={field} name={id} onAnswer={onAnswer} value={value} />
        </fieldset>
      ) : (
        <>
          <label className="label" htmlFor={id}>{label}</label>
          <Input described={described} field={field} id={id} invalid={Boolean(problem)} onAnswer={onAnswer} value={value} />
        </>
      )}
      {field.help ? <p className="field-hint" id={`${id}-help`}>{field.help}</p> : null}
      {problem ? <p className="field-error" id={`${id}-problem`} role="alert">{t(`records.problems.${problem}`)}</p> : null}
      {field.required && !answered ? (
        <label className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
          {t("records.noAnswer")}
          <select
            aria-label={t("records.noAnswerFor", { field: field.label })}
            className="field w-auto"
            onChange={(event) => onAbsence((event.target.value || undefined) as Absence | undefined)}
            value={absence ?? ""}
          >
            <option value="">{t("records.absences.none")}</option>
            {ABSENCES.map((item) => <option key={item} value={item}>{t(`records.absences.${item}`)}</option>)}
          </select>
        </label>
      ) : null}
    </div>
  );
}

function Options({ field, name, onAnswer, value }: { field: FormFieldDefinition; name: string; onAnswer: (value: Answer | undefined) => void; value: Answer | undefined }) {
  const { t } = useTranslation();
  const many = field.type === "multi_choice";
  const options = field.type === "yes_no"
    ? [{ value: true as Answer, label: t("common.yes") }, { value: false as Answer, label: t("common.no") }]
    : field.options.map((option) => ({ value: option.value as Answer, label: option.label }));
  const chosen = Array.isArray(value) ? value : [];
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((option) => {
        const checked = many ? chosen.includes(String(option.value)) : value === option.value;
        return (
          <label className="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-slate-300 px-3 text-sm has-checked:border-ocean has-checked:bg-cyan-50 has-checked:font-bold" key={String(option.value)}>
            <input
              checked={checked}
              name={name}
              onChange={() => {
                if (!many) onAnswer(option.value);
                else onAnswer(checked ? chosen.filter((item) => item !== option.value) : [...chosen, String(option.value)]);
              }}
              type={many ? "checkbox" : "radio"}
            />
            {option.label}
          </label>
        );
      })}
      {!many && value !== undefined ? (
        <button className="btn-secondary" onClick={() => onAnswer(undefined)} type="button">{t("records.clearAnswer")}</button>
      ) : null}
    </div>
  );
}

function Input({ described, field, id, invalid, onAnswer, value }: { described: string | undefined; field: FormFieldDefinition; id: string; invalid: boolean; onAnswer: (value: Answer | undefined) => void; value: Answer | undefined }) {
  const common = { "aria-describedby": described, "aria-invalid": invalid || undefined, "aria-required": field.required || undefined, className: "field", id };
  const text = value === undefined ? "" : String(value);
  if (field.type === "long_text") {
    return <textarea {...common} maxLength={20_000} onChange={(event) => onAnswer(event.target.value || undefined)} rows={5} value={text} />;
  }
  if (field.type === "number") {
    return (
      <input
        {...common}
        className="field max-w-40"
        inputMode="decimal"
        max={field.maximum ?? undefined}
        min={field.minimum ?? undefined}
        onChange={(event) => onAnswer(Number.isNaN(event.target.valueAsNumber) ? undefined : event.target.valueAsNumber)}
        step="any"
        type="number"
        // Como texto, "1.0" voltaria a "1" no meio da digitação e 1.05 viraria 15.
        value={typeof value === "number" ? value : ""}
      />
    );
  }
  return (
    <input
      {...common}
      className={field.type === "date" ? "field max-w-52" : "field"}
      maxLength={field.type === "text" ? 500 : undefined}
      onChange={(event) => onAnswer(event.target.value || undefined)}
      type={field.type === "date" ? "date" : "text"}
      value={text}
    />
  );
}
