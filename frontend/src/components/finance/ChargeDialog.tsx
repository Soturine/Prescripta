import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { useKeyed } from "../../hooks/useKeyed";
import { adjustCharge, cancelCharge, fetchCharge, financeErrorMessage, receivePayment, spendCredit } from "../../services/finance";
import type { Charge, Movement, Settlement } from "../../types/finance";
import LoadingState from "../LoadingState";
import ReasonAction from "../ReasonAction";
import Modal from "../ui/Modal";
import Entries from "./Entries";
import { Correction, Problem, SettlementForm, StateBadge } from "./fields";
import { day, useBook } from "./useBook";

export default function ChargeDialog({ id, onClose }: { id: number; onClose: () => void }) {
  const { t } = useTranslation();
  const query = useQuery({ queryKey: ["finance", "charge", id], queryFn: () => fetchCharge(id) });
  return (
    <Modal onClose={onClose} open title={query.data ? t("finance.charges.title", { number: query.data.number }) : t("finance.charges.loading")}>
      {query.isPending ? <LoadingState /> : null}
      <Problem error={query.error} />
      {query.data ? <Details charge={query.data} /> : null}
    </Modal>
  );
}

function Details({ charge }: { charge: Charge }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const book = useBook();
  const receive = useKeyed((payload: Settlement, key) => receivePayment(charge.id, payload, key), { scope: "finance" });
  const credit = useKeyed((payload: Movement, key) => spendCredit(charge.id, payload, key), { scope: "finance" });
  const adjust = useKeyed((payload: Movement, key) => adjustCharge(charge.id, payload, key), { scope: "finance" });
  const cancel = useMutation({ mutationFn: (reason: string) => cancelCharge(charge.id, reason), onSettled: () => client.invalidateQueries({ queryKey: ["finance"] }) });
  const cancelled = charge.state === "cancelled";
  const usable = Math.min(charge.credit, charge.left);
  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="text-sm">
          <p className="text-base font-bold">{charge.payer_name}</p>
          <p>{t("finance.charges.dates", { issued: day(charge.issued_on), due: day(charge.due_on) })}</p>
          <div className="mt-2"><StateBadge state={charge.state} /></div>
        </div>
        <dl className="sm:text-right">
          <dt className="text-sm text-slate-600">{t("finance.left")}</dt>
          <dd className="tabular-number text-2xl font-bold">{book.money(charge.left)}</dd>
          <dd className="tabular-number text-sm">{t("finance.outOf", { total: book.money(charge.total) })}</dd>
        </dl>
      </div>

      <section aria-labelledby="charge-lines">
        <h3 className="mb-2 font-bold" id="charge-lines">{t("finance.charges.lines")}</h3>
        <ul className="divide-y divide-slate-200 border-y border-slate-200 text-sm">
          {charge.lines.map((line) => (
            <li className="flex justify-between gap-4 py-2" key={line.id}>
              <span>
                {t("finance.lineQuantity", { quantity: line.quantity, what: line.description })}
                {line.discount ? <span className="block text-slate-600">{t("finance.charges.discount", { amount: book.money(line.discount) })}</span> : null}
              </span>
              <span className="tabular-number shrink-0">{book.money(line.total)}</span>
            </li>
          ))}
        </ul>
      </section>

      {charge.left > 0 ? (
        <section aria-labelledby="charge-receive" className="subtle-panel p-4">
          <h3 className="mb-4 font-bold" id="charge-receive">{t("finance.charges.receive")}</h3>
          {/* Muda a cada baixa: o valor sugerido é sempre o que falta agora. */}
          <SettlementForm busy={receive.isPending} error={receive.error} key={charge.left} onSend={(payload) => receive.mutate(payload)} start={charge.left} submit={t("finance.charges.receiveSubmit")} />
          {usable > 0 ? (
            <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-slate-200 pt-4 text-sm">
              <p className="mr-auto">{t("finance.charges.hasCredit", { amount: book.money(charge.credit) })}</p>
              <button className="btn-secondary" disabled={credit.isPending} onClick={() => credit.mutate({ amount: usable })} type="button">{t("finance.charges.useCredit", { amount: book.money(usable) })}</button>
              <Problem error={credit.error} />
            </div>
          ) : null}
        </section>
      ) : null}

      <section aria-labelledby="charge-entries">
        <h3 className="mb-2 font-bold" id="charge-entries">{t("finance.entries.title")}</h3>
        <Entries items={charge.entries} refunds />
      </section>

      {book.manages && !cancelled ? (
        <div className="flex flex-wrap gap-2">
          {charge.left > 0 ? <Correction busy={adjust.isPending} describe={t("finance.charges.adjustHint")} error={adjust.error} label={t("finance.charges.adjust")} onSend={(form, done) => adjust.mutate(form, { onSuccess: done })} start={charge.left} /> : null}
          <ReasonAction busy={cancel.isPending} describe={t("finance.charges.cancelHint")} error={cancel.isError ? financeErrorMessage(cancel.error) : null} label={t("finance.charges.cancel")} onSend={(reason, done) => cancel.mutate(reason, { onSuccess: done })} />
        </div>
      ) : null}
    </div>
  );
}
