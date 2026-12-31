import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { currentLocale } from "../../i18n";
import { closePeriod, downloadLedger, fetchClosings, fetchProblems, fetchReport, financeErrorMessage, reopenPeriod } from "../../services/finance";
import type { ReportPart } from "../../types/finance";
import { formatDateTime } from "../../utils/formatters";
import { addDays, formatDay } from "../../utils/zonedTime";
import LoadingState from "../LoadingState";
import ReasonAction from "../ReasonAction";
import StatusPanel from "../ui/StatusPanel";
import TechnicalDetails from "../ui/TechnicalDetails";
import { DayField, lastMonth, PeriodFields, Problem } from "./fields";
import { day, useBook } from "./useBook";

const PERIOD = ["charged", "adjusted", "received", "refunded", "spent", "paid_out"] as const;
const TODAY = ["open", "overdue", "credit_held", "owed"] as const;

export default function Reports() {
  const { t } = useTranslation();
  const book = useBook();
  const [period, setPeriod] = useState(() => lastMonth(book.today));
  const report = useQuery({ queryKey: ["finance", "report", period], queryFn: () => fetchReport(period.since, period.until) });
  const download = useMutation({ mutationFn: () => downloadLedger(period.since, period.until) });
  const month = (key: string) => formatDay(`${key}-01`, currentLocale(), { month: "long", year: "numeric" });
  return (
    <div className="grid gap-10">
      <section aria-labelledby="finance-report" className="grid gap-5">
        <h2 className="text-lg font-bold" id="finance-report">{t("finance.report.title")}</h2>
        <div className="flex flex-wrap items-end gap-4">
          <PeriodFields onChange={setPeriod} value={period} />
          <button className="btn-secondary" disabled={download.isPending} onClick={() => download.mutate()} type="button">{t("finance.report.export")}</button>
        </div>
        <p className="field-hint max-w-[72ch]">{t("finance.report.exportHint")}</p>
        <Problem error={report.error ?? download.error} />
        {report.isPending ? <LoadingState /> : null}
        {report.data ? (
          <div className="grid gap-8 lg:grid-cols-2">
            <Figures names={PERIOD} title={t("finance.report.period")} values={report.data} />
            <Figures names={TODAY} title={t("finance.report.today")} values={report.data} />
            <Parts items={report.data.by_month} label={(item) => month(item.key)} title={t("finance.report.byMonth")} />
            <Parts items={report.data.by_method} label={(item) => t(`finance.methods.${item.key}`)} title={t("finance.report.byMethod")} />
            <Parts items={report.data.by_service} label={(item) => item.label ?? t("finance.report.noService")} title={t("finance.report.byService")} />
          </div>
        ) : null}
      </section>
      <Closing />
    </div>
  );
}

type Figure = (typeof PERIOD)[number] | (typeof TODAY)[number];

function Figures({ title, names, values }: { title: string; names: readonly Figure[]; values: Record<Figure, number> }) {
  const { t } = useTranslation();
  const book = useBook();
  return (
    <div>
      <h3 className="mb-2 font-bold">{title}</h3>
      <dl className="divide-y divide-slate-200 border-y border-slate-200 text-sm">
        {names.map((name) => <div className="flex justify-between gap-4 py-2" key={name}><dt>{t(`finance.report.figures.${name}`)}</dt><dd className="tabular-number font-bold">{book.money(values[name])}</dd></div>)}
      </dl>
    </div>
  );
}

function Parts({ title, items, label }: { title: string; items: ReportPart[]; label: (item: ReportPart) => string }) {
  const { t } = useTranslation();
  const book = useBook();
  const top = Math.max(1, ...items.map((item) => Math.abs(item.amount)));
  return (
    <div>
      <h3 className="mb-2 font-bold">{title}</h3>
      {items.length ? (
        <ul className="grid gap-3 border-t border-slate-200 pt-3 text-sm">
          {items.map((item) => (
            <li key={item.key}>
              <span className="flex justify-between gap-4"><span>{label(item)}</span><span className="tabular-number font-bold">{book.money(item.amount)}</span></span>
              <span aria-hidden="true" className="mt-1 block h-1.5 bg-slate-100"><span className={`block h-full ${item.amount < 0 ? "bg-danger" : "bg-action"}`} style={{ width: `${(Math.abs(item.amount) / top) * 100}%` }} /></span>
            </li>
          ))}
        </ul>
      ) : <p className="border-t border-slate-200 pt-3 text-sm">{t("finance.report.none")}</p>}
    </div>
  );
}

function Closing() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const book = useBook();
  const [through, setThrough] = useState(addDays(book.today, -1));
  const closings = useQuery({ queryKey: ["finance", "closings"], queryFn: fetchClosings });
  const problems = useQuery({ queryKey: ["finance", "problems"], queryFn: fetchProblems });
  const after = { onSettled: () => client.invalidateQueries({ queryKey: ["finance"] }) };
  const close = useMutation({ mutationFn: () => closePeriod(through), ...after });
  const reopen = useMutation({ mutationFn: reopenPeriod, ...after });
  const closed = book.settings?.closed_through;
  return (
    <section aria-labelledby="finance-closing" className="grid gap-5">
      <div>
        <h2 className="text-lg font-bold" id="finance-closing">{t("finance.closing.title")}</h2>
        <p className="mt-1 max-w-[72ch] text-sm">{t("finance.closing.how")}</p>
      </div>
      <p className="font-bold">{closed ? t("finance.closing.closedThrough", { date: day(closed) }) : t("finance.closing.never")}</p>
      {problems.data?.length ? (
        <StatusPanel title={t("finance.closing.problems", { count: problems.data.length })} tone="danger">
          <ul>{problems.data.map((item) => <li key={`${item.kind}-${item.id}`}>{t(`finance.closing.kinds.${item.kind}`, { id: item.id })}</li>)}</ul>
        </StatusPanel>
      ) : problems.data ? <p className="text-sm">{t("finance.closing.sound")}</p> : null}
      <form className="flex flex-wrap items-end gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); if (window.confirm(t("finance.closing.confirm", { date: day(through) }))) close.mutate(); }}>
        <DayField label={t("finance.closing.through")} max={addDays(book.today, -1)} onChange={(value) => { close.reset(); setThrough(value); }} value={through} />
        <button className="btn-primary" disabled={close.isPending} type="submit">{t("finance.closing.close")}</button>
      </form>
      <Problem error={close.error ?? closings.error ?? problems.error} />
      {closed ? <ReasonAction busy={reopen.isPending} describe={t("finance.closing.reopenHint")} error={reopen.isError ? financeErrorMessage(reopen.error) : null} label={t("finance.closing.reopen")} onSend={(reason, done) => reopen.mutate(reason, { onSuccess: done })} /> : null}
      <ul className="grid gap-3 empty:hidden">
        {closings.data?.map((item) => (
          <li className="border-t border-slate-200 pt-3 text-sm" key={item.id}>
            <p className="font-bold">{t("finance.closing.line", { date: day(item.through), name: item.closed_by_name, count: item.entries })}</p>
            {item.reopened_at ? <p>{t("finance.closing.reopened", { date: formatDateTime(item.reopened_at), reason: item.reopen_reason })}</p> : null}
            <div className="mt-2"><TechnicalDetails copyValue={item.ledger_sha256} label={t("finance.closing.seal")}><code className="break-all text-xs">{item.ledger_sha256}</code></TechnicalDetails></div>
          </li>
        ))}
      </ul>
    </section>
  );
}
