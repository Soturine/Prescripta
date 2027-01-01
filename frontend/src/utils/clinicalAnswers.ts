import i18n from "../i18n";
import type { ClinicalListField, ClinicalState, Patient } from "../types/patient";
import { formatClinicalValue, type VocabularyOption } from "./clinicalVocabulary";

// Pergunta sem resposta é diferente de "não": vazio vira null, nunca false.
export type Answer = "" | "yes" | "no";
export const answers = ["", "yes", "no"] as const;

export function toAnswer(value: boolean | null | undefined): Answer {
  if (value === null || value === undefined) return "";
  return value ? "yes" : "no";
}

export function fromAnswer(answer: Answer): boolean | null {
  return answer === "" ? null : answer === "yes";
}

// Listas em que a tela permite confirmar "nenhum conhecido".
export const confirmableLists = [
  "allergies",
  "comorbidities",
  "current_medications",
  "adverse_reactions",
] as const satisfies readonly ClinicalListField[];
export type ConfirmableList = (typeof confirmableLists)[number];

export function stateLabel(state: ClinicalState | undefined) {
  return i18n.t(`clinicalStates.${state ?? "unknown"}`);
}

export function formatFlag(patient: Patient, field: "hypertension" | "diabetes" | "pregnancy_or_lactation") {
  return stateLabel(patient.clinical_states[field]);
}

export function formatPatientList(patient: Patient, field: ClinicalListField, confirmedLabel?: string) {
  const values = patient[field] ?? [];
  const state = patient.clinical_states[field];
  if (values.length && state !== "confirmed_absent") {
    return values.map((value) => formatClinicalValue(value)).join(", ");
  }
  return state === "confirmed_absent" && confirmedLabel ? confirmedLabel : stateLabel(state);
}

// Um valor fora da lista continua selecionável; sem isto, abrir e salvar o cadastro o apagaria.
export function withCurrentValue(options: VocabularyOption[], value: string | null | undefined) {
  return !value || options.some((option) => option.value === value)
    ? options
    : [...options, { value, label: formatClinicalValue(value) }];
}

const CONFLICT = " (registros em conflito)";

/** O servidor manda a lacuna já escrita em português, e isso é contrato. Aqui ela volta a ser código para sair no idioma da tela. */
export function formatMissing(label: string) {
  const conflicting = label.endsWith(CONFLICT);
  const name = conflicting ? label.slice(0, -CONFLICT.length) : label;
  const names = i18n.getResource("pt-BR", "translation", "missingItems") as Record<string, string>;
  const code = Object.keys(names).find((key) => names[key] === name);
  if (!code) return label;
  const text = i18n.t(`missingItems.${code}`);
  return conflicting ? i18n.t("missingItems.conflicting", { name: text }) : text;
}

/** Quanto do perfil tem resposta. É medida de preenchimento, não de segurança. */
export function profileLevel(score: number) {
  if (score >= 75) return { level: "complete", tone: "success" } as const;
  if (score >= 45) return { level: "partial", tone: "warning" } as const;
  return { level: "incomplete", tone: "danger" } as const;
}
