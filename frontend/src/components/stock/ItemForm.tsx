import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { saveStockItem, stockErrorMessage } from "../../services/stock";
import type { StockItem } from "../../types/stock";
import FormField from "../FormField";

export default function ItemForm({ item, onSaved }: { item?: StockItem; onSaved: (item: StockItem) => void }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [form, setForm] = useState({ sku: item?.sku ?? "", name: item?.name ?? "", unit: item?.unit ?? "", minimum: String(item?.minimum ?? 0), archived: item?.archived ?? false });
  const save = useMutation({
    mutationFn: () => saveStockItem({ ...form, minimum: Number(form.minimum) }, item?.id),
    onSuccess: onSaved,
    onSettled: () => client.invalidateQueries({ queryKey: ["stock"] }),
  });
  const change = (next: Partial<typeof form>) => { save.reset(); setForm({ ...form, ...next }); };
  return (
    <form className="grid gap-4 sm:grid-cols-2" onSubmit={(event: FormEvent) => { event.preventDefault(); save.mutate(); }}>
      <FormField label={t("stock.name")}><input className="field" maxLength={160} minLength={2} onChange={(event) => change({ name: event.target.value })} required value={form.name} /></FormField>
      <FormField hint={t("stock.skuHint")} label={t("stock.sku")}><input autoComplete="off" className="field" maxLength={40} onChange={(event) => change({ sku: event.target.value })} required value={form.sku} /></FormField>
      <FormField hint={t("stock.unitHint")} label={t("stock.unit")}><input className="field" maxLength={20} onChange={(event) => change({ unit: event.target.value })} required value={form.unit} /></FormField>
      <FormField hint={t("stock.minimumHint")} label={t("stock.minimum")}><input className="field" max={1_000_000} min={0} onChange={(event) => change({ minimum: event.target.value })} required type="number" value={form.minimum} /></FormField>
      {item ? <label className="flex min-h-11 items-center gap-3 text-sm sm:col-span-2"><input checked={form.archived} onChange={(event) => change({ archived: event.target.checked })} type="checkbox" />{t("stock.archive")}</label> : null}
      <div className="grid gap-3 sm:col-span-2">
        {save.isError ? <p className="field-error" role="alert">{stockErrorMessage(save.error)}</p> : null}
        <button className="btn-primary justify-self-start" disabled={save.isPending} type="submit">{t("stock.save")}</button>
      </div>
    </form>
  );
}
