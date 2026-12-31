import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { fetchReceipt, methodLabel } from "../../services/finance";
import { formatMoney } from "../../utils/money";
import LoadingState from "../LoadingState";
import Modal from "../ui/Modal";
import { Problem } from "./fields";
import { day } from "./useBook";

/** Recibo interno. Nunca se apresenta como nota fiscal. */
export default function ReceiptDialog({ entryId, onClose }: { entryId: number; onClose: () => void }) {
  const { t } = useTranslation();
  const query = useQuery({ queryKey: ["finance", "receipt", entryId], queryFn: () => fetchReceipt(entryId) });
  const receipt = query.data;
  const money = (amount: number) => formatMoney(amount, receipt?.currency ?? "BRL");
  return (
    <Modal onClose={onClose} open title={receipt ? t("finance.receipt.title", { number: receipt.number }) : t("finance.receipt.open")}>
      {query.isPending ? <LoadingState /> : null}
      <Problem error={query.error} />
      {receipt ? (
        <div className="grid gap-5 text-sm" data-print>
          <h2 className="hidden text-xl font-bold print:block">{t("finance.receipt.title", { number: receipt.number })}</h2>
          <p className="font-bold">{t("finance.receipt.notFiscal")}</p>
          <p className="text-base leading-7">
            {t("finance.receipt.statement", { institution: receipt.institution_name, payer: receipt.payer_name, amount: money(receipt.amount), method: methodLabel(receipt.method), date: day(receipt.occurred_on) })}
          </p>
          {receipt.refunded ? <p className="font-bold">{t("finance.receipt.refunded", { amount: money(receipt.refunded) })}</p> : null}
          {receipt.lines.length ? (
            <div>
              <p>{t("finance.receipt.charge", { number: receipt.charge_number })}</p>
              <ul className="mt-2 divide-y divide-slate-200 border-y border-slate-200">
                {receipt.lines.map((line) => (
                  <li className="flex justify-between gap-4 py-2" key={line.id}><span>{t("finance.lineQuantity", { quantity: line.quantity, what: line.description })}</span><span className="tabular-number">{money(line.total)}</span></li>
                ))}
              </ul>
            </div>
          ) : null}
          <p>{t("finance.receipt.issuedBy", { name: receipt.issued_by })}</p>
          <button className="btn-primary justify-self-start print:hidden" onClick={() => window.print()} type="button">{t("finance.receipt.print")}</button>
        </div>
      ) : null}
    </Modal>
  );
}
