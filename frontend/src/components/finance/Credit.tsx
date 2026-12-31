import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useKeyed } from "../../hooks/useKeyed";
import { depositCredit, fetchPatientMoney, returnCredit } from "../../services/finance";
import type { Named } from "../../types/clinic";
import type { Settlement } from "../../types/finance";
import LoadingState from "../LoadingState";
import PatientPicker from "../schedule/PatientPicker";
import Entries from "./Entries";
import { Problem, SettlementForm } from "./fields";
import { useBook } from "./useBook";

/** Dinheiro que o paciente deixou adiantado. É dele até abater uma cobrança ou voltar. */
export default function Credit() {
  const { t } = useTranslation();
  const [patient, setPatient] = useState<Named | null>(null);
  return (
    <div className="grid max-w-3xl gap-6">
      <p className="max-w-[72ch] text-sm">{t("finance.credit.how")}</p>
      <PatientPicker onChange={setPatient} value={patient} />
      {patient ? <Balance id={patient.id} key={patient.id} /> : null}
    </div>
  );
}

function Balance({ id }: { id: number }) {
  const { t } = useTranslation();
  const book = useBook();
  const [act, setAct] = useState<"deposit" | "give_back" | null>(null);
  const query = useQuery({ queryKey: ["finance", "patient", id], queryFn: () => fetchPatientMoney(id) });
  const done = { scope: "finance", onSuccess: () => setAct(null) };
  const deposit = useKeyed((payload: Settlement, key) => depositCredit(id, payload, key), done);
  const giveBack = useKeyed((payload: Settlement, key) => returnCredit(id, payload, key), done);
  if (query.isPending) return <LoadingState />;
  if (!query.data) return <Problem error={query.error} />;
  const { credit, open, entries } = query.data;
  const action = act === "give_back" ? giveBack : deposit;
  return (
    <>
      <dl className="grid gap-4 border-y border-slate-200 py-4 sm:grid-cols-2">
        <div><dt className="text-sm text-slate-600">{t("finance.credit.balance")}</dt><dd className="tabular-number text-2xl font-bold">{book.money(credit)}</dd></div>
        <div><dt className="text-sm text-slate-600">{t("finance.credit.open")}</dt><dd className="tabular-number text-2xl font-bold">{book.money(open)}</dd></div>
      </dl>
      <div className="flex flex-wrap gap-2">
        <button aria-expanded={act === "deposit"} className="btn-secondary" onClick={() => setAct(act === "deposit" ? null : "deposit")} type="button">{t("finance.credit.deposit")}</button>
        {book.manages && credit > 0 ? <button aria-expanded={act === "give_back"} className="btn-secondary" onClick={() => setAct(act === "give_back" ? null : "give_back")} type="button">{t("finance.credit.giveBack")}</button> : null}
      </div>
      {act ? (
        <div className="subtle-panel p-4">
          <SettlementForm busy={action.isPending} error={action.error} key={act} onSend={(payload) => action.mutate(payload)} start={act === "give_back" ? credit : null} submit={t(act === "give_back" ? "finance.credit.giveBackSubmit" : "finance.credit.depositSubmit")} />
        </div>
      ) : null}
      <section>
        <h2 className="mb-2 font-bold">{t("finance.credit.history")}</h2>
        <Entries items={entries} />
      </section>
    </>
  );
}
