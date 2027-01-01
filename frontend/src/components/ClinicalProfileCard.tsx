import { ClipboardList } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { Patient } from "../types/patient";
import { formatFlag, formatPatientList, profileLevel } from "../utils/clinicalAnswers";
import { formatClinicalValue } from "../utils/clinicalVocabulary";
import { formatDateTime, translateCode } from "../utils/formatters";

type ClinicalProfileCardProps = {
  patient: Patient;
  onAddIdentifier?: () => void;
};

export default function ClinicalProfileCard({ onAddIdentifier, patient }: ClinicalProfileCardProps) {
  const { t } = useTranslation();
  const rows = [
    [t("patientForm.renal"), formatClinicalValue(patient.renal_condition || "not_reported")],
    [t("patientForm.hepatic"), formatClinicalValue(patient.hepatic_condition || "not_reported")],
    [t("patientForm.cardiovascular"), formatClinicalValue(patient.cardiac_condition || "not_reported")],
    [t("patientForm.gastrointestinal"), formatClinicalValue(patient.gastrointestinal_history || "not_reported")],
    [t("patientForm.hypertension"), formatFlag(patient, "hypertension")],
    [t("patientForm.diabetes"), formatFlag(patient, "diabetes")],
    [t("patientForm.pregnancyLactation"), formatFlag(patient, "pregnancy_or_lactation")],
    [t("clinicalProfile.mentalHealth"), formatPatientList(patient, "mental_health_factors")],
    [t("clinicalProfile.reproductive"), formatPatientList(patient, "reproductive_gynecologic_factors")],
    [
      t("clinicalProfile.adverseReactions"),
      formatPatientList(patient, "adverse_reactions", t("clinicalStates.none_adverse_reactions")),
    ],
  ];

  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-cyan-50 text-ocean">
            <ClipboardList aria-hidden="true" className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-ink">{t("clinicalProfile.title")}</h2>
            <p className="mt-1 text-sm text-slate-600">
              {t(`clinicalProfile.levels.${profileLevel(patient.clinical_profile_completeness_score).level}`)} ({patient.clinical_profile_completeness_score}%)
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
        <h3 className="text-sm font-bold text-ink">{t("clinicalProfile.identifiers")}</h3>
        <div className="mt-2 flex flex-wrap gap-2">
          {patient.identifiers.length ? (
            patient.identifiers.map((identifier) => (
              <span
                className="rounded-lg bg-surface px-3 py-2 text-xs font-semibold text-slate-700"
                key={identifier.id}
              >
                {`${translateCode("identifierTypes", identifier.identifier_type)}: ${identifier.display_masked.replace(/^.*: /, "")}`}
              </span>
            ))
          ) : (
            <span className="text-sm text-slate-500">{t("clinicalProfile.noIdentifiers")}</span>
          )}
        </div>
        {onAddIdentifier ? <button className="btn-secondary mt-3" onClick={onAddIdentifier} type="button">{t("identifiers.add")}</button> : null}
      </div>
      <p className="mt-3 text-xs font-medium text-slate-500">
        {t("clinicalProfile.lastReview", {
          date: patient.clinical_profile_reviewed_at
            ? formatDateTime(patient.clinical_profile_reviewed_at)
            : t("clinicalProfile.noReview"),
        })}
      </p>
    </section>
  );
}
