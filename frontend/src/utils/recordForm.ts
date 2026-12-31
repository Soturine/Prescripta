import type { Absences, Answer, Answers, FormFieldDefinition, RecordForm } from "../types/record";

export const formFields = (form: RecordForm) => form.sections.flatMap((section) => section.fields);

export const isEmpty = (value: Answer | undefined) =>
  value === undefined || value === "" || (typeof value === "string" && !value.trim()) || (Array.isArray(value) && !value.length);

/** Só decide o que mostrar. Quem confere e recusa é o servidor, com a mesma regra. */
export function shownFields(form: RecordForm, answers: Answers) {
  const shown = new Set<string>();
  for (const field of formFields(form)) {
    const rule = field.show_if;
    if (rule) {
      const given = answers[rule.field];
      const values: (Answer | undefined)[] = Array.isArray(given) ? given : [given];
      if (!shown.has(rule.field) || !rule.is_any_of.some((expected) => values.includes(expected))) continue;
    }
    shown.add(field.key);
  }
  return shown;
}

/** O que vai para o servidor: sem vazio e sem resposta de campo que saiu da tela. */
export function contentToSend(form: RecordForm, answers: Answers, absences: Absences) {
  const shown = shownFields(form, answers);
  const kept = (key: string) => shown.has(key);
  return {
    answers: Object.fromEntries(Object.entries(answers).filter(([key, value]) => kept(key) && !isEmpty(value))),
    absences: Object.fromEntries(Object.entries(absences).filter(([key]) => kept(key) && isEmpty(answers[key]))),
  };
}

const slug = (text: string) =>
  text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^[^a-z]+|_+$/g, "").slice(0, 50);

/** Chave estável e única a partir do rótulo; depois de criada, mudar o rótulo não a muda. */
export function newKey(label: string, taken: Iterable<string>) {
  const used = new Set(taken);
  const base = slug(label) || "campo";
  let key = base;
  for (let index = 2; used.has(key); index += 1) key = `${base}_${index}`;
  return key;
}

export function emptyField(key: string, label: string): FormFieldDefinition {
  return { key, label, type: "text", help: null, required: false, options: [], unit: null, minimum: null, maximum: null, show_if: null, visible_to: [] };
}

/** Uma opção por linha. Mudar só o nome mantém a chave, que é o que fica gravado nas respostas. */
export function optionsFrom(text: string, previous: FormFieldDefinition["options"]) {
  const labels = [...new Set(text.split("\n").map((line) => line.trim()).filter(Boolean))];
  const next: FormFieldDefinition["options"] = [];
  labels.forEach((label, index) => {
    const same = previous.find((option) => option.label === label);
    const renamed = labels.length === previous.length && !labels.includes(previous[index].label) ? previous[index] : undefined;
    const value = (same ?? renamed)?.value ?? newKey(label, [...previous, ...next].map((option) => option.value));
    next.push({ label, value });
  });
  return next;
}

/** Condição só vale sobre pergunta anterior que ainda oferece a resposta; o servidor recusa o resto. */
export function tidyRules(form: RecordForm): RecordForm {
  const offered = new Map<string, (string | boolean)[]>();
  return {
    sections: form.sections.map((section) => ({
      ...section,
      fields: section.fields.map((field) => {
        const values = field.show_if?.is_any_of.filter((value) => offered.get(field.show_if!.field)?.includes(value)) ?? [];
        offered.set(field.key, field.type === "yes_no" ? [true, false] : field.options.map((option) => option.value));
        return { ...field, show_if: field.show_if && values.length ? { ...field.show_if, is_any_of: values } : null };
      }),
    })),
  };
}
