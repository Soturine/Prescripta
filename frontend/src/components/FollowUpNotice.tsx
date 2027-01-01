import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";

import { currentLocale } from "../i18n";
import { endFollowUp, fetchFollowUp } from "../services/api";
import { instantOf } from "../utils/formatters";

/** Quem acompanha a pessoa entre os atendimentos vê até quando e pode encerrar o próprio acesso. */
export default function FollowUpNotice({ patientId }: { patientId: number }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data } = useQuery({
    queryKey: ["patients", patientId, "follow-up"],
    queryFn: () => fetchFollowUp(patientId),
  });
  const end = useMutation({
    mutationFn: () => endFollowUp(patientId),
    onSuccess: async () => {
      await navigate("/patients");
      queryClient.removeQueries({ queryKey: ["patients", patientId] });
      await queryClient.invalidateQueries({ queryKey: ["patients"] });
    },
  });
  if (!data?.until) return null;
  const until = new Intl.DateTimeFormat(currentLocale(), { dateStyle: "long" }).format(instantOf(data.until));
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-cyan-200 bg-cyan-50 px-4 py-3">
      <p className="text-sm text-cyan-950">{t("patientDetails.followUp.until", { date: until })}</p>
      <button
        className="btn-secondary"
        disabled={end.isPending}
        onClick={() => { if (window.confirm(t("patientDetails.followUp.confirm"))) end.mutate(); }}
        type="button"
      >
        {t("patientDetails.followUp.end")}
      </button>
      {end.isError ? <p className="w-full text-sm font-semibold text-danger" role="alert">{t("patientDetails.followUp.failed")}</p> : null}
    </div>
  );
}
