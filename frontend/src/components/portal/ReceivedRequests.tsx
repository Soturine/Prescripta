import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../../context/AuthContext";
import { fetchClinicSetup } from "../../services/clinic";
import { answerRequest, assignRequest, fetchReceivedRequests, portalErrorMessage } from "../../services/portalAdmin";
import { OUTCOMES, type Outcome, type ReceivedRequest } from "../../types/portalAdmin";
import { formatDateTime } from "../../utils/formatters";
import EmptyState from "../EmptyState";
import FormField from "../FormField";

export default function ReceivedRequests() {
  const { t } = useTranslation();
  const [answered, setAnswered] = useState(false);
  const query = useQuery({ queryKey: ["portal", "requests", answered], queryFn: () => fetchReceivedRequests(answered) });
  return (
    <div className="grid max-w-3xl gap-5">
      <FormField label={t("portalAdmin.requests.show")}>
        <select className="field sm:w-64" onChange={(event) => setAnswered(event.target.value === "answered")} value={answered ? "answered" : "open"}>
          <option value="open">{t("portalAdmin.requests.open")}</option>
          <option value="answered">{t("portalAdmin.requests.answered")}</option>
        </select>
      </FormField>
      {query.isError ? <p className="field-error" role="alert">{portalErrorMessage(query.error)}</p> : null}
      {query.data?.length === 0 ? <EmptyState description={t("portalAdmin.requests.noneHint")} title={t("portalAdmin.requests.none")} /> : null}
      <ul className="grid gap-4">
        {query.data?.map((item) => (
          <li className="surface-card grid gap-3 p-4 sm:p-5" key={item.id}>
            <div>
              <h2 className="font-bold">{t(`portal.requests.kinds.${item.kind}`)}</h2>
              <p className="text-sm text-slate-700">{t("portalAdmin.from", { patient: item.patient_name, sender: item.sent_by, date: formatDateTime(item.created_at) })}</p>
            </div>
            <p className="max-w-[75ch] whitespace-pre-wrap leading-7">{item.text}</p>
            {item.outcome ? (
              <div className="border-l-4 border-cyan-400 pl-4 text-sm">
                <p className="font-bold">{t(`portal.requests.outcomes.${item.outcome}`)}</p>
                <p className="mt-1 whitespace-pre-wrap leading-6">{item.answer}</p>
                <p className="mt-1 text-slate-600">{t("portal.requests.answeredBy", { name: item.answered_by, date: formatDateTime(item.answered_at!) })}</p>
              </div>
            ) : <Answer item={item} />}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Answer({ item }: { item: ReceivedRequest }) {
  const { t } = useTranslation();
  const { can, user } = useAuth();
  const client = useQueryClient();
  const [outcome, setOutcome] = useState<Outcome>("done");
  const [answer, setAnswer] = useState("");
  const refresh = () => client.invalidateQueries({ queryKey: ["portal", "requests"] });
  const manages = can("portal.manage");
  const setup = useQuery({ queryKey: ["clinic", "setup"], queryFn: fetchClinicSetup, enabled: manages });
  const assign = useMutation({ mutationFn: (userId: number) => assignRequest(item.id, userId), onSettled: refresh });
  const send = useMutation({ mutationFn: () => answerRequest(item.id, outcome, answer.trim()), onSuccess: refresh });
  const people = [{ id: user!.id, name: t("portalAdmin.requests.me") }, ...(setup.data?.practitioners ?? []).filter((person) => person.id !== user!.id)];
  const known = item.assigned_user_id === null || people.some((person) => person.id === item.assigned_user_id);
  return (
    <>
      {manages ? (
        <FormField label={t("portalAdmin.requests.responsible")}>
          <select className="field sm:w-80" disabled={assign.isPending} onChange={(event) => assign.mutate(Number(event.target.value))} value={item.assigned_user_id ?? ""}>
            <option disabled value="">{t("portalAdmin.requests.nobody")}</option>
            {known ? null : <option value={item.assigned_user_id!}>{item.responsible}</option>}
            {people.map((person) => <option key={person.id} value={person.id}>{person.name}</option>)}
          </select>
        </FormField>
      ) : null}
      <details>
        <summary className="flex min-h-11 cursor-pointer items-center font-bold text-ocean">{t("portalAdmin.requests.answer")}</summary>
        <form className="mt-3 grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); send.mutate(); }}>
          <FormField label={t("portalAdmin.requests.outcome")}>
            <select className="field sm:w-80" onChange={(event) => setOutcome(event.target.value as Outcome)} value={outcome}>
              {OUTCOMES.map((option) => <option key={option} value={option}>{t(`portal.requests.outcomes.${option}`)}</option>)}
            </select>
          </FormField>
          <FormField hint={t("portalAdmin.requests.textHint")} label={t("portalAdmin.requests.text")}>
            <textarea className="field" maxLength={2000} minLength={3} onChange={(event) => setAnswer(event.target.value)} required rows={4} value={answer} />
          </FormField>
          <p className="text-sm text-slate-600">{t("portalAdmin.requests.nothingAutomatic")}</p>
          <button className="btn-primary justify-self-start" disabled={send.isPending} type="submit">{t("portalAdmin.requests.send")}</button>
        </form>
      </details>
      {assign.error ?? send.error ? <p className="field-error" role="alert">{portalErrorMessage(assign.error ?? send.error)}</p> : null}
    </>
  );
}
