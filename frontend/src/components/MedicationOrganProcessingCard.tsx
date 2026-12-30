import { useTranslation } from "react-i18next";
export default function MedicationOrganProcessingCard({ factors }: { factors: string[] }) {
  const { t } = useTranslation();
  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <h2 className="text-lg font-bold text-ink">{t("consideredFactors.medicationTitle")}</h2>
      <div className="mt-3 flex flex-wrap gap-2">
        {factors.length ? (
          factors.map((factor) => (
            <span className="rounded-lg bg-cyan-50 px-3 py-2 text-sm font-semibold text-ocean" key={factor}>
              {factor}
            </span>
          ))
        ) : (
          <p className="text-sm text-slate-500">{t("consideredFactors.medicationEmpty")}</p>
        )}
      </div>
    </section>
  );
}
