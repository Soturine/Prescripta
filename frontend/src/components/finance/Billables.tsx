import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useKeyed } from "../../hooks/useKeyed";
import { currentLocale } from "../../i18n";
import { createCharge, fetchBillable, spendSession } from "../../services/finance";
import type { Billable } from "../../types/finance";
import { formatClock, localTime } from "../../utils/zonedTime";
import EmptyState from "../EmptyState";
import LoadingState from "../LoadingState";
import ChargeDialog from "./ChargeDialog";
import { DayField, lastMonth, PeriodFields, Problem } from "./fields";
import { day, useBook } from "./useBook";

/** Atendimentos que ninguém cobrou ainda. O preço é o da tabela no dia do atendimento. */
export default function Billables() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const book = useBook();
  const [period, setPeriod] = useState(() => lastMonth(book.today));
  const [chosen, setChosen] = useState<number[]>([]);
  const [due, setDue] = useState(book.today);
  const [made, setMade] = useState<number | null>(null);
  const query = useQuery({ queryKey: ["finance", "billable", period], queryFn: () => fetchBillable(period.since, period.until) });
  const items = query.data ?? [];
  const picked = items.filter((item) => chosen.includes(item.appointment_id));
  const patient = picked[0]?.patient_id;
  const charge = useKeyed(createCharge, { scope: "finance", onSuccess: (created) => { setChosen([]); setMade(created.id); } });
  const useSession = useMutation({
    mutationFn: (item: Billable) => spendSession(item.package_id!, item.appointment_id),
    onSettled: () => client.invalidateQueries({ queryKey: ["finance"] }),
  });
  const toggle = (item: Billable, on: boolean) => {
    charge.reset();
    setChosen(on ? [...picked.map((one) => one.appointment_id), item.appointment_id] : chosen.filter((id) => id !== item.appointment_id));
  };

  return (
    <div className="grid gap-5">
      <PeriodFields onChange={(value) => { setChosen([]); setPeriod(value); }} value={period} />
      {query.isPending ? <LoadingState /> : null}
      <Problem error={query.error ?? useSession.error} />
      {query.data?.length === 0 ? <EmptyState description={t("finance.billable.emptyHint")} title={t("finance.billable.empty")} /> : null}
      {items.length ? (
        <>
          <p className="max-w-[72ch] text-sm">{t("finance.billable.how")}</p>
          <ul className="divide-y divide-slate-200 border-y border-slate-200">
            {items.map((item) => {
              const when = `${day(localTime(item.starts_at, item.timezone).day)}, ${formatClock(item.starts_at, item.timezone, currentLocale())}`;
              const other = patient !== undefined && patient !== item.patient_id;
              return (
                <li className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3 text-sm" key={item.appointment_id}>
                  <label className="flex min-h-11 min-w-0 flex-1 basis-72 items-center gap-3">
                    <input checked={picked.includes(item)} className="h-5 w-5 shrink-0" disabled={item.price === null || other} onChange={(event) => toggle(item, event.target.checked)} type="checkbox" />
                    <span className="min-w-0">
                      <span className="block font-bold">{item.patient_name}</span>
                      <span className="block text-slate-600">{t("finance.billable.line", { service: item.service_name, name: item.practitioner_name, when })}</span>
                    </span>
                  </label>
                  {item.package_id ? <button aria-label={t("finance.billable.useSessionOf", { name: item.patient_name, when })} className="btn-secondary" disabled={useSession.isPending} onClick={() => useSession.mutate(item)} type="button">{t("finance.billable.useSession")}</button> : null}
                  <span className="tabular-number ml-auto min-w-28 text-right font-bold">{item.price === null ? t("finance.billable.noPrice") : book.money(item.price)}</span>
                </li>
              );
            })}
          </ul>
        </>
      ) : null}
      {picked.length ? (
        <form
          aria-label={t("finance.billable.charge")}
          className="surface-card sticky bottom-4 flex flex-wrap items-end gap-4 p-4"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            charge.mutate({ patient_id: patient!, payer_name: null, due_on: due, lines: picked.map((item) => ({ appointment_id: item.appointment_id })) });
          }}
        >
          <p className="mr-auto text-sm" role="status">
            {t("finance.billable.picked", { count: picked.length, name: picked[0].patient_name })}
            <strong className="tabular-number block text-xl">{book.money(picked.reduce((total, item) => total + item.price!, 0))}</strong>
          </p>
          <DayField label={t("finance.dueOn")} min={book.today} onChange={setDue} value={due} />
          <button className="btn-primary" disabled={charge.isPending} type="submit">{t("finance.billable.charge")}</button>
          <div className="w-full empty:hidden"><Problem error={charge.error} /></div>
        </form>
      ) : null}
      {made ? <ChargeDialog id={made} onClose={() => setMade(null)} /> : null}
    </div>
  );
}
