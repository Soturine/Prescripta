import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import FormField from "../components/FormField";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import StatusPanel from "../components/ui/StatusPanel";
import { fetchSmartIssuers, finishSmart, startSmart } from "../services/connections";
import { codedMessage } from "../services/errors";

/** Ida e volta ao outro prontuário. `iss` e `launch` chegam quando é ele que abre o Prescripta. */
export default function SmartConnect({ leave = (url: string) => window.location.assign(url) }: { leave?: (url: string) => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const client = useQueryClient();
  const [params] = useSearchParams();
  const [asked] = useState(() => ({
    code: params.get("code"), state: params.get("state"), error: params.has("error"),
    issuer: params.get("iss")?.replace(/\/$/, "") ?? "", launch: params.get("launch"),
  }));
  const returning = Boolean(asked.code && asked.state);
  const issuers = useQuery({ queryKey: ["smart-issuers"], queryFn: fetchSmartIssuers, enabled: !returning });
  const [form, setForm] = useState({ issuer: asked.issuer, purpose: "", authorized_by: "", consent_confirmed: false });
  const issuer = form.issuer || issuers.data?.[0] || "";
  const start = useMutation({ mutationFn: () => startSmart({ ...form, issuer, launch: asked.launch }), onSuccess: leave });
  const finish = useMutation({
    mutationFn: () => finishSmart(asked.code!, asked.state!),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["clinical-imports"] });
      navigate("/clinical-imports", { replace: true });
    },
  });
  const once = useRef(false);
  useEffect(() => {
    if (!returning || once.current) return;
    once.current = true; // O código só vale uma vez.
    navigate("/connect/smart", { replace: true }); // E não fica no endereço nem no histórico.
    finish.mutate();
  }, [finish, navigate, returning]);

  const back = <Link className="btn-secondary" to="/clinical-imports">{t("smart.back")}</Link>;
  if (returning) {
    return finish.isError
      ? <StatusPanel actions={back} title={codedMessage(finish.error, "smart.errors")} tone="danger" />
      : <LoadingState label={t("smart.receiving")} />;
  }
  const unknown = issuers.data && !issuers.data.includes(issuer);
  return (
    <div className="grid gap-6 lg:gap-8">
      <PageHeader description={t("smart.description")} title={t("smart.title")} />
      {asked.error ? <StatusPanel title={t("smart.denied")} tone="warning" /> : null}
      {issuers.isPending ? <LoadingState label={t("common.loading")} /> : null}
      {issuers.isError ? <StatusPanel title={codedMessage(issuers.error, "smart.errors")} tone="danger" /> : null}
      {unknown ? <StatusPanel actions={back} title={t(issuers.data.length ? "smart.errors.issuer_unknown" : "smart.off")} tone="warning" /> : null}
      {issuers.data && !unknown ? (
        <form className="surface-card grid gap-4 p-4 sm:grid-cols-2 sm:p-5" onSubmit={(event: FormEvent) => { event.preventDefault(); start.mutate(); }}>
          <div className="sm:col-span-2">
            <FormField label={t("smart.issuer")}>
              <select className="field" disabled={Boolean(asked.issuer)} onChange={(event) => setForm({ ...form, issuer: event.target.value })} value={issuer}>
                {issuers.data.map((item) => <option key={item}>{item}</option>)}
              </select>
            </FormField>
          </div>
          <FormField label={t("importsPage.purpose")}><input className="field" maxLength={240} minLength={3} onChange={(event) => setForm({ ...form, purpose: event.target.value })} required value={form.purpose} /></FormField>
          <FormField label={t("importsPage.authorizedBy")}><input className="field" maxLength={160} minLength={2} onChange={(event) => setForm({ ...form, authorized_by: event.target.value })} required value={form.authorized_by} /></FormField>
          <label className="flex min-h-11 items-start gap-3 text-sm sm:col-span-2">
            <input checked={form.consent_confirmed} className="mt-0.5 h-5 w-5" onChange={(event) => setForm({ ...form, consent_confirmed: event.target.checked })} required type="checkbox" />
            {t("importsPage.consent")}
          </label>
          {start.isError ? <p className="field-error sm:col-span-2" role="alert">{codedMessage(start.error, "smart.errors")}</p> : null}
          <div className="flex flex-wrap gap-3 sm:col-span-2">
            <button className="btn-primary" disabled={start.isPending || start.isSuccess} type="submit">{t("smart.go")}</button>
            {back}
          </div>
        </form>
      ) : null}
    </div>
  );
}
