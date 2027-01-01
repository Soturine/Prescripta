import { useQuery } from "@tanstack/react-query";
import { CircleCheck, Circle } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { useAuth } from "../context/AuthContext";
import { useCanOpen } from "../hooks/useCanOpen";
import { fetchFirstSteps, type FirstStep } from "../services/organization";

const WHERE: Record<FirstStep["code"], string> = {
  team: "/users", location: "/schedule", service: "/schedule", hours: "/schedule",
  portal_term: "/patient-portal", email: "/account/security", second_factor: "/account/security",
};

/** Só para quem administra, e só enquanto falta algo. O servidor lê o que já foi feito. */
export default function FirstSteps() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const canOpen = useCanOpen();
  const steps = useQuery({ queryKey: ["first-steps"], queryFn: fetchFirstSteps, enabled: can("organization.manage") });
  const left = steps.data?.filter((step) => !step.done) ?? [];
  if (!steps.data || !left.length) return null;
  return (
    <section aria-labelledby="first-steps" className="surface-card grid gap-4 p-4 sm:p-5">
      <div>
        <h2 className="text-lg font-bold" id="first-steps">{t("firstSteps.title")}</h2>
        <p className="mt-1 text-sm text-slate-600">{t("firstSteps.progress", { done: steps.data.length - left.length, total: steps.data.length })}</p>
      </div>
      <ol className="divide-y divide-slate-200">
        {steps.data.map(({ code, done }) => {
          const to = WHERE[code];
          return (
            <li className="flex flex-wrap items-center gap-x-3 gap-y-2 py-3" key={code}>
              {done ? <CircleCheck aria-hidden="true" className="h-5 w-5 shrink-0 text-emerald-700" /> : <Circle aria-hidden="true" className="h-5 w-5 shrink-0 text-slate-400" />}
              <span className="min-w-0 flex-1 basis-60">
                <span className={done ? "block text-sm text-slate-600" : "block text-sm font-bold"}>{t(`firstSteps.${code}.title`)}{done ? <span className="sr-only"> ({t("firstSteps.done")})</span> : null}</span>
                {done ? null : <span className="block text-sm text-slate-600">{t(`firstSteps.${code}.body`)}</span>}
              </span>
              {!done && (to.startsWith("/account") || canOpen(to)) ? <Link aria-label={`${t("firstSteps.open")}: ${t(`firstSteps.${code}.title`)}`} className="btn-secondary" to={to}>{t("firstSteps.open")}</Link> : null}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
