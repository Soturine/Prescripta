import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { fetchClinicSetup } from "../../services/clinic";
import { fetchPrices, saveFinanceCurrency, setPrice } from "../../services/finance";
import { CURRENCIES, type Currency, type FinanceSettings, type PriceWrite } from "../../types/finance";
import FormField from "../FormField";
import LoadingState from "../LoadingState";
import { DayField, MoneyField, Problem } from "./fields";
import { day, useBook } from "./useBook";

/** Preço tem data de início: mudar hoje não muda o que já foi cobrado nem o atendimento de ontem. */
export default function Prices() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const book = useBook();
  const setup = useQuery({ queryKey: ["clinic", "setup"], queryFn: fetchClinicSetup });
  const prices = useQuery({ queryKey: ["finance", "prices"], queryFn: fetchPrices });
  const [form, setForm] = useState({ service: "", amount: "", from: book.today });
  const [wrong, setWrong] = useState(false);
  const save = useMutation({
    mutationFn: (payload: PriceWrite) => setPrice(payload),
    onSuccess: () => setForm({ ...form, amount: "" }),
    onSettled: () => client.invalidateQueries({ queryKey: ["finance"] }),
  });
  const change = (next: Partial<typeof form>) => { setWrong(false); save.reset(); setForm({ ...form, ...next }); };
  const send = (event: FormEvent) => {
    event.preventDefault();
    const amount = book.parse(form.amount);
    if (amount === null) return setWrong(true);
    save.mutate({ service_id: Number(form.service), amount, valid_from: form.from });
  };
  return (
    <div className="grid gap-8">
      <section className="grid gap-4">
        <p className="max-w-[72ch] text-sm">{t("finance.prices.how")}</p>
        <form className="grid items-start gap-4 sm:grid-cols-2 lg:grid-cols-4" onSubmit={send}>
          <FormField label={t("finance.service")}>
            <select className="field" onChange={(event) => change({ service: event.target.value })} required value={form.service}>
              <option value="">{t("finance.choose")}</option>
              {setup.data?.services.map((service) => <option key={service.id} value={service.id}>{service.name}</option>)}
            </select>
          </FormField>
          <MoneyField label={t("finance.unitAmount")} onChange={(amount) => change({ amount })} value={form.amount} wrong={wrong} />
          <DayField label={t("finance.validFrom")} onChange={(from) => change({ from })} value={form.from} />
          <button className="btn-primary self-end" disabled={save.isPending} type="submit">{t("finance.prices.save")}</button>
        </form>
        <Problem error={save.error ?? prices.error} />
        {prices.isPending ? <LoadingState /> : null}
        {prices.data?.length ? (
          <div className="table-shell overflow-x-auto" tabIndex={0}>
            <table className="data-table">
              <caption className="sr-only">{t("finance.tabs.prices")}</caption>
              <thead><tr><th scope="col">{t("finance.service")}</th><th scope="col">{t("finance.validFrom")}</th><th className="text-right" scope="col">{t("finance.unitAmount")}</th></tr></thead>
              <tbody>{prices.data.map((price) => <tr key={price.id}><td className="font-bold">{price.service_name}</td><td>{day(price.valid_from)}</td><td className="tabular-number text-right">{book.money(price.amount)}</td></tr>)}</tbody>
            </table>
          </div>
        ) : null}
      </section>
      {book.settings ? <CurrencyChoice settings={book.settings} /> : null}
    </div>
  );
}

function CurrencyChoice({ settings }: { settings: FinanceSettings }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [chosen, setChosen] = useState<Currency | null>(null);
  const save = useMutation({ mutationFn: saveFinanceCurrency, onSuccess: () => setChosen(null), onSettled: () => client.invalidateQueries({ queryKey: ["finance"] }) });
  const next = chosen && chosen !== settings.currency ? chosen : null;
  return (
    <section className="grid max-w-sm gap-4">
      <FormField hint={t(settings.currency_locked ? "finance.prices.currencyLocked" : "finance.prices.currencyHint")} label={t("finance.prices.currency")}>
        <select className="field" disabled={settings.currency_locked || save.isPending} onChange={(event) => { save.reset(); setChosen(event.target.value as Currency); }} value={next ?? settings.currency}>
          {CURRENCIES.map((currency) => <option key={currency} value={currency}>{t(`finance.currencies.${currency}`)}</option>)}
        </select>
      </FormField>
      {next ? (
        <div className="grid gap-3">
          <p className="text-sm font-bold">{t("finance.prices.currencyClears")}</p>
          <div className="flex flex-wrap gap-2">
            <button className="btn-primary" disabled={save.isPending} onClick={() => save.mutate(next)} type="button">{t("finance.prices.currencyChange")}</button>
            <button className="btn-secondary" onClick={() => setChosen(null)} type="button">{t("common.cancel")}</button>
          </div>
        </div>
      ) : null}
      <Problem error={save.error} />
    </section>
  );
}
