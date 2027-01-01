import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../../context/AuthContext";
import { useKeyed } from "../../hooks/useKeyed";
import { currentLocale } from "../../i18n";
import { billingErrorMessage, cancelSubscription, changePlan, fetchSubscription, openCheckout, openInvoicePage, refreshSubscription, resumeSubscription } from "../../services/billing";
import type { BillingInterval, BillingPrice, PlanOption, Subscription, SubscriptionState } from "../../types/billing";
import { formatMoney } from "../../utils/money";
import { formatDay } from "../../utils/zonedTime";
import LoadingState from "../LoadingState";
import Badge from "../ui/Badge";
import StatusPanel from "../ui/StatusPanel";

const TONES = { trialing: "info", active: "success", past_due: "warning", unpaid: "danger", paused: "warning", canceled: "neutral", incomplete: "warning", incomplete_expired: "neutral" } as const;
const LIVE = ["trialing", "active", "past_due", "unpaid", "paused"];
const day = (value: string) => formatDay(value, currentLocale(), { dateStyle: "long" });
const list = (items: string[]) => new Intl.ListFormat(currentLocale()).format(items);

/** O que a organização paga ao Prescripta. O que ela cobra dos pacientes fica no Financeiro. */
export default function SubscriptionPanel() {
  const { t } = useTranslation();
  const query = useQuery({ queryKey: ["subscription"], queryFn: fetchSubscription });
  return (
    <section aria-labelledby="subscription" className="surface-card grid gap-5 p-4 sm:p-5">
      <div>
        <h2 className="text-lg font-bold" id="subscription">{t("billing.title")}</h2>
        <p className="mt-1 max-w-[72ch] text-sm text-slate-600">{t("billing.description")}</p>
      </div>
      {query.isPending ? <LoadingState /> : null}
      {query.isError ? <p className="field-error" role="alert">{billingErrorMessage(query.error)}</p> : null}
      {query.data ? <Content data={query.data} /> : null}
    </section>
  );
}

function Content({ data }: { data: Subscription }) {
  const { t } = useTranslation();
  const { refresh } = useAuth();
  const navigate = useNavigate();
  const client = useQueryClient();
  const current = data.subscription;
  const live = Boolean(current && LIVE.includes(current.status));
  const [interval, setInterval] = useState<BillingInterval>(current?.price.interval ?? "month");
  // Trocar de plano muda os módulos: o menu precisa saber antes do próximo clique.
  const settle = async (fresh: Subscription) => {
    client.setQueryData(["subscription"], fresh);
    await Promise.all([refresh(), client.invalidateQueries({ queryKey: ["organization-plan"] })]);
  };
  const go = (url: string) => { if (url.startsWith("/")) void navigate(url); else window.location.assign(url); };
  // Sem endereço, uma página anterior já tinha sido paga: a assinatura já vale.
  const open = useKeyed(openCheckout, { scope: "subscription", onSuccess: ({ url }) => { if (url) go(url); else void fetchSubscription().then(settle); } });
  const change = useKeyed(changePlan, { scope: "subscription", onSuccess: (fresh) => void settle(fresh) });
  const cancel = useMutation({ mutationFn: cancelSubscription, onSuccess: settle });
  const resume = useMutation({ mutationFn: resumeSubscription, onSuccess: settle });
  const check = useMutation({ mutationFn: refreshSubscription, onSuccess: settle });
  const pay = useMutation({ mutationFn: openInvoicePage, onSuccess: ({ url }) => go(url) });
  const actions = [open, change, cancel, resume, check, pay];
  const problem = actions.find((item) => item.isError)?.error;
  const busy = actions.some((item) => item.isPending);
  const late = live && Boolean(current?.late_since);
  const off = data.provider === "off";
  const choose = (option: PlanOption) => {
    if (!live) return open.mutate(option.id);
    const now = option.interval === current!.price.interval && option.amount > current!.price.amount;
    const question = t(now ? "billing.confirmNow" : "billing.confirmLater", { date: day(current!.period_end), plan: t(`organization.plans.${option.plan}`), price: price(option, t) });
    if (window.confirm(question)) change.mutate(option.id);
  };
  const intervals = (["month", "year"] as const).filter((one) => data.options.some((option) => option.interval === one));
  const shown = data.options.filter((option) => option.interval === (intervals.includes(interval) ? interval : intervals[0]));
  return (
    <>
      {data.provider === "simulated" ? <StatusPanel title={t("billing.simulated")} tone="info">{t("billing.simulatedHint")}</StatusPanel> : null}
      {data.provider === "stripe" ? <StatusPanel title={t("billing.testMode")} tone="warning">{t("billing.testModeHint")}</StatusPanel> : null}
      {current ? <Current current={current} /> : <p>{t("billing.none")}</p>}
      {data.waiting_checkout && !live ? (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <p className="font-bold">{t("billing.waiting")}</p>
          <button className="btn-secondary" onClick={() => go(data.waiting_checkout!)} type="button">{t("billing.continue")}</button>
          <button className="btn-secondary" disabled={busy} onClick={() => check.mutate()} type="button">{t("billing.check")}</button>
        </div>
      ) : null}
      {problem ? <p className="field-error" role="alert">{billingErrorMessage(problem)}</p> : null}
      {live && !off ? (
        <div className="flex flex-wrap gap-3">
          {late ? <button className="btn-primary" disabled={busy} onClick={() => pay.mutate()} type="button">{t("billing.payInvoice")}</button> : null}
          {current!.pending_price ? <button className="btn-secondary" disabled={busy} onClick={() => change.mutate(current!.price.id)} type="button">{t("billing.keepPlan")}</button> : null}
          {current!.cancelling
            ? <button className="btn-primary" disabled={busy} onClick={() => resume.mutate()} type="button">{t("billing.resume")}</button>
            : <button className="btn-secondary" disabled={busy} onClick={() => { if (window.confirm(t(late ? "billing.confirmEnd" : "billing.confirmCancel", { date: day((late && current!.writes_until) || current!.period_end) }))) cancel.mutate(); }} type="button">{t("billing.cancel")}</button>}
        </div>
      ) : null}

      {off ? <p className="text-sm">{t("billing.off")}</p> : data.options.length ? (
        <div className="grid gap-4 border-t border-slate-200 pt-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <h3 className="font-bold">{t(live ? "billing.changePlan" : "billing.choosePlan")}</h3>
            {intervals.length > 1 ? (
              <fieldset className="flex gap-4 text-sm">
                <legend className="sr-only">{t("billing.interval")}</legend>
                {intervals.map((one) => <label className="flex min-h-11 items-center gap-2" key={one}><input checked={interval === one} name="interval" onChange={() => setInterval(one)} type="radio" />{t(`billing.intervals.${one}`)}</label>)}
              </fieldset>
            ) : null}
          </div>
          <ul className="divide-y divide-slate-200 border-y border-slate-200">
            {shown.map((option) => (
              <li className="grid gap-3 py-4 text-sm sm:grid-cols-[1fr_auto] sm:items-center" key={option.id}>
                <div className="grid gap-1">
                  <p className="font-bold">{t(`organization.plans.${option.plan}`)}</p>
                  <p className="tabular-number text-lg font-bold">{price(option, t)}</p>
                  {!live && data.trial_available && option.trial_days ? <p>{t("billing.trial", { count: option.trial_days })}</p> : null}
                  {option.loses.length ? <p>{t("billing.loses", { modules: list(option.loses.map((module) => t(`organization.modules.${module}`))) })}</p> : null}
                  {option.over.length ? <p className="font-bold">{t("billing.over", { limits: list(option.over.map((limit) => t(`organization.limits.${limit}`))) })}</p> : null}
                </div>
                {option.current ? <Badge tone="success">{t("billing.current")}</Badge> : (
                  <button aria-label={t("billing.chooseOf", { action: t(live ? "billing.change" : "billing.choose"), plan: t(`organization.plans.${option.plan}`), price: price(option, t) })} className="btn-secondary" disabled={busy || Boolean(current?.cancelling && live)} onClick={() => choose(option)} type="button">{t(live ? "billing.change" : "billing.choose")}</button>
                )}
              </li>
            ))}
          </ul>
          <p className="field-hint">{t("billing.nothingLost")}</p>
        </div>
      ) : <p className="text-sm">{t("billing.noPrices")}</p>}

      {data.invoices.length ? (
        <details>
          <summary className="flex min-h-11 cursor-pointer items-center font-bold text-ocean">{t("billing.invoices", { count: data.invoices.length })}</summary>
          <ul className="divide-y divide-slate-200 border-y border-slate-200 text-sm">
            {data.invoices.map((invoice) => (
              <li className="flex flex-wrap justify-between gap-3 py-2" key={invoice.id}>
                <span>{day(invoice.issued_on)}</span><span>{t(`billing.invoiceStatuses.${invoice.status}`)}</span>
                <span className="tabular-number font-bold">{formatMoney(invoice.amount, invoice.currency)}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </>
  );
}

const price = (item: Pick<BillingPrice, "amount" | "currency" | "interval">, t: ReturnType<typeof useTranslation>["t"]) =>
  t(`billing.per.${item.interval}`, { amount: formatMoney(item.amount, item.currency) });

function Current({ current }: { current: SubscriptionState }) {
  const { t } = useTranslation();
  const ended = !LIVE.includes(current.status);
  return (
    <div className="grid gap-2 text-sm">
      <p className="flex flex-wrap items-center gap-3 text-base"><strong>{t(`organization.plans.${current.price.plan}`)}</strong><span className="tabular-number">{price(current.price, t)}</span><Badge tone={TONES[current.status]}>{t(`billing.statuses.${current.status}`)}</Badge></p>
      <p>{t(ended ? "billing.endedOn" : current.cancelling ? "billing.endsOn" : "billing.renewsOn", { date: day(current.period_end) })}</p>
      {current.pending_price ? <p className="font-bold">{t("billing.pending", { plan: t(`organization.plans.${current.pending_price.plan}`), date: day(current.period_end) })}</p> : null}
      {!ended && !current.cancelling && current.writes_until ? <StatusPanel title={t(current.late_since ? "billing.late" : "billing.unconfirmed")} tone="warning">{t("billing.writesUntil", { date: day(current.writes_until) })}</StatusPanel> : null}
    </div>
  );
}
