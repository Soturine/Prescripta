import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useKeyed } from "../../hooks/useKeyed";
import { fetchClinicSetup } from "../../services/clinic";
import { createCharge } from "../../services/finance";
import type { Named } from "../../types/clinic";
import type { ChargeLineWrite } from "../../types/finance";
import FormField from "../FormField";
import PatientPicker from "../schedule/PatientPicker";
import Modal from "../ui/Modal";
import { DayField, MoneyField, Problem } from "./fields";
import { useBook } from "./useBook";

/** Cobrança que não vem da agenda. Fora da tabela de preços, só quem administra o financeiro. */
export default function NewCharge({ onClose, onCreated }: { onClose: () => void; onCreated: (id: number) => void }) {
  const { t } = useTranslation();
  const book = useBook();
  const setup = useQuery({ queryKey: ["clinic", "setup"], queryFn: fetchClinicSetup });
  const [patient, setPatient] = useState<Named | null>(null);
  const [form, setForm] = useState({ payer: "", service: "", description: "", amount: "", discount: "", quantity: "1", due: book.today });
  const [wrong, setWrong] = useState<"amount" | "discount" | null>(null);
  const charge = useKeyed(createCharge, { scope: "finance", onSuccess: (created) => onCreated(created.id) });
  const change = (next: Partial<typeof form>) => { setWrong(null); charge.reset(); setForm({ ...form, ...next }); };
  const free = form.service === "other";
  const send = (event: FormEvent) => {
    event.preventDefault();
    const line: ChargeLineWrite = { quantity: Number(form.quantity) };
    if (free) line.description = form.description.trim();
    else line.service_id = Number(form.service);
    if (form.amount) {
      const amount = book.parse(form.amount);
      if (amount === null) return setWrong("amount");
      line.unit_amount = amount;
    }
    if (form.discount) {
      const discount = book.parse(form.discount);
      if (discount === null) return setWrong("discount");
      line.discount = discount;
    }
    charge.mutate({ patient_id: patient?.id ?? null, payer_name: patient ? null : form.payer.trim() || null, due_on: form.due, lines: [line] });
  };
  return (
    <Modal description={t("finance.charges.newHint")} onClose={onClose} open title={t("finance.charges.new")}>
      <form className="grid gap-5" onSubmit={send}>
        <PatientPicker onChange={setPatient} value={patient} />
        {patient ? null : (
          <FormField hint={t("finance.charges.payerHint")} label={t("finance.charges.payer")}>
            <input autoComplete="off" className="field" maxLength={160} minLength={2} onChange={(event) => change({ payer: event.target.value })} value={form.payer} />
          </FormField>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField label={t("finance.service")}>
            <select className="field" onChange={(event) => change({ service: event.target.value })} required value={form.service}>
              <option value="">{t("finance.choose")}</option>
              {setup.data?.services.map((service) => <option key={service.id} value={service.id}>{service.name}</option>)}
              {book.manages ? <option value="other">{t("finance.charges.otherItem")}</option> : null}
            </select>
          </FormField>
          <FormField label={t("finance.quantity")}><input className="field" max={1000} min={1} onChange={(event) => change({ quantity: event.target.value })} required type="number" value={form.quantity} /></FormField>
          {free ? <div className="sm:col-span-2"><FormField label={t("finance.charges.description")}><input className="field" maxLength={160} onChange={(event) => change({ description: event.target.value })} required value={form.description} /></FormField></div> : null}
          {free ? <MoneyField label={t("finance.unitAmount")} onChange={(amount) => change({ amount })} value={form.amount} wrong={wrong === "amount"} /> : null}
          {book.manages ? (
            <MoneyField label={t("finance.discount")} onChange={(discount) => change({ discount })} optional value={form.discount} wrong={wrong === "discount"} />
          ) : null}
          <DayField label={t("finance.dueOn")} min={book.today} onChange={(due) => change({ due })} value={form.due} />
        </div>
        <Problem error={charge.error} />
        <button className="btn-primary justify-self-start" disabled={charge.isPending || (!patient && form.payer.trim().length < 2)} type="submit">{t("finance.charges.create")}</button>
      </form>
    </Modal>
  );
}
