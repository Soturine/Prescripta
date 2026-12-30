import { useTranslation } from "react-i18next";

import { humanizeTechnicalValue, translateCode } from "../utils/formatters";

type SourceBadgeProps = {
  source: string | null | undefined;
  jurisdiction?: string | null;
  status?: string | null;
};

// Nome próprio de fonte (com espaço ou maiúscula) é exibido como recebido; só código técnico é traduzido.
function sourceLabel(source: string) {
  const isCode = /^[a-z0-9]+(_[a-z0-9]+)+$/.test(source);
  return translateCode("evidenceSource", source, isCode ? humanizeTechnicalValue(source) : source);
}

export default function SourceBadge({ source, jurisdiction, status }: SourceBadgeProps) {
  const { t } = useTranslation();
  const pending = status === "pending_review";
  const details = [
    sourceLabel(source ?? "demo_seed"),
    jurisdiction,
    pending ? t("evidenceSource.pending") : null,
  ].filter(Boolean);
  return (
    <span
      className={`inline-flex min-h-7 items-center rounded-lg px-2.5 py-1 text-xs font-bold ${
        pending
          ? "border border-amber-200 bg-amber-50 text-amber-900"
          : "border border-cyan-100 bg-cyan-50 text-cyan-900"
      }`}
    >
      {details.join(", ")}
    </span>
  );
}
