import { useMutation, useQuery } from "@tanstack/react-query";
import { Building2, Check } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../context/AuthContext";
import { fetchMemberships, organizationErrorMessage } from "../services/organization";
import { formatRole } from "../utils/formatters";

/** Some para quem trabalha em uma organização só. */
export default function OrganizationSwitcher() {
  const { t } = useTranslation();
  const { enterOrganization } = useAuth();
  const navigate = useNavigate();
  const { data = [] } = useQuery({ queryKey: ["memberships"], queryFn: fetchMemberships, staleTime: 60_000 });
  const change = useMutation({
    mutationFn: enterOrganization,
    onSuccess: () => navigate("/", { replace: true }),
  });
  if (data.length < 2) return null;

  return (
    <div className="mb-3 border-b border-slate-100 pb-3">
      <p className="px-2 text-xs font-semibold text-slate-600" id="organization-switcher">{t("organization.switcher")}</p>
      <ul aria-labelledby="organization-switcher" className="mt-1 grid gap-1">
        {data.map((item) => (
          <li key={item.institution_id}>
            <button
              aria-current={item.current ? "true" : undefined}
              className="flex min-h-11 w-full items-center gap-2 rounded-lg px-2 text-left text-sm hover:bg-slate-100 disabled:hover:bg-transparent"
              disabled={item.current || change.isPending}
              onClick={() => change.mutate(item.institution_id)}
              type="button"
            >
              {item.current ? <Check aria-hidden="true" className="h-4 w-4 shrink-0 text-ocean" /> : <Building2 aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-500" />}
              <span className="min-w-0">
                <span className="block truncate font-bold">{item.institution_name}</span>
                <span className="block text-xs text-slate-600">{formatRole(item.role)}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {change.isError ? <p className="field-error px-2" role="alert">{organizationErrorMessage(change.error)}</p> : null}
    </div>
  );
}
