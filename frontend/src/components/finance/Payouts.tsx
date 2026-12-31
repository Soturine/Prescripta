import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useKeyed } from "../../hooks/useKeyed";
import { currentLocale } from "../../i18n";
import { fetchClinicSetup } from "../../services/clinic";
import { createPayout, fetchPayoutRules, fetchPractitioners, previewPayout, setPayoutRule } from "../../services/finance";
import FormField from "../FormField";
import { DayField, Problem } from "./fields";
import PayoutItems from "./PayoutItems";
import { day, useBook } from "./useBook";

const usePractitioners = () => useQuery({ queryKey: ["finance", "practitioners"], queryFn: fetchPractitioners });

/** Primeiro a conta, depois o repasse. Se algo mudar no meio, o servidor pede para conferir de novo. */
export default function Payouts({ onCreated }: { onCreated: (billId: number) => void }) {
  const { t } = useTranslation();
  const book = useBook();
  const people = usePractitioners();
  const [form, setForm] = useState({ person: "", through: book.today, due: book.today });
  const [asked, setAsked] = useState<{ person: number; through: string } | null>(null);
  const preview = useQuery({
    queryKey: ["finance", "payout", asked],
    queryFn: () => previewPayout(asked!.person, asked!.through),
    enabled: asked !== null,
  });
  const create = useKeyed(createPayout, { scope: "finance", onSuccess: (bill) => { setAsked(null); onCreated(bill.id); } });
  const change = (next: Partial<typeof form>) => { create.reset(); if (!next.due) setAsked(null); setForm({ ...form, ...next }); };
  const shown = asked ? preview.data : undefined;
  return (
    <section aria-labelledby="payouts" className="grid gap-5">
      <div>
        <h2 className="text-lg font-bold" id="payouts">{t("finance.payouts.title")}</h2>
        <p className="mt-1 max-w-[72ch] text-sm">{t("finance.payouts.how")}</p>
      </div>
      <form className="flex flex-wrap items-end gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); setAsked({ person: Number(form.person), through: form.through }); }}>
        <div className="min-w-0 flex-1 basis-56">
          <FormField label={t("finance.payouts.person")}>
            <select className="field" onChange={(event) => change({ person: event.target.value })} required value={form.person}>
              <option value="">{t("finance.choose")}</option>
              {people.data?.map((person) => <option key={person.id} value={person.id}>{person.active ? person.name : t("finance.payouts.left", { name: person.name })}</option>)}
            </select>
          </FormField>
        </div>
        <DayField label={t("finance.payouts.through")} max={book.today} onChange={(through) => change({ through })} value={form.through} />
        <button className="btn-secondary" type="submit">{t("finance.payouts.preview")}</button>
      </form>
      <Problem error={asked ? preview.error : null} />
      {shown ? (
        <div className="grid gap-4">
          {shown.without_rule ? <p className="text-sm font-bold">{t("finance.payouts.withoutRule", { count: shown.without_rule })}</p> : null}
          {shown.items.length ? <PayoutItems items={shown.items} /> : <p className="text-sm">{t("finance.payouts.nothing")}</p>}
          {shown.total > 0 ? (
            <form className="flex flex-wrap items-end gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); create.mutate({ practitioner_id: shown.practitioner_id, through: shown.through, due_on: form.due, expected_total: shown.total }); }}>
              <p className="mr-auto text-sm">{t("finance.total")}<strong className="tabular-number block text-xl">{book.money(shown.total)}</strong></p>
              <DayField label={t("finance.dueOn")} min={book.today} onChange={(due) => change({ due })} value={form.due} />
              <button className="btn-primary" disabled={create.isPending} type="submit">{t("finance.payouts.create")}</button>
              <div className="w-full empty:hidden"><Problem error={create.error} /></div>
            </form>
          ) : shown.total < 0 ? <p className="text-sm">{t("finance.payouts.negative", { amount: book.money(-shown.total) })}</p> : null}
        </div>
      ) : null}
      <Rules />
    </section>
  );
}

function Rules() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const book = useBook();
  const people = usePractitioners();
  const setup = useQuery({ queryKey: ["clinic", "setup"], queryFn: fetchClinicSetup });
  const rules = useQuery({ queryKey: ["finance", "payout-rules"], queryFn: fetchPayoutRules });
  const [form, setForm] = useState({ person: "", service: "", percent: "", from: book.today });
  const save = useMutation({
    mutationFn: () => setPayoutRule({ practitioner_id: Number(form.person), service_id: form.service ? Number(form.service) : null, percent: form.percent, valid_from: form.from }),
    onSuccess: () => setForm({ ...form, percent: "" }),
    onSettled: () => client.invalidateQueries({ queryKey: ["finance"] }),
  });
  const change = (next: Partial<typeof form>) => { save.reset(); setForm({ ...form, ...next }); };
  const percent = new Intl.NumberFormat(currentLocale(), { style: "percent", maximumFractionDigits: 2 });
  return (
    <details className="rounded-lg border border-slate-200 px-4">
      <summary className="flex min-h-12 cursor-pointer items-center font-bold text-ocean">{t("finance.payouts.rules", { count: rules.data?.length ?? 0 })}</summary>
      <div className="grid gap-5 pb-4">
        <p className="max-w-[72ch] text-sm">{t("finance.payouts.rulesHint")}</p>
        <ul className="divide-y divide-slate-200 border-y border-slate-200 text-sm empty:hidden">
          {rules.data?.map((rule) => (
            <li className="flex flex-wrap justify-between gap-3 py-2" key={rule.id}>
              <span>{t("finance.payouts.rule", { name: rule.practitioner_name, service: rule.service_name ?? t("finance.payouts.anyService"), date: day(rule.valid_from) })}</span>
              <span className="tabular-number font-bold">{percent.format(Number(rule.percent) / 100)}</span>
            </li>
          ))}
        </ul>
        <form className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" onSubmit={(event: FormEvent) => { event.preventDefault(); save.mutate(); }}>
          <FormField label={t("finance.payouts.person")}>
            <select className="field" onChange={(event) => change({ person: event.target.value })} required value={form.person}>
              <option value="">{t("finance.choose")}</option>
              {people.data?.filter((person) => person.active).map((person) => <option key={person.id} value={person.id}>{person.name}</option>)}
            </select>
          </FormField>
          <FormField label={t("finance.service")}>
            <select className="field" onChange={(event) => change({ service: event.target.value })} value={form.service}>
              <option value="">{t("finance.payouts.anyService")}</option>
              {setup.data?.services.map((service) => <option key={service.id} value={service.id}>{service.name}</option>)}
            </select>
          </FormField>
          <FormField label={t("finance.payouts.percent")}><input className="field" max={100} min={0} onChange={(event) => change({ percent: event.target.value })} required step="0.01" type="number" value={form.percent} /></FormField>
          <DayField label={t("finance.validFrom")} onChange={(from) => change({ from })} value={form.from} />
          <div className="grid gap-3 sm:col-span-2 lg:col-span-4"><Problem error={save.error} /><button className="btn-secondary justify-self-start" disabled={save.isPending} type="submit">{t("finance.payouts.saveRule")}</button></div>
        </form>
      </div>
    </details>
  );
}
