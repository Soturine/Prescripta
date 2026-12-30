import { useTranslation } from "react-i18next";

import { formatClinicalValue } from "../utils/clinicalVocabulary";

export default function PatientRiskFactorsCard({ factors }: { factors: string[] }) {
  const { t } = useTranslation();
  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <h2 className="text-lg font-bold text-ink">{t("consideredFactors.patientTitle")}</h2>
      <div className="mt-3 flex flex-wrap gap-2">
        {factors.length ? (
          factors.map((factor) => (
            <span className="rounded-lg bg-slate-100 px-3 py-2 text-sm font-semibold text-slate-700" key={factor}>
              {formatClinicalValue(factor)}
            </span>
          ))
        ) : (
          <p className="text-sm text-slate-500">{t("consideredFactors.patientEmpty")}</p>
        )}
      </div>
    </section>
  );
}
