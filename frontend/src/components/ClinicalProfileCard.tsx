import { ClipboardList } from "lucide-react";

import type { Patient } from "../types/patient";
import { formatClinicalValue } from "../utils/clinicalVocabulary";
import { formatDateTime, joinList } from "../utils/formatters";

type ClinicalProfileCardProps = {
  patient: Patient;
};

export default function ClinicalProfileCard({ patient }: ClinicalProfileCardProps) {
  const rows = [
    ["Condição renal", formatClinicalValue(patient.renal_condition)],
    ["Condição hepática", formatClinicalValue(patient.hepatic_condition)],
    ["Risco cardiovascular", formatClinicalValue(patient.cardiac_condition)],
    ["Histórico gastrointestinal", formatClinicalValue(patient.gastrointestinal_history)],
    // O cadastro só marca presença; desmarcado não significa negado.
    ["Hipertensão", patient.hypertension ? "Sim" : "Não registrada"],
    ["Diabetes", patient.diabetes ? "Sim" : "Não registrado"],
    [
      "Gravidez/lactação",
      patient.pregnancy_or_lactation === null ? "-" : patient.pregnancy_or_lactation ? "Sim" : "Não",
    ],
    ["Saúde mental", formatClinicalList(patient.mental_health_factors ?? [])],
    [
      "Reprodutivo/ginecológico",
      formatClinicalList(patient.reproductive_gynecologic_factors ?? []),
    ],
    ["Reações adversas", joinList(patient.adverse_reactions) || "-"],
  ];

  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-cyan-50 text-ocean">
            <ClipboardList aria-hidden="true" className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-ink">Perfil clínico inteligente</h2>
            <p className="mt-1 text-sm text-slate-600">
              {patient.clinical_profile_badge} · {patient.clinical_profile_completeness_score}%
            </p>
          </div>
        </div>
      </div>
      <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
        {rows.map(([label, value]) => (
          <div key={label} className="rounded-lg border border-slate-100 bg-slate-50 p-3">
            <dt className="label">{label}</dt>
            <dd className="mt-1 font-semibold text-ink">{value || "-"}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-4 rounded-lg border border-slate-100 bg-slate-50 p-3">
        <h3 className="text-sm font-bold text-ink">Identificadores mascarados</h3>
        <div className="mt-2 flex flex-wrap gap-2">
          {patient.identifiers.length ? (
            patient.identifiers.map((identifier) => (
              <span
                className="rounded-lg bg-surface px-3 py-2 text-xs font-semibold text-slate-700"
                key={identifier.id}
              >
                {identifier.display_masked}
              </span>
            ))
          ) : (
            <span className="text-sm text-slate-500">Nenhum identificador cadastrado.</span>
          )}
        </div>
      </div>
      <p className="mt-3 text-xs font-medium text-slate-500">
        Última revisão:{" "}
        {patient.clinical_profile_reviewed_at
          ? formatDateTime(patient.clinical_profile_reviewed_at)
          : "não registrada"}
      </p>
    </section>
  );
}

function formatClinicalList(values: string[]) {
  return values.map((value) => formatClinicalValue(value)).join(", ") || "-";
}
