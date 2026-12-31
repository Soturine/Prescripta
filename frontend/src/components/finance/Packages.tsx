import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useKeyed } from "../../hooks/useKeyed";
import { fetchClinicSetup } from "../../services/clinic";
import { closePackage, fetchPackages, fetchPrices, returnSession, sellPackage } from "../../services/finance";
import type { Named } from "../../types/clinic";
import type { PackageCreate, SessionPackage } from "../../types/finance";
import { formatDateTime } from "../../utils/formatters";
import EmptyState from "../EmptyState";
import FormField from "../FormField";
import LoadingState from "../LoadingState";
import PatientPicker from "../schedule/PatientPicker";
import Badge from "../ui/Badge";
import Modal from "../ui/Modal";
import ChargeDialog from "./ChargeDialog";
import { DayField, MoneyField, Pager, Problem, StateBadge } from "./fields";
import { day, useBook } from "./useBook";

export default function Packages() {
  const { t } = useTranslation();
  const [page, setPage] = useState(1);
  const [selling, setSelling] = useState(false);
  const [opened, setOpened] = useState<number | null>(null);
  const query = useQuery({ queryKey: ["finance", "packages", page], queryFn: () => fetchPackages(page) });
  return (
    <div className="grid gap-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <p className="max-w-[60ch] text-sm">{t("finance.packages.how")}</p>
        <button className="btn-secondary" onClick={() => setSelling(true)} type="button">{t("finance.packages.sell")}</button>
      </div>
      {query.isPending ? <LoadingState /> : null}
      <Problem error={query.error} />
      {query.data?.total === 0 ? <EmptyState title={t("finance.packages.empty")} /> : null}
      <ul className="divide-y divide-slate-200 border-y border-slate-200 empty:hidden">
        {query.data?.items.map((item) => <Row item={item} key={item.id} onCharge={() => setOpened(item.charge_id)} />)}
      </ul>
      <Pager onChange={setPage} page={page} total={query.data?.total ?? 0} />
      {selling ? <Sale onClose={() => setSelling(false)} onSold={(sold) => { setSelling(false); setOpened(sold.charge_id); }} /> : null}
      {opened ? <ChargeDialog id={opened} onClose={() => setOpened(null)} /> : null}
    </div>
  );
}

function Row({ item, onCharge }: { item: SessionPackage; onCharge: () => void }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const { manages } = useBook();
  const after = { onSettled: () => client.invalidateQueries({ queryKey: ["finance"] }) };
  const giveBack = useMutation({ mutationFn: (useId: number) => returnSession(item.id, useId), ...after });
  const close = useMutation({ mutationFn: () => closePackage(item.id), ...after });
  return (
    <li className="grid gap-3 py-4 text-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-bold">{item.patient_name}</p>
          <p>{item.service_name}</p>
          {item.expires_on ? <p className="text-slate-600">{t("finance.packages.until", { date: day(item.expires_on) })}</p> : null}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {item.closed ? <Badge>{t("finance.packages.closed")}</Badge> : null}
          <StateBadge state={item.charge_state} />
          <button aria-label={t("finance.packages.chargeOf", { name: item.patient_name })} className="btn-secondary" onClick={onCharge} type="button">{t("finance.packages.charge")}</button>
          {manages && !item.closed ? <button aria-label={t("finance.packages.closeOf", { name: item.patient_name })} className="btn-secondary" disabled={close.isPending} onClick={() => { if (window.confirm(t("finance.packages.confirmClose", { name: item.patient_name }))) close.mutate(); }} type="button">{t("finance.packages.close")}</button> : null}
        </div>
      </div>
      {/* Uma marca por sessão: cheia é usada. O número diz o mesmo para quem não vê as marcas. */}
      <div>
        <p className="font-bold">{t("finance.packages.used", { used: item.used, total: item.sessions })}</p>
        <span aria-hidden="true" className="mt-2 flex flex-wrap gap-1">
          {Array.from({ length: item.sessions }, (_, index) => <span className={`h-3 w-5 rounded-sm border ${index < item.used ? "border-action bg-action" : "border-slate-400"}`} key={index} />)}
        </span>
      </div>
      {item.uses.length ? (
        <details>
          <summary className="flex min-h-11 cursor-pointer items-center font-bold text-ocean">{t("finance.packages.uses")}</summary>
          <ul className="grid gap-2">
            {item.uses.map((use) => (
              <li className="flex flex-wrap items-center justify-between gap-3" key={use.id}>
                <span>{t("finance.packages.use", { date: formatDateTime(use.starts_at), name: use.practitioner_name })}</span>
                {manages ? <button className="btn-secondary" disabled={giveBack.isPending} onClick={() => { if (window.confirm(t("finance.packages.confirmReturn"))) giveBack.mutate(use.id); }} type="button">{t("finance.packages.return")}</button> : null}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      <Problem error={giveBack.error ?? close.error} />
    </li>
  );
}

function Sale({ onClose, onSold }: { onClose: () => void; onSold: (sold: SessionPackage) => void }) {
  const { t } = useTranslation();
  const book = useBook();
  const setup = useQuery({ queryKey: ["clinic", "setup"], queryFn: fetchClinicSetup });
  const prices = useQuery({ queryKey: ["finance", "prices"], queryFn: fetchPrices });
  const [patient, setPatient] = useState<Named | null>(null);
  const [form, setForm] = useState({ service: "", sessions: "10", unit: "", due: book.today, expires: "" });
  const [wrong, setWrong] = useState(false);
  const sell = useKeyed(sellPackage, { scope: "finance", onSuccess: onSold });
  const change = (next: Partial<typeof form>) => { setWrong(false); sell.reset(); setForm({ ...form, ...next }); };
  const list = prices.data?.filter((price) => price.service_id === Number(form.service) && price.valid_from <= book.today)
    .sort((a, b) => b.valid_from.localeCompare(a.valid_from))[0];
  const send = (event: FormEvent) => {
    event.preventDefault();
    if (!patient) return;
    const payload: PackageCreate = { patient_id: patient.id, service_id: Number(form.service), sessions: Number(form.sessions), due_on: form.due, expires_on: form.expires || null };
    if (book.manages && form.unit) {
      const amount = book.parse(form.unit);
      if (amount === null) return setWrong(true);
      payload.unit_amount = amount;
    }
    sell.mutate(payload);
  };
  return (
    <Modal description={t("finance.packages.sellHint")} onClose={onClose} open title={t("finance.packages.sell")}>
      <form className="grid gap-5" onSubmit={send}>
        <PatientPicker onChange={setPatient} value={patient} />
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField hint={list ? t("finance.packages.listPrice", { amount: book.money(list.amount) }) : undefined} label={t("finance.service")}>
            <select className="field" onChange={(event) => change({ service: event.target.value })} required value={form.service}>
              <option value="">{t("finance.choose")}</option>
              {setup.data?.services.map((service) => <option key={service.id} value={service.id}>{service.name}</option>)}
            </select>
          </FormField>
          <FormField label={t("finance.packages.sessions")}><input className="field" max={200} min={2} onChange={(event) => change({ sessions: event.target.value })} required type="number" value={form.sessions} /></FormField>
          <DayField label={t("finance.dueOn")} min={book.today} onChange={(due) => change({ due })} value={form.due} />
          <DayField hint={t("finance.packages.expiresHint")} label={t("finance.packages.expires")} min={book.today} onChange={(expires) => change({ expires })} required={false} value={form.expires} />
        </div>
        {book.manages ? (
          <details>
            <summary className="flex min-h-11 cursor-pointer items-center text-sm font-bold text-ocean">{t("finance.packages.anotherPrice")}</summary>
            <MoneyField label={t("finance.packages.unit")} onChange={(unit) => change({ unit })} optional value={form.unit} wrong={wrong} />
          </details>
        ) : null}
        <Problem error={sell.error} />
        <button className="btn-primary justify-self-start" disabled={!patient || sell.isPending} type="submit">{t("finance.packages.sellSubmit")}</button>
      </form>
    </Modal>
  );
}
