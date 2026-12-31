import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../../context/AuthContext";
import { useKeyed } from "../../hooks/useKeyed";
import { currentLocale } from "../../i18n";
import { countStock, discardStock, enterStock, fetchMovements, stockErrorMessage, takeFromStock, undoMovement } from "../../services/stock";
import type { StockItem } from "../../types/stock";
import { formatDateTime } from "../../utils/formatters";
import { formatDay } from "../../utils/zonedTime";
import FormField from "../FormField";
import ReasonAction from "../ReasonAction";
import Badge from "../ui/Badge";
import Modal from "../ui/Modal";
import Tabs from "../ui/Tabs";
import ItemForm from "./ItemForm";

type Act = "exit" | "entry" | "discard" | "count" | "edit";
type Form = { act: Act; quantity: string; lot: string; expires: string; lotId: string; reason: string };
const EMPTY = { quantity: "", lot: "", expires: "", lotId: "", reason: "" };

const send = (id: number) => ({ act, quantity, lot, expires, lotId, reason }: Form, key: string) => {
  const amount = Number(quantity);
  if (act === "entry") return enterStock(id, { lot, expires_on: expires || null, quantity: amount }, key);
  if (act === "discard") return discardStock(id, { lot_id: Number(lotId), quantity: amount, reason }, key);
  if (act === "count") return countStock(id, { lot_id: Number(lotId), counted: amount, reason }, key);
  return takeFromStock(id, { quantity: amount, reason: reason || null }, key);
};

/** `known` some da lista quando o filtro deixa de valer; a última resposta mantém a ficha aberta. */
export default function ItemDialog({ id, known, onClose }: { id: number; known?: StockItem; onClose: () => void }) {
  const { t } = useTranslation();
  const { can } = useAuth();
  const manages = can("stock.manage");
  // A resposta de um movimento vale até a lista ser lida de novo.
  const [saved, setAnswer] = useState<{ item?: StockItem; over?: StockItem }>({ item: known });
  const setSaved = (item: StockItem) => setAnswer({ item, over: known });
  const [form, setForm] = useState<Form>({ act: "exit", ...EMPTY });
  const move = useKeyed(send(id), { scope: "stock", onSuccess: (item) => { setSaved(item); setForm({ act: form.act, ...EMPTY }); } });
  const item = known && saved.over !== known ? known : saved.item;
  if (!item) return null;
  const change = (next: Partial<Form>) => { move.reset(); setForm({ ...form, ...next }); };
  const acts: Act[] = manages ? ["exit", "entry", "discard", "count", "edit"] : ["exit"];
  const number = new Intl.NumberFormat(currentLocale());
  const lots = item.lots.filter((lot) => lot.quantity > 0 || form.act === "count");
  const perLot = form.act === "discard" || form.act === "count";
  return (
    <Modal description={item.sku} onClose={onClose} open title={item.name}>
      <div className="grid gap-6">
        <div>
          <p className="tabular-number text-2xl font-bold">{t("stock.amount", { quantity: number.format(item.available), unit: item.unit })}</p>
          <div className="mt-2 flex flex-wrap gap-2 empty:hidden">
            {item.low ? <Badge tone="warning">{t("stock.low")}</Badge> : null}
            {item.expired ? <Badge tone="danger">{t("stock.expiredCount", { quantity: number.format(item.expired) })}</Badge> : null}
          </div>
        </div>
        {item.lots.some((lot) => lot.quantity > 0) ? (
          <table className="w-full text-left text-sm">
            <caption className="mb-2 text-left font-bold">{t("stock.lots")}</caption>
            <thead><tr className="border-b border-slate-200"><th className="py-2 font-bold" scope="col">{t("stock.lot")}</th><th className="py-2 font-bold" scope="col">{t("stock.expires")}</th><th className="py-2 text-right font-bold" scope="col">{t("stock.quantity")}</th></tr></thead>
            <tbody>
              {item.lots.filter((lot) => lot.quantity > 0).map((lot) => (
                <tr className="border-b border-slate-200" key={lot.id}>
                  <td className="py-2">{lot.code}</td>
                  <td className={lot.expired ? "py-2 font-bold text-danger" : "py-2"}>{lot.expires_on ? t(lot.expired ? "stock.expiredOn" : "stock.onDay", { date: formatDay(lot.expires_on, currentLocale(), { dateStyle: "short" }) }) : t("stock.noExpiry")}</td>
                  <td className="tabular-number py-2 text-right">{number.format(lot.quantity)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}

        <div className="grid gap-4">
          {acts.length > 1 ? <Tabs label={t("stock.actions")} onChange={(act) => { move.reset(); setForm({ act: act as Act, ...EMPTY }); }} options={acts.map((act) => ({ id: act, label: t(`stock.acts.${act}`) }))} value={form.act} /> : null}
          {form.act === "edit" ? <ItemForm item={item} key={item.id} onSaved={setSaved} /> : (
            <form className="grid gap-4 sm:grid-cols-2" onSubmit={(event: FormEvent) => { event.preventDefault(); move.mutate(form); }}>
              <p className="text-sm sm:col-span-2">{t(`stock.hints.${form.act}`)}</p>
              {form.act === "entry" ? (
                <>
                  <FormField label={t("stock.lot")}><input autoComplete="off" className="field" maxLength={40} onChange={(event) => change({ lot: event.target.value })} required value={form.lot} /></FormField>
                  <FormField hint={t("stock.expiresHint")} label={t("stock.expires")}><input className="field" onChange={(event) => change({ expires: event.target.value })} type="date" value={form.expires} /></FormField>
                </>
              ) : null}
              {perLot ? (
                <FormField label={t("stock.lot")}>
                  <select className="field" onChange={(event) => change({ lotId: event.target.value })} required value={form.lotId}>
                    <option value="">{t("stock.choose")}</option>
                    {lots.map((lot) => <option key={lot.id} value={lot.id}>{t("stock.lotOption", { code: lot.code, quantity: number.format(lot.quantity) })}</option>)}
                  </select>
                </FormField>
              ) : null}
              <FormField label={t(form.act === "count" ? "stock.counted" : "stock.quantity")}><input className="field" max={1_000_000} min={form.act === "count" ? 0 : 1} onChange={(event) => change({ quantity: event.target.value })} required type="number" value={form.quantity} /></FormField>
              {form.act === "entry" ? null : <FormField label={t(perLot ? "stock.reason" : "stock.reasonOptional")}><input className="field" maxLength={200} minLength={3} onChange={(event) => change({ reason: event.target.value })} required={perLot} value={form.reason} /></FormField>}
              <div className="grid gap-3 sm:col-span-2">
                {move.isError ? <p className="field-error" role="alert">{stockErrorMessage(move.error)}</p> : null}
                <div className="flex flex-wrap items-center gap-3">
                  <button className="btn-primary" disabled={move.isPending} type="submit">{t(`stock.submit.${form.act}`)}</button>
                  <span aria-live="polite" className="text-sm">{move.isSuccess ? t("stock.saved") : null}</span>
                </div>
              </div>
            </form>
          )}
        </div>
        <Movements itemId={id} manages={manages} onUndone={setSaved} />
      </div>
    </Modal>
  );
}

function Movements({ itemId, manages, onUndone }: { itemId: number; manages: boolean; onUndone: (item: StockItem) => void }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["stock", "movements", itemId], queryFn: () => fetchMovements(itemId) });
  const undo = useMutation({
    mutationFn: ({ id, reason }: { id: number; reason: string }) => undoMovement(id, reason),
    onSuccess: onUndone,
    onSettled: () => client.invalidateQueries({ queryKey: ["stock"] }),
  });
  const number = new Intl.NumberFormat(currentLocale(), { signDisplay: "exceptZero" });
  if (!query.data?.length) return null;
  return (
    <section aria-labelledby="stock-moves">
      <h3 className="mb-2 font-bold" id="stock-moves">{t("stock.history")}</h3>
      <ol className="divide-y divide-slate-200 border-y border-slate-200 text-sm">
        {query.data.map((item) => (
          <li className="flex items-start justify-between gap-4 py-3" key={item.id}>
            <div className="min-w-0">
              <p className="font-bold">{t("stock.move", { what: t(`stock.kinds.${item.kind}`), lot: item.lot })}</p>
              <p className="text-slate-600">{t("stock.moveBy", { date: formatDateTime(item.created_at), name: item.author_name })}</p>
              {item.reason ? <p>{t("common.reasonGiven", { reason: item.reason })}</p> : null}
              {manages && item.kind !== "undo" && !item.undone ? (
                <div className="mt-2">
                  <ReasonAction
                    about={t("stock.undoOf", { what: t(`stock.kinds.${item.kind}`), lot: item.lot, quantity: number.format(item.quantity) })} busy={undo.isPending}
                    error={undo.isError && undo.variables.id === item.id ? stockErrorMessage(undo.error) : null} label={t("stock.undo")} onSend={(reason, done) => undo.mutate({ id: item.id, reason }, { onSuccess: done })}
                  />
                </div>
              ) : null}
              {item.undone ? <p className="font-bold">{t("stock.wasUndone")}</p> : null}
            </div>
            <span className={`tabular-number shrink-0 font-bold ${item.quantity < 0 ? "text-danger" : ""}`}>{number.format(item.quantity)}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
