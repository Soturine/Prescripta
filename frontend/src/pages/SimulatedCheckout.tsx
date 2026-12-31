import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";

import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import StatusPanel from "../components/ui/StatusPanel";
import { useAuth } from "../context/AuthContext";
import { billingErrorMessage, fetchSimulatedCheckout, paySimulatedCheckout } from "../services/billing";
import type { Outcome } from "../types/billing";
import { formatMoney } from "../utils/money";

/**
 * Faz o papel da página de pagamento de um fornecedor. Não pede cartão nem dado nenhum: só o desfecho.
 * Voltar daqui não prova que houve pagamento. Quem diz é o aviso que chega ao servidor.
 */
export default function SimulatedCheckout() {
  const { t } = useTranslation();
  const { reference = "" } = useParams();
  const { refresh } = useAuth();
  const navigate = useNavigate();
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["simulated-checkout", reference], queryFn: () => fetchSimulatedCheckout(reference), retry: false });
  const pay = useMutation({
    mutationFn: (outcome: Outcome) => paySimulatedCheckout(reference, outcome),
    onSuccess: async () => {
      await Promise.all([refresh(), client.invalidateQueries({ queryKey: ["subscription"] }), client.invalidateQueries({ queryKey: ["organization-plan"] })]);
      await navigate("/organization", { replace: true });
    },
  });
  const page = query.data;
  const money = page ? formatMoney(page.amount, page.currency) : "";
  return (
    <div className="grid max-w-2xl gap-6">
      <PageHeader title={t("billing.checkout.title")} />
      <StatusPanel title={t("billing.checkout.simulated")} tone="warning">{t("billing.checkout.simulatedHint")}</StatusPanel>
      {query.isPending ? <LoadingState /> : null}
      {query.isError ? <p className="field-error" role="alert">{billingErrorMessage(query.error)}</p> : null}
      {page ? (
        <div className="grid gap-4">
          <p className="text-lg"><strong>{t(`organization.plans.${page.plan}`)}</strong>, {t(`billing.per.${page.interval}`, { amount: money })}</p>
          {page.trial_days ? <p>{t("billing.trial", { count: page.trial_days })}</p> : null}
          {page.status === "open" ? (
            <div className="flex flex-wrap gap-3">
              <button className="btn-primary" disabled={pay.isPending} onClick={() => pay.mutate("paid")} type="button">{t("billing.checkout.approve")}</button>
              <button className="btn-secondary" disabled={pay.isPending} onClick={() => pay.mutate("declined")} type="button">{t("billing.checkout.decline")}</button>
            </div>
          ) : <p className="font-bold">{t("billing.checkout.closed")}</p>}
          {pay.isError ? <p className="field-error" role="alert">{billingErrorMessage(pay.error)}</p> : null}
        </div>
      ) : null}
      <Link className="justify-self-start font-bold text-ocean underline" to="/organization">{t("billing.checkout.back")}</Link>
    </div>
  );
}
