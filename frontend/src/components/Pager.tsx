import { ChevronLeft, ChevronRight } from "lucide-react";
import { useTranslation } from "react-i18next";

/** Passagem de página de uma lista do servidor. Some quando tudo cabe em uma. */
export default function Pager({ label, page, pageSize, total, onPage }: {
  label: string; page: number; pageSize: number; total: number; onPage: (page: number) => void;
}) {
  const { t } = useTranslation();
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (pages === 1 && page === 1) return null;
  return (
    <nav aria-label={label} className="mt-4 flex items-center justify-between gap-3">
      <p aria-live="polite" className="text-xs font-semibold text-slate-600">{t("patients.page", { page, pages })}</p>
      <div className="flex gap-2">
        <button aria-label={t("patients.previousPage")} className="icon-button" disabled={page <= 1} onClick={() => onPage(page - 1)} type="button"><ChevronLeft aria-hidden="true" className="h-4 w-4" /></button>
        <button aria-label={t("patients.nextPage")} className="icon-button" disabled={page >= pages} onClick={() => onPage(page + 1)} type="button"><ChevronRight aria-hidden="true" className="h-4 w-4" /></button>
      </div>
    </nav>
  );
}
