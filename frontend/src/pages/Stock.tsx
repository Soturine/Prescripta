import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import EmptyState from "../components/EmptyState";
import FormField from "../components/FormField";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import ItemDialog from "../components/stock/ItemDialog";
import ItemForm from "../components/stock/ItemForm";
import Badge from "../components/ui/Badge";
import Modal from "../components/ui/Modal";
import { useAuth } from "../context/AuthContext";
import { currentLocale } from "../i18n";
import { fetchStock, stockErrorMessage } from "../services/stock";
import { STOCK_FILTERS, type StockFilter } from "../types/stock";

/** Insumos da clínica: luvas, gaze, material de escritório. Medicamento prescrito é outro cadastro. */
export default function Stock() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const [search, setSearch] = useState("");
  const [show, setShow] = useState<StockFilter | "">("");
  const [adding, setAdding] = useState(false);
  const [openedId, setOpenedId] = useState<number | null>(null);
  const query = useQuery({ queryKey: ["stock", "items", search, show], queryFn: () => fetchStock(search, show || undefined), placeholderData: keepPreviousData });
  const number = new Intl.NumberFormat(currentLocale());
  return (
    <div className="grid gap-6">
      <PageHeader
        actions={can("stock.manage") ? <button className="btn-primary" onClick={() => setAdding(true)} type="button">{t("stock.new")}</button> : undefined}
        description={t("stock.description")} title={t("stock.title")}
      />
      <div className="flex flex-wrap items-end gap-4">
        <div className="min-w-0 flex-1 basis-64"><FormField label={t("stock.search")}><input className="field" maxLength={100} onChange={(event) => setSearch(event.target.value)} type="search" value={search} /></FormField></div>
        <FormField label={t("stock.show")}>
          <select className="field" onChange={(event) => setShow(event.target.value as StockFilter | "")} value={show}>
            <option value="">{t("stock.filters.all")}</option>
            {STOCK_FILTERS.map((filter) => <option key={filter} value={filter}>{t(`stock.filters.${filter}`)}</option>)}
          </select>
        </FormField>
      </div>
      {query.isPending ? <LoadingState /> : null}
      {query.isError ? <p className="field-error" role="alert">{stockErrorMessage(query.error)}</p> : null}
      {query.data?.length === 0 ? <EmptyState description={search || show ? undefined : t("stock.emptyHint")} title={t(search || show ? "stock.noMatch" : "stock.empty")} /> : null}
      {query.data?.length ? (
        <div className="table-shell overflow-x-auto" tabIndex={0}>
          <table className="data-table max-sm:[&_td]:px-2 max-sm:[&_th]:px-2">
            <caption className="sr-only">{t("stock.title")}</caption>
            <thead><tr><th scope="col">{t("stock.item")}</th><th scope="col">{t("stock.situation")}</th><th className="text-right" scope="col">{t("stock.available")}</th><th className="text-right max-sm:hidden" scope="col">{t("stock.minimum")}</th></tr></thead>
            <tbody className="[&_td]:align-middle">
              {query.data.map((item) => (
                <tr key={item.id}>
                  <td>
                    <button className="min-h-11 text-left font-bold text-ocean underline" onClick={() => setOpenedId(item.id)} type="button">{item.name}</button>
                    <span className="block text-slate-600">{item.sku}</span>
                  </td>
                  <td>
                    <span className="flex flex-wrap gap-2">
                      {item.archived ? <Badge>{t("stock.archived")}</Badge> : null}
                      {item.low ? <Badge tone="warning">{t("stock.low")}</Badge> : null}
                      {item.expired ? <Badge tone="danger">{t("stock.expiredCount", { quantity: number.format(item.expired) })}</Badge> : null}
                      {item.archived || item.low || item.expired ? null : t("stock.fine")}
                    </span>
                  </td>
                  <td className="tabular-number whitespace-nowrap text-right font-bold">{t("stock.amount", { quantity: number.format(item.available), unit: item.unit })}</td>
                  <td className="tabular-number text-right max-sm:hidden">{number.format(item.minimum)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {adding ? <Modal onClose={() => setAdding(false)} open title={t("stock.new")}><ItemForm onSaved={(item) => { setAdding(false); setOpenedId(item.id); }} /></Modal> : null}
      {openedId ? <ItemDialog id={openedId} known={query.data?.find((item) => item.id === openedId)} onClose={() => setOpenedId(null)} /> : null}
    </div>
  );
}
