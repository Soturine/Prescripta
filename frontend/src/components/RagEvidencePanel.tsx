import { useTranslation } from "react-i18next";

import type { RagEvidence } from "../types/prescription";
import { joinList } from "../utils/formatters";
import SourceBadge from "./SourceBadge";

export default function RagEvidencePanel({ evidence }: { evidence: RagEvidence[] }) {
  const { t } = useTranslation();
  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <h2 className="text-lg font-bold text-ink">{t("ragEvidence.title")}</h2>
      <div className="mt-3 grid gap-3">
        {evidence.map((item) => (
          <article className="rounded-lg border border-slate-100 bg-slate-50 p-4" key={item.source}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-ink">{item.source_name || item.source}</h3>
                <p className="mt-1 text-xs font-semibold text-slate-500">
                  {item.active_ingredient ? t("ragEvidence.activeIngredient", { name: item.active_ingredient }) : item.source}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <SourceBadge
                  jurisdiction={item.jurisdiction}
                  source={item.evidence_type}
                  status={item.validation_status}
                />
                <span className="text-xs font-semibold text-slate-500">{t("ragEvidence.score", { score: item.score })}</span>
              </div>
            </div>
            <p className="mt-2 text-sm leading-6 text-slate-600">{item.excerpt}</p>
            <div className="mt-3 grid gap-1 text-xs font-semibold text-slate-500">
              <span>{t("ragEvidence.brandNames", { names: joinList(item.commercial_names) || "-" })}</span>
              <span>{t("ragEvidence.sections", { sections: joinList(item.extracted_sections) || "-" })}</span>
              <span>{t("ragEvidence.version", { version: item.version })}</span>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
