import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { currentLocale } from "../../i18n";
import {
  addPlanPrice, advanceSimulated, billingErrorMessage, fetchBillingEvents, fetchPlanPrices, fetchSubscriptions, reconcileBilling, retirePlanPrice,
} from "../../services/billing";
import type { BillingInterval, BillingPriceCreate, Outcome } from "../../types/billing";
import { CURRENCIES, type Currency } from "../../types/finance";
import type { Plan } from "../../types/organization";
import { formatDateTime } from "../../utils/formatters";
import { formatMoney, moneyText, parseMoney } from "../../utils/money";
import { formatDay } from "../../utils/zonedTime";
import FormField from "../FormField";
import Badge from "../ui/Badge";

const Failure = ({ error }: { error: unknown }) => (error ? <p className="field-error" role="alert">{billingErrorMessage(error)}</p> : null);

/** Preços, assinaturas e avisos do fornecedor. Quem opera a instalação não vê nada clínico daqui. */
export default function PlatformBilling({ plans }: { plans: Plan[] }) {
  return <div className="grid gap-10"><Prices plans={plans} /><Subscriptions /><Events /></div>;
}

function Prices({ plans }: { plans: Plan[] }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["platform-billing", "prices"], queryFn: fetchPlanPrices });
  const [form, setForm] = useState({ plan: "clinic", interval: "month" as BillingInterval, currency: "BRL" as Currency, amount: "", trial: "0" });
  const [wrong, setWrong] = useState(false);
  const after = { onSettled: () => client.invalidateQueries({ queryKey: ["platform-billing"] }) };
  const add = useMutation({ mutationFn: (payload: BillingPriceCreate) => addPlanPrice(payload), onSuccess: () => setForm({ ...form, amount: "" }), ...after });
  const retire = useMutation({ mutationFn: retirePlanPrice, ...after });
  const change = (next: Partial<typeof form>) => { setWrong(false); add.reset(); setForm({ ...form, ...next }); };
  const send = (event: FormEvent) => {
    event.preventDefault();
    const amount = parseMoney(form.amount, form.currency);
    if (!amount) return setWrong(true);
    add.mutate({ plan: form.plan, interval: form.interval, currency: form.currency, amount, trial_days: Number(form.trial) });
  };
  const current = query.data?.filter((price) => !price.retired) ?? [];
  return (
    <section aria-labelledby="billing-prices" className="grid gap-4">
      <div><h2 className="text-lg font-bold" id="billing-prices">{t("billing.platform.prices")}</h2><p className="mt-1 max-w-[72ch] text-sm">{t("billing.platform.pricesHint")}</p></div>
      <Failure error={query.error ?? retire.error} />
      {query.data && !current.length ? <p>{t("billing.platform.noPrices")}</p> : null}
      <ul className="divide-y divide-slate-200 border-y border-slate-200 text-sm empty:hidden">
        {current.map((price) => {
          const name = `${t(`organization.plans.${price.plan}`)}, ${t(`billing.per.${price.interval}`, { amount: formatMoney(price.amount, price.currency) })}`;
          return (
            <li className="flex flex-wrap items-center justify-between gap-3 py-3" key={price.id}>
              <span><strong className="block">{name}</strong>{price.trial_days ? t("billing.trial", { count: price.trial_days }) : t("billing.platform.noTrial")}</span>
              <button aria-label={t("billing.platform.retireOf", { name })} className="btn-secondary" disabled={retire.isPending} onClick={() => { if (window.confirm(t("billing.platform.confirmRetire", { name }))) retire.mutate(price.id); }} type="button">{t("billing.platform.retire")}</button>
            </li>
          );
        })}
      </ul>
      <form className="grid items-start gap-4 sm:grid-cols-2 lg:grid-cols-6" onSubmit={send}>
        <FormField label={t("organization.plan")}>
          <select className="field" onChange={(event) => change({ plan: event.target.value })} value={form.plan}>{plans.map((plan) => <option key={plan.code} value={plan.code}>{t(`organization.plans.${plan.code}`)}</option>)}</select>
        </FormField>
        <FormField label={t("billing.interval")}>
          <select className="field" onChange={(event) => change({ interval: event.target.value as BillingInterval })} value={form.interval}>{(["month", "year"] as const).map((one) => <option key={one} value={one}>{t(`billing.intervals.${one}`)}</option>)}</select>
        </FormField>
        <FormField label={t("finance.prices.currency")}>
          <select className="field" onChange={(event) => change({ currency: event.target.value as Currency })} value={form.currency}>{CURRENCIES.map((one) => <option key={one}>{one}</option>)}</select>
        </FormField>
        <FormField error={wrong ? t("finance.amountFormat", { example: moneyText(123456, form.currency) }) : undefined} label={t("finance.amount")}><input className="field tabular-number text-right" inputMode="decimal" maxLength={20} onChange={(event) => change({ amount: event.target.value })} required value={form.amount} /></FormField>
        <FormField label={t("billing.platform.trialDays")}><input className="field" max={90} min={0} onChange={(event) => change({ trial: event.target.value })} required type="number" value={form.trial} /></FormField>
        <button className="btn-primary self-end" disabled={add.isPending} type="submit">{t("billing.platform.add")}</button>
      </form>
      <Failure error={add.error} />
    </section>
  );
}

function Subscriptions() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["platform-billing", "subscriptions"], queryFn: fetchSubscriptions });
  const after = { onSettled: () => Promise.all([client.invalidateQueries({ queryKey: ["platform-billing"] }), client.invalidateQueries({ queryKey: ["platform-organizations"] })]) };
  const reconcile = useMutation({ mutationFn: reconcileBilling, ...after });
  const advance = useMutation({ mutationFn: ({ id, outcome }: { id: string; outcome: Outcome }) => advanceSimulated(id, outcome), ...after });
  return (
    <section aria-labelledby="billing-subscriptions" className="grid gap-4">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div><h2 className="text-lg font-bold" id="billing-subscriptions">{t("billing.platform.subscriptions")}</h2><p className="mt-1 max-w-[72ch] text-sm">{t("billing.platform.reconcileHint")}</p></div>
        <button className="btn-secondary" disabled={reconcile.isPending} onClick={() => reconcile.mutate()} type="button">{t("billing.platform.reconcile")}</button>
      </div>
      <p aria-live="polite" className="text-sm font-bold empty:hidden">{reconcile.data ? t("billing.platform.reconciled", reconcile.data) : null}</p>
      <Failure error={query.error ?? reconcile.error ?? advance.error} />
      {query.data?.length === 0 ? <p>{t("billing.platform.noSubscriptions")}</p> : null}
      <ul className="divide-y divide-slate-200 border-y border-slate-200 text-sm empty:hidden">
        {query.data?.map((item) => (
          <li className="flex flex-wrap items-center justify-between gap-3 py-3" key={item.institution_id}>
            <div className="grid gap-1">
              <strong>{item.institution_name}</strong>
              <span>{t(`organization.plans.${item.price.plan}`)}, {t(`billing.per.${item.price.interval}`, { amount: formatMoney(item.price.amount, item.price.currency) })}</span>
              <span>{t(item.cancelling ? "billing.endsOn" : "billing.renewsOn", { date: formatDay(item.period_end, currentLocale(), { dateStyle: "short" }) })}</span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={item.status === "active" || item.status === "trialing" ? "success" : "warning"}>{t(`billing.statuses.${item.status}`)}</Badge>
              {(["paid", "declined"] as const).map((outcome) => <button aria-label={t("billing.platform.advanceOf", { name: item.institution_name, action: t(`billing.platform.advance.${outcome}`) })} className="btn-secondary" disabled={advance.isPending} key={outcome} onClick={() => advance.mutate({ id: item.institution_id, outcome })} type="button">{t(`billing.platform.advance.${outcome}`)}</button>)}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Events() {
  const { t } = useTranslation();
  const query = useQuery({ queryKey: ["platform-billing", "events"], queryFn: fetchBillingEvents });
  return (
    <section aria-labelledby="billing-events" className="grid gap-4">
      <div><h2 className="text-lg font-bold" id="billing-events">{t("billing.platform.events")}</h2><p className="mt-1 max-w-[72ch] text-sm">{t("billing.platform.eventsHint")}</p></div>
      <Failure error={query.error} />
      {query.data?.length === 0 ? <p>{t("billing.platform.noEvents")}</p> : null}
      <ul className="divide-y divide-slate-200 border-y border-slate-200 text-sm empty:hidden">
        {query.data?.map((event) => (
          <li className="flex flex-wrap items-center justify-between gap-3 py-3" key={event.id}>
            <span><code>{event.kind}</code><span className="block text-slate-600">{formatDateTime(event.received_at)}</span></span>
            <span className="flex flex-wrap items-center gap-2">
              {event.repeats ? <span>{t("billing.platform.repeats", { count: event.repeats })}</span> : null}
              <Badge tone={event.problem ? "warning" : event.handled_at ? "success" : "neutral"}>{t(event.problem ? `billing.platform.problems.${event.problem}` : event.handled_at ? "billing.platform.eventDone" : "billing.platform.eventWaiting")}</Badge>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
