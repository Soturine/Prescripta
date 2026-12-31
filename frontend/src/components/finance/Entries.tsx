import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useKeyed } from "../../hooks/useKeyed";
import { financeErrorMessage, refundPayment, undoEntry } from "../../services/finance";
import type { Entry } from "../../types/finance";
import ReasonAction from "../ReasonAction";
import { Correction } from "./fields";
import ReceiptDialog from "./ReceiptDialog";
import { day, useBook } from "./useBook";

/**
 * As linhas do livro. Nada aqui se edita nem se apaga: estorno e correção entram como linha nova, com
 * sinal trocado, e o motivo ao lado.
 */
export default function Entries({ items, refunds = false }: { items: Entry[]; refunds?: boolean }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const book = useBook();
  const [receipt, setReceipt] = useState<number | null>(null);
  const refund = useKeyed(({ id, amount, reason }: { id: number; amount: number; reason: string }, key) => refundPayment(id, { amount, reason }, key), { scope: "finance" });
  const undo = useMutation({
    mutationFn: ({ id, reason }: { id: number; reason: string }) => undoEntry(id, reason),
    onSettled: () => client.invalidateQueries({ queryKey: ["finance"] }),
  });
  if (!items.length) return <p className="text-sm">{t("finance.entries.none")}</p>;
  return (
    <>
      <ol className="divide-y divide-slate-200 border-y border-slate-200 text-sm">
        {items.map((entry) => {
          const what = t(`finance.entries.${entry.reverses_id && entry.kind !== "refund" ? "undone" : "kind"}.${entry.kind}`);
          const about = t("finance.entries.about", { what, date: day(entry.occurred_on), amount: book.money(entry.effect) });
          return (
            <li className="grid gap-2 py-3" key={entry.id}>
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0">
                  <p className="font-bold">{what}</p>
                  <p className="text-slate-600">
                    {[day(entry.occurred_on), entry.method && t(`finance.methods.${entry.method}`), entry.reference, entry.author_name].filter(Boolean).join(", ")}
                  </p>
                  {entry.reason ? <p>{t("common.reasonGiven", { reason: entry.reason })}</p> : null}
                </div>
                <span className={`tabular-number shrink-0 text-right font-bold ${entry.effect < 0 ? "text-danger" : ""}`}>{book.money(entry.effect)}</span>
              </div>
              <div className="flex flex-wrap gap-2 empty:hidden">
                {entry.receipt_number ? <button aria-label={t("finance.receipt.openOf", { number: entry.receipt_number })} className="btn-secondary" onClick={() => setReceipt(entry.id)} type="button">{t("finance.receipt.open")}</button> : null}
                {refunds && book.manages && entry.refundable > 0 ? (
                  <Correction
                    busy={refund.isPending} describe={t("finance.entries.refundHint")} error={refund.variables?.id === entry.id ? refund.error : null} label={t("finance.entries.refund")}
                    onSend={(form, done) => refund.mutate({ id: entry.id, ...form }, { onSuccess: done })} about={`${t("finance.entries.refund")}: ${about}`} start={entry.refundable}
                  />
                ) : null}
                {book.manages && entry.undoable ? (
                  <ReasonAction
                    busy={undo.isPending} describe={t("finance.entries.undoHint")} error={undo.isError && undo.variables.id === entry.id ? financeErrorMessage(undo.error) : null} label={t("finance.entries.undo")}
                    onSend={(reason, done) => undo.mutate({ id: entry.id, reason }, { onSuccess: done })} about={`${t("finance.entries.undo")}: ${about}`}
                  />
                ) : null}
              </div>
            </li>
          );
        })}
      </ol>
      {receipt ? <ReceiptDialog entryId={receipt} onClose={() => setReceipt(null)} /> : null}
    </>
  );
}
