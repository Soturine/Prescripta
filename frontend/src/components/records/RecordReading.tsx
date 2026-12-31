import { useTranslation } from "react-i18next";

import { currentLocale } from "../../i18n";
import type { Addendum, Answer, ClinicalRecord, FormFieldDefinition } from "../../types/record";
import { formatDateTime } from "../../utils/formatters";
import { isEmpty, shownFields } from "../../utils/recordForm";
import { formatDay } from "../../utils/zonedTime";

type Readable = Pick<ClinicalRecord, "form" | "answers" | "absences"> & {
  addenda_list: (Omit<Addendum, "id" | "reason"> & Partial<Pick<Addendum, "id" | "reason">>)[];
};

/** Também é a leitura do portal, que recebe só o que foi liberado: sem motivo interno nem número. */
export default function RecordReading({ record }: { record: Readable }) {
  const { t } = useTranslation();
  const shown = shownFields(record.form, record.answers);
  const labels = new Map(record.form.sections.flatMap((section) => section.fields.map((field) => [field.key, field.label])));
  return (
    <article className="surface-card grid gap-7 p-4 sm:p-6">
      {record.form.sections.map((section) => {
        const fields = section.fields.filter((field) => shown.has(field.key));
        if (!fields.length) return null;
        return (
          <section className="grid gap-4" key={section.key}>
            <h2 className="border-b border-slate-200 pb-2 text-lg font-bold">{section.title}</h2>
            <dl className="grid gap-4">
              {fields.map((field) => {
                const value = record.answers[field.key];
                const absence = record.absences[field.key];
                return (
                  <div key={field.key}>
                    <dt className="label">{field.label}</dt>
                    <dd className="mt-1 max-w-[75ch] whitespace-pre-wrap leading-7 text-ink">
                      {isEmpty(value)
                        ? <span className="text-slate-500">{t(absence ? `records.absences.${absence}` : "records.unanswered")}</span>
                        : <Written field={field} value={value} />}
                    </dd>
                  </div>
                );
              })}
            </dl>
          </section>
        );
      })}

      {record.addenda_list.length ? (
        <section aria-labelledby="addenda" className="grid gap-3">
          <h2 className="border-b border-slate-200 pb-2 text-lg font-bold" id="addenda">{t("records.addenda")}</h2>
          <ol className="grid gap-3">
            {record.addenda_list.map((item, index) => (
              <li className="border-l-3 border-amber-300 pl-4" key={index}>
                <p className="text-sm font-bold">
                  {t(`records.kinds.${item.kind}`)}
                  {item.field_key ? `: ${labels.get(item.field_key) ?? item.field_key}` : null}
                </p>
                <p className="mt-1 max-w-[75ch] whitespace-pre-wrap leading-7">{item.text}</p>
                {item.reason ? <p className="mt-1 text-sm text-slate-600">{t("records.reasonGiven", { reason: item.reason })}</p> : null}
                <p className="mt-1 text-sm text-slate-600">{t("records.addedBy", { name: item.author_name, date: formatDateTime(item.created_at) })}</p>
              </li>
            ))}
          </ol>
        </section>
      ) : null}
    </article>
  );
}

function Written({ field, value }: { field: FormFieldDefinition; value: Answer }) {
  const { t } = useTranslation();
  const label = (code: string) => field.options.find((option) => option.value === code)?.label ?? code;
  if (typeof value === "boolean") return t(value ? "common.yes" : "common.no");
  if (Array.isArray(value)) return value.map(label).join(", ");
  if (field.type === "choice") return label(String(value));
  if (field.type === "date") return formatDay(String(value), currentLocale(), { dateStyle: "long" });
  if (typeof value === "number") {
    const written = new Intl.NumberFormat(currentLocale(), { maximumFractionDigits: 10 }).format(value);
    return field.unit ? `${written} ${field.unit}` : written;
  }
  return value;
}
