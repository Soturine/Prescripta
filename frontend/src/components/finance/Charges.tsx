import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { fetchCharges } from "../../services/finance";
import { CHARGE_STATES, type ChargeState } from "../../types/finance";
import EmptyState from "../EmptyState";
import FormField from "../FormField";
import LoadingState from "../LoadingState";
import ChargeDialog from "./ChargeDialog";
import { Pager, Problem, StateBadge } from "./fields";
import NewCharge from "./NewCharge";
import { day, useBook } from "./useBook";

export default function Charges() {
  const { t } = useTranslation();
  const book = useBook();
  const [filters, setFilters] = useState<{ state?: ChargeState; q?: string }>({});
  const [page, setPage] = useState(1);
  const [opened, setOpened] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const query = useQuery({ queryKey: ["finance", "charges", page, filters], queryFn: () => fetchCharges(page, filters), placeholderData: keepPreviousData });
  const change = (next: typeof filters) => { setPage(1); setFilters({ ...filters, ...next }); };
  return (
    <div className="grid gap-5">
      <div className="flex flex-wrap items-end gap-4">
        <div className="min-w-0 flex-1 basis-64"><FormField label={t("finance.charges.search")}><input className="field" maxLength={100} onChange={(event) => change({ q: event.target.value || undefined })} type="search" value={filters.q ?? ""} /></FormField></div>
        <FormField label={t("finance.charges.state")}>
          <select className="field" onChange={(event) => change({ state: (event.target.value || undefined) as ChargeState | undefined })} value={filters.state ?? ""}>
            <option value="">{t("finance.charges.all")}</option>
            {CHARGE_STATES.map((state) => <option key={state} value={state}>{t(`finance.states.${state}`)}</option>)}
          </select>
        </FormField>
        <button className="btn-secondary" onClick={() => setAdding(true)} type="button">{t("finance.charges.new")}</button>
      </div>
      {query.isPending ? <LoadingState /> : null}
      <Problem error={query.error} />
      {query.data?.total === 0 ? <EmptyState description={t("finance.charges.emptyHint")} title={t("finance.charges.empty")} /> : null}
      {query.data?.items.length ? (
        <div className="table-shell overflow-x-auto" tabIndex={0}>
          <table className="data-table max-sm:[&_td]:px-2 max-sm:[&_th]:px-2">
            <caption className="sr-only">{t("finance.tabs.charges")}</caption>
            <thead><tr>
              <th scope="col">{t("finance.charges.number")}</th><th scope="col">{t("finance.charges.payer")}</th><th className="max-sm:hidden" scope="col">{t("finance.dueOn")}</th>
              <th scope="col">{t("finance.charges.situation")}</th><th className="text-right" scope="col">{t("finance.left")}</th><th className="text-right max-sm:hidden" scope="col">{t("finance.total")}</th>
            </tr></thead>
            <tbody className="[&_td]:align-middle">
              {query.data.items.map((item) => (
                <tr key={item.id}>
                  <td><button aria-label={t("finance.charges.openOf", { number: item.number, name: item.payer_name })} className="min-h-11 font-bold text-ocean underline" onClick={() => setOpened(item.id)} type="button">{item.number}</button></td>
                  <td className="font-bold">{item.payer_name}</td>
                  <td className="whitespace-nowrap max-sm:hidden">{day(item.due_on)}</td>
                  <td><StateBadge state={item.state} /></td>
                  <td className="tabular-number whitespace-nowrap text-right font-bold">{book.money(item.left)}</td>
                  <td className="tabular-number whitespace-nowrap text-right max-sm:hidden">{book.money(item.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <Pager onChange={setPage} page={page} total={query.data?.total} />
      {adding ? <NewCharge onClose={() => setAdding(false)} onCreated={(id) => { setAdding(false); setOpened(id); }} /> : null}
      {opened ? <ChargeDialog id={opened} onClose={() => setOpened(null)} /> : null}
    </div>
  );
}
