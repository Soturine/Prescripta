import { useTranslation } from "react-i18next";

import type { PayoutItem } from "../../types/finance";
import { formatDateTime } from "../../utils/formatters";
import { useBook } from "./useBook";

export default function PayoutItems({ items }: { items: PayoutItem[] }) {
  const { t } = useTranslation();
  const book = useBook();
  return (
    <ul className="divide-y divide-slate-200 border-y border-slate-200 text-sm">
      {items.map((item) => (
        <li className="flex justify-between gap-4 py-2" key={`${item.line_id}-${item.use_id}`}>
          <span>
            <span className="block font-bold">{item.patient_name}</span>
            <span className="block text-slate-600">{t("finance.payouts.line", { service: item.service_name, date: formatDateTime(item.starts_at), percent: Number(item.percent), amount: book.money(item.base_amount) })}</span>
            {item.amount < 0 ? <span className="block">{t("finance.payouts.clawback")}</span> : null}
          </span>
          <span className={`tabular-number shrink-0 font-bold ${item.amount < 0 ? "text-danger" : ""}`}>{book.money(item.amount)}</span>
        </li>
      ))}
    </ul>
  );
}
