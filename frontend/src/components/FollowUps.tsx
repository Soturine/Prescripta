import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { currentLocale } from "../i18n";
import { fetchFollowUps, revokeCareTeam } from "../services/api";
import { nothingToShow } from "../services/network";
import { instantOf } from "../utils/formatters";

/** Para a administração: quem mantém acesso a uma ficha entre atendimentos, e até quando. */
export default function FollowUps() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const { data, error } = useQuery({ queryKey: ["follow-ups"], queryFn: fetchFollowUps });
  const end = useMutation({
    mutationFn: (id: number) => revokeCareTeam(id, t("followUps.reason")),
    onSuccess: () => client.invalidateQueries({ queryKey: ["follow-ups"] }),
  });
  if (nothingToShow({ data, error })) return <p className="field-error" role="alert">{t("followUps.loadError")}</p>;
  if (!data?.length) return null;
  const day = new Intl.DateTimeFormat(currentLocale(), { dateStyle: "long" });
  return (
    <section aria-labelledby="follow-ups" className="grid gap-3">
      <div>
        <h2 className="text-lg font-bold" id="follow-ups">{t("followUps.title")}</h2>
        <p className="mt-1 max-w-[72ch] text-sm text-slate-600">{t("followUps.hint")}</p>
      </div>
      {end.isError ? <p className="field-error" role="alert">{t("patientDetails.followUp.failed")}</p> : null}
      <ul className="surface-card divide-y divide-slate-200">
        {data.map((item) => (
          <li className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-5" key={item.id}>
            <span>
              <strong className="block">{item.professional_name}</strong>
              <span className="text-sm text-slate-600">{t("followUps.row", { patient: item.patient_name, date: day.format(instantOf(item.until)) })}</span>
            </span>
            <button
              aria-label={t("followUps.endFor", { professional: item.professional_name, patient: item.patient_name })}
              className="btn-secondary"
              disabled={end.isPending}
              onClick={() => { if (window.confirm(t("followUps.confirm", { professional: item.professional_name }))) end.mutate(item.id); }}
              type="button"
            >
              {t("followUps.end")}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
