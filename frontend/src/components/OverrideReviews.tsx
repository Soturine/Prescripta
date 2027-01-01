import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { fetchDecisionOverrides, reviewDecisionOverride } from "../services/api";
import { nothingToShow } from "../services/network";
import type { DecisionOverrideItem } from "../types/prescription";
import { formatDateTime, formatStatus } from "../utils/formatters";
import RiskBadge from "./RiskBadge";

const MINIMUM = 10;

/** Exceções que esperam uma segunda pessoa e a resposta às que esta pessoa pediu. */
export default function OverrideReviews() {
  const { t } = useTranslation();
  // Fica aqui, e não no cartão: se outra pessoa respondeu antes, o cartão some e levaria o aviso.
  const [refused, setRefused] = useState<string | null>(null);
  const { data, error } = useQuery({ queryKey: ["decision-overrides"], queryFn: fetchDecisionOverrides });
  if (nothingToShow({ data, error })) return <p className="field-error" role="alert">{t("overrideReviews.loadError")}</p>;
  const warning = refused ? <p className="field-error" role="alert">{t("overrideReviews.error", { who: refused })}</p> : null;
  if (!data?.length) return warning;
  const waiting = data.filter((item) => !item.mine);
  const mine = data.filter((item) => item.mine);
  return (
    <section aria-labelledby="override-reviews" className="surface-card grid gap-4 p-4 sm:p-6">
      <h2 className="text-lg font-bold text-ink" id="override-reviews">{t("overrideReviews.title")}</h2>
      {warning}
      {waiting.map((item) => <Review item={item} key={item.id} onRefused={setRefused} />)}
      {mine.length ? (
        <div className="grid gap-2">
          <h3 className="text-sm font-bold text-ink">{t("overrideReviews.mine")}</h3>
          <ul className="grid gap-2 text-sm text-slate-700">
            {mine.map((item) => (
              <li key={item.id}>
                <strong>{item.patient_name}</strong>, {item.medication_name}: {formatStatus(item.status)}
                {item.review_note ? <span className="block text-slate-600">{item.review_note}</span> : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

function Review({ item, onRefused }: { item: DecisionOverrideItem; onRefused: (patient: string | null) => void }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [note, setNote] = useState("");
  const review = useMutation({
    mutationFn: (decision: "approved" | "rejected") => reviewDecisionOverride(item.id, decision, note),
    onMutate: () => onRefused(null),
    onError: () => onRefused(item.patient_name),
    // Também na recusa: outra pessoa pode ter respondido antes.
    onSettled: () => client.invalidateQueries({ queryKey: ["decision-overrides"] }),
  });
  const ready = note.trim().length >= MINIMUM && !review.isPending;
  return (
    <article aria-label={`${item.patient_name}, ${item.medication_name}`} className="grid gap-3 rounded-lg border border-slate-200 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <strong>{item.patient_name}</strong>
        <span>{item.medication_name}</span>
        <RiskBadge level={item.risk_level} />
      </div>
      <p className="text-sm text-slate-600">{t("overrideReviews.asked", { who: item.requested_by, when: formatDateTime(item.requested_at) })}</p>
      <p className="text-sm">{item.reason}</p>
      {item.findings.length ? (
        <ul className="list-disc pl-5 text-sm text-slate-700">{item.findings.map((finding) => <li key={finding}>{finding}</li>)}</ul>
      ) : null}
      <label className="grid gap-1.5">
        <span className="label">{t("overrideReviews.note")}</span>
        <textarea className="field min-h-20 resize-y" maxLength={2000} onChange={(event) => setNote(event.target.value)} value={note} />
        <span className="field-hint">{t("overrideReviews.hint")}</span>
      </label>
      <div className="flex flex-wrap gap-2">
        <button className="btn-secondary" disabled={!ready} onClick={() => review.mutate("rejected")} type="button">{t("overrideReviews.reject")}</button>
        <button className="btn-primary" disabled={!ready} onClick={() => review.mutate("approved")} type="button">{t("overrideReviews.approve")}</button>
      </div>
    </article>
  );
}
