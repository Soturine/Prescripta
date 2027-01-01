import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../context/AuthContext";
import { askToConfirmEmail, fetchProviderLink, fetchSignInOptions, removeProviderLink, startProviderLink } from "../services/account";
import { codedMessage } from "../services/errors";
import { formatDateTime } from "../utils/formatters";
import FormField from "./FormField";

/** O e-mail de entrada: confirmado é o que recebe a senha nova com segurança. */
export function EmailStatus() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const options = useQuery({ queryKey: ["sign-in-options"], queryFn: fetchSignInOptions, staleTime: Infinity });
  const ask = useMutation({ mutationFn: askToConfirmEmail });
  if (!user) return null;
  return (
    <section className="surface-card grid gap-3 p-5">
      <h2 className="text-lg font-bold">{t("accountEmail.title")}</h2>
      <p className="break-all">{user.email}</p>
      <p className="text-sm text-slate-700">{t(user.email_confirmed ? "accountEmail.confirmed" : options.data?.password_recovery ? "accountEmail.pending" : "accountEmail.off")}</p>
      {!user.email_confirmed && options.data?.password_recovery && !ask.isSuccess ? <button className="btn-secondary justify-self-start" disabled={ask.isPending} onClick={() => ask.mutate()} type="button">{t("accountEmail.ask")}</button> : null}
      {ask.isSuccess ? <p className="text-sm font-semibold text-emerald-800" role="status">{t("accountEmail.sent", { email: user.email })}</p> : null}
      {ask.isError ? <p className="field-error" role="alert">{codedMessage(ask.error, "accountMail.errors")}</p> : null}
    </section>
  );
}

/** Só aparece quando a instalação usa uma conta externa. */
export function ExternalAccount({ leave = (url: string) => window.location.assign(url) }: { leave?: (url: string) => void }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const link = useQuery({ queryKey: ["provider-link"], queryFn: fetchProviderLink });
  const [password, setPassword] = useState("");
  const start = useMutation({ mutationFn: () => startProviderLink(password), onSuccess: leave });
  const remove = useMutation({ mutationFn: () => removeProviderLink(password), onSuccess: () => { setPassword(""); return client.invalidateQueries({ queryKey: ["provider-link"] }); } });
  if (!link.data?.provider) return null;
  const { linked, provider: name, linked_at: since, last_used_at: used } = link.data;
  const action = linked ? remove : start;
  return (
    <section className="surface-card grid gap-4 p-5">
      <h2 className="text-lg font-bold">{name}</h2>
      <p className="max-w-[70ch] text-sm leading-6 text-slate-700">
        {linked ? t("externalAccount.linked", { date: formatDateTime(since!) }) : t("externalAccount.off", { name })}{" "}
        {linked && used ? t("externalAccount.used", { date: formatDateTime(used) }) : null}
      </p>
      <form className="grid max-w-md gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); action.mutate(); }}>
        <FormField label={t("account.currentPassword")}><input autoComplete="current-password" className="field" maxLength={128} onChange={(event) => setPassword(event.target.value)} required type="password" value={password} /></FormField>
        {action.isError ? <p className="field-error" role="alert">{codedMessage(action.error, "providerReturn.errors")}</p> : null}
        <button className={linked ? "btn-danger justify-self-start" : "btn-primary justify-self-start"} disabled={action.isPending || start.isSuccess} type="submit">{t(linked ? "externalAccount.remove" : "externalAccount.link", { name })}</button>
      </form>
    </section>
  );
}
