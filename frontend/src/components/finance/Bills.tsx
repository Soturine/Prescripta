import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useKeyed } from "../../hooks/useKeyed";
import { cancelBill, createBill, fetchBill, fetchBills, financeErrorMessage, payBill } from "../../services/finance";
import { EXPENSE_CATEGORIES, type Bill, type ExpenseCategory, type Settlement } from "../../types/finance";
import EmptyState from "../EmptyState";
import FormField from "../FormField";
import LoadingState from "../LoadingState";
import ReasonAction from "../ReasonAction";
import Modal from "../ui/Modal";
import Entries from "./Entries";
import { DayField, MoneyField, Pager, Problem, SettlementForm, StateBadge } from "./fields";
import PayoutItems from "./PayoutItems";
import Payouts from "./Payouts";
import { day, useBook } from "./useBook";

/** O que a clínica tem a pagar: despesas e o repasse de quem atendeu. */
export default function Bills() {
  const { t } = useTranslation();
  const book = useBook();
  const [page, setPage] = useState(1);
  const [kind, setKind] = useState<Bill["kind"] | "">("");
  const [adding, setAdding] = useState(false);
  const [opened, setOpened] = useState<number | null>(null);
  const query = useQuery({ queryKey: ["finance", "bills", page, kind], queryFn: () => fetchBills(page, { kind: kind || undefined }) });
  return (
    <div className="grid gap-10">
      <section className="grid gap-5">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <FormField label={t("finance.bills.show")}>
            <select className="field" onChange={(event) => { setPage(1); setKind(event.target.value as typeof kind); }} value={kind}>
              <option value="">{t("finance.bills.all")}</option>
              <option value="expense">{t("finance.bills.expenses")}</option>
              <option value="payout">{t("finance.bills.payouts")}</option>
            </select>
          </FormField>
          <button className="btn-secondary" onClick={() => setAdding(true)} type="button">{t("finance.bills.new")}</button>
        </div>
        {query.isPending ? <LoadingState /> : null}
        <Problem error={query.error} />
        {query.data?.total === 0 ? <EmptyState title={t("finance.bills.empty")} /> : null}
        <ul className="divide-y divide-slate-200 border-y border-slate-200 empty:hidden">
          {query.data?.items.map((bill) => (
            <li className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3 text-sm" key={bill.id}>
              <div className="min-w-0 flex-1 basis-64">
                <button className="min-h-11 text-left font-bold text-ocean underline" onClick={() => setOpened(bill.id)} type="button">{bill.payee_name}</button>
                <p className="text-slate-600">{t("finance.bills.line", { category: t(`finance.categories.${bill.category}`), date: day(bill.due_on) })}</p>
              </div>
              <StateBadge state={bill.state} />
              <span className="tabular-number sm:min-w-28 sm:text-right font-bold">{book.money(bill.total)}</span>
            </li>
          ))}
        </ul>
        <Pager onChange={setPage} page={page} total={query.data?.total ?? 0} />
      </section>
      <Payouts onCreated={setOpened} />
      {adding ? <NewBill onClose={() => setAdding(false)} onCreated={(id) => { setAdding(false); setOpened(id); }} /> : null}
      {opened ? <BillDialog id={opened} onClose={() => setOpened(null)} /> : null}
    </div>
  );
}

function NewBill({ onClose, onCreated }: { onClose: () => void; onCreated: (id: number) => void }) {
  const { t } = useTranslation();
  const book = useBook();
  const [form, setForm] = useState({ payee: "", category: "other" as ExpenseCategory, description: "", amount: "", due: book.today });
  const [wrong, setWrong] = useState(false);
  const create = useKeyed(createBill, { scope: "finance", onSuccess: (bill) => onCreated(bill.id) });
  const change = (next: Partial<typeof form>) => { setWrong(false); create.reset(); setForm({ ...form, ...next }); };
  const send = (event: FormEvent) => {
    event.preventDefault();
    const amount = book.parse(form.amount);
    if (!amount) return setWrong(true);
    create.mutate({ payee_name: form.payee.trim(), category: form.category, description: form.description.trim() || null, amount, due_on: form.due });
  };
  return (
    <Modal onClose={onClose} open title={t("finance.bills.new")}>
      <form className="grid gap-4 sm:grid-cols-2" onSubmit={send}>
        <FormField label={t("finance.bills.payee")}><input className="field" maxLength={160} minLength={2} onChange={(event) => change({ payee: event.target.value })} required value={form.payee} /></FormField>
        <FormField label={t("finance.bills.category")}>
          <select className="field" onChange={(event) => change({ category: event.target.value as ExpenseCategory })} value={form.category}>
            {EXPENSE_CATEGORIES.map((category) => <option key={category} value={category}>{t(`finance.categories.${category}`)}</option>)}
          </select>
        </FormField>
        <MoneyField label={t("finance.amount")} onChange={(amount) => change({ amount })} value={form.amount} wrong={wrong} />
        <DayField label={t("finance.dueOn")} min={book.today} onChange={(due) => change({ due })} value={form.due} />
        <div className="sm:col-span-2"><FormField label={t("finance.bills.description")}><input className="field" maxLength={160} onChange={(event) => change({ description: event.target.value })} value={form.description} /></FormField></div>
        <div className="grid gap-3 sm:col-span-2"><Problem error={create.error} /><button className="btn-primary justify-self-start" disabled={create.isPending} type="submit">{t("finance.bills.create")}</button></div>
      </form>
    </Modal>
  );
}

function BillDialog({ id, onClose }: { id: number; onClose: () => void }) {
  const { t } = useTranslation();
  const book = useBook();
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["finance", "bill", id], queryFn: () => fetchBill(id) });
  const pay = useKeyed((payload: Settlement, key) => payBill(id, payload, key), { scope: "finance" });
  const cancel = useMutation({ mutationFn: (reason: string) => cancelBill(id, reason), onSettled: () => client.invalidateQueries({ queryKey: ["finance"] }) });
  const bill = query.data;
  return (
    <Modal onClose={onClose} open title={bill ? t("finance.bills.title", { name: bill.payee_name }) : t("finance.charges.loading")}>
      {query.isPending ? <LoadingState /> : null}
      <Problem error={query.error} />
      {bill ? (
        <div className="grid gap-6">
          <div className="flex flex-wrap items-start justify-between gap-4 text-sm">
            <div>
              <p>{t("finance.bills.line", { category: t(`finance.categories.${bill.category}`), date: day(bill.due_on) })}</p>
              {bill.description ? <p>{bill.description}</p> : null}
              <div className="mt-2"><StateBadge state={bill.state} /></div>
            </div>
            <dl className="sm:text-right">
              <dt className="text-slate-600">{t("finance.leftToPay")}</dt>
              <dd className="tabular-number text-2xl font-bold">{book.money(bill.left)}</dd>
              <dd className="tabular-number">{t("finance.outOf", { total: book.money(bill.total) })}</dd>
            </dl>
          </div>
          {bill.items.length ? <PayoutItems items={bill.items} /> : null}
          {bill.left > 0 ? (
            <section aria-labelledby="bill-pay" className="subtle-panel p-4">
              <h3 className="mb-4 font-bold" id="bill-pay">{t("finance.bills.pay")}</h3>
              <SettlementForm busy={pay.isPending} error={pay.error} key={bill.left} onSend={(payload) => pay.mutate(payload)} start={bill.left} submit={t("finance.bills.paySubmit")} />
            </section>
          ) : null}
          <section><h3 className="mb-2 font-bold">{t("finance.entries.title")}</h3><Entries items={bill.entries} /></section>
          {bill.state === "cancelled" ? null : <ReasonAction busy={cancel.isPending} describe={t("finance.bills.cancelHint")} error={cancel.isError ? financeErrorMessage(cancel.error) : null} label={t("finance.bills.cancel")} onSend={(reason, done) => cancel.mutate(reason, { onSuccess: done })} />}
        </div>
      ) : null}
    </Modal>
  );
}
