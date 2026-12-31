import { useTranslation } from "react-i18next";

import { currentLocale } from "../i18n";
import { LIMITS, type PlanUsage } from "../types/organization";

export default function PlanUsageMeter({ plan }: { plan: Pick<PlanUsage, "limits" | "usage"> }) {
  const { t } = useTranslation();
  const number = new Intl.NumberFormat(currentLocale());
  return (
    <dl className="grid gap-3 sm:grid-cols-3">
      {LIMITS.map((name) => {
        const used = plan.usage[name];
        const limit = plan.limits[name];
        const full = limit !== undefined && used >= limit;
        return (
          <div key={name}>
            <dt className="text-sm text-slate-600">{t(`organization.limits.${name}`)}</dt>
            <dd className="mt-1">
              <span className="tabular-number font-bold">
                {limit === undefined ? t("organization.unlimited", { used: number.format(used) }) : t("organization.usedOf", { used: number.format(used), limit: number.format(limit) })}
              </span>
              {limit === undefined ? null : (
                <span aria-hidden="true" className="mt-2 block h-2 overflow-hidden rounded-full bg-slate-200">
                  <span className={`block h-full ${full ? "bg-danger" : "bg-action"}`} style={{ width: `${limit ? Math.min(100, (used / limit) * 100) : 100}%` }} />
                </span>
              )}
              {full ? <span className="mt-1 block text-sm font-semibold text-danger">{t("organization.limitReached")}</span> : null}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
