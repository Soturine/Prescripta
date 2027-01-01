import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { FINANCE_PAGE_SIZE, financeErrorMessage } from "../../services/finance";
import { METHODS, type ChargeState, type Method, type Settlement } from "../../types/finance";
import { addDays } from "../../utils/zonedTime";
import FormField from "../FormField";
import ReasonAction from "../ReasonAction";
import Badge from "../ui/Badge";
import { useBook } from "./useBook";

export const Problem = ({ error }: { error: unknown }) =>
  error ? <p className="field-error" role="alert">{financeErrorMessage(error)}</p> : null;

const TONES = { open: "info", partial: "warning", overdue: "danger", paid: "success", cancelled: "neutral" } as const;
export function StateBadge({ state }: { state: ChargeState }) {
  const { t } = useTranslation();
  return <Badge tone={TONES[state]}>{t(`finance.states.${state}`)}</Badge>;
}

/** Texto livre enquanto se digita. Quem usa confere com `book.parse` antes de enviar. */
export function MoneyField({ label, value, onChange, wrong, optional }: { label: string; value: string; onChange: (value: string) => void; wrong?: boolean; optional?: boolean }) {
  const { t } = useTranslation();
  const { currency, text } = useBook();
  return (
    <FormField error={wrong ? t("finance.amountFormat", { example: text(123456) }) : undefined} label={`${label} (${currency})`}>
      <input autoComplete="off" className="field tabular-number text-right" inputMode="decimal" maxLength={20} onChange={(event) => onChange(event.target.value)} required={!optional} value={value} />
    </FormField>
  );
}

export function DayField({ label, value, onChange, min, max, hint, required = true }: { label: string; value: string; onChange: (value: string) => void; min?: string; max?: string; hint?: string; required?: boolean }) {
  return (
    <FormField hint={hint} label={label}>
      <input className="field" max={max} min={min} onChange={(event) => onChange(event.target.value)} required={required} type="date" value={value} />
    </FormField>
  );
}

export type Period = { since: string; until: string };
export const lastMonth = (today: string): Period => ({ since: addDays(today, -30), until: today });
export function PeriodFields({ value, onChange }: { value: Period; onChange: (value: Period) => void }) {
  const { t } = useTranslation();
  return (
    <div className="grid gap-4 sm:grid-cols-2 md:w-96">
      <DayField label={t("finance.since")} max={value.until} onChange={(since) => { if (since) onChange({ ...value, since }); }} value={value.since} />
      <DayField label={t("finance.until")} min={value.since} onChange={(until) => { if (until) onChange({ ...value, until }); }} value={value.until} />
    </div>
  );
}

/** `total` só existe depois que a lista chega. Se ela encolheu, volta para a última página que existe. */
export function Pager({ page, total, onChange }: { page: number; total?: number; onChange: (page: number) => void }) {
  const { t } = useTranslation();
  const pages = Math.ceil((total ?? 0) / FINANCE_PAGE_SIZE);
  const last = total === undefined ? page : Math.max(pages, 1);
  useEffect(() => { if (page > last) onChange(last); }, [page, last, onChange]);
  if (pages < 2) return null;
  return (
    <nav aria-label={t("finance.pages")} className="flex items-center gap-3 text-sm">
      <button className="btn-secondary" disabled={page <= 1} onClick={() => onChange(page - 1)} type="button">{t("finance.previous")}</button>
      <span aria-live="polite">{t("finance.pageOf", { page, pages })}</span>
      <button className="btn-secondary" disabled={page >= pages} onClick={() => onChange(page + 1)} type="button">{t("finance.next")}</button>
    </nav>
  );
}

/** Dinheiro que entrou ou saiu. O cartão passa na maquininha da clínica; aqui só fica que houve pagamento. */
export function SettlementForm({ start, submit, busy, error, onSend, children }: {
  start: number | null;
  submit: string;
  busy: boolean;
  error: unknown;
  onSend: (payload: Settlement) => void;
  children?: ReactNode;
}) {
  const { t } = useTranslation();
  const book = useBook();
  // Pix é do Banco Central do Brasil: só faz sentido em reais.
  const methods = METHODS.filter((method) => method !== "pix" || book.currency === "BRL");
  const [form, setForm] = useState({ amount: start === null ? "" : book.text(start), method: methods[0] as Method, reference: "", day: book.today });
  const [wrong, setWrong] = useState(false);
  const change = (next: Partial<typeof form>) => { setWrong(false); setForm({ ...form, ...next }); };
  const send = (event: FormEvent) => {
    event.preventDefault();
    const amount = book.parse(form.amount);
    if (!amount) return setWrong(true);
    onSend({ amount, method: form.method, reference: form.reference.trim() || null, occurred_on: form.day });
  };
  return (
    <form className="grid gap-4" onSubmit={send}>
      {children}
      <div className="grid gap-4 sm:grid-cols-2">
        <MoneyField label={t("finance.amount")} onChange={(amount) => change({ amount })} value={form.amount} wrong={wrong} />
        <FormField label={t("finance.method")}>
          <select className="field" onChange={(event) => change({ method: event.target.value as Method })} value={form.method}>
            {methods.map((method) => <option key={method} value={method}>{t(`finance.methods.${method}`)}</option>)}
          </select>
        </FormField>
        <DayField label={t("finance.occurredOn")} max={book.today} onChange={(value) => change({ day: value })} value={form.day} />
        <FormField hint={t("finance.referenceHint")} label={t("finance.reference")}>
          <input autoComplete="off" className="field" maxLength={120} onChange={(event) => change({ reference: event.target.value })} value={form.reference} />
        </FormField>
      </div>
      <Problem error={error} />
      <button className="btn-primary justify-self-start" disabled={busy} type="submit">{submit}</button>
    </form>
  );
}

/** Correção que fica no livro, com motivo e valor. */
export function Correction({ label, about, describe, start, busy, error, onSend }: {
  label: string;
  about?: string;
  describe: string;
  start: number;
  busy: boolean;
  error: unknown;
  onSend: (payload: { amount: number; reason: string }, done: () => void) => void;
}) {
  const { t } = useTranslation();
  const book = useBook();
  const [amount, setAmount] = useState("");
  const [wrong, setWrong] = useState(false);
  const send = (reason: string, done: () => void) => {
    const read = book.parse(amount);
    if (!read) return setWrong(true);
    onSend({ amount: read, reason }, done);
  };
  return (
    <ReasonAction about={about} busy={busy} describe={describe} error={error ? financeErrorMessage(error) : null} label={label} onOpen={() => setAmount(book.text(start))} onSend={send}>
      <MoneyField label={t("finance.amount")} onChange={(value) => { setWrong(false); setAmount(value); }} value={amount} wrong={wrong} />
    </ReasonAction>
  );
}
