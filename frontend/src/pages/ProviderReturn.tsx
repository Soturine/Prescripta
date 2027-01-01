import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import EntryScreen from "../components/EntryScreen";
import FormField from "../components/FormField";
import LoadingState from "../components/LoadingState";
import { useAuth } from "../context/AuthContext";
import { finishProviderLink } from "../services/account";
import { codedMessage } from "../services/errors";

/** A volta da conta externa. O início do `state` diz se a pessoa entrava ou ligava a conta. */
export default function ProviderReturn() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { confirmProvider, enterWithProvider, isAuthenticated, isLoading } = useAuth();
  const [params] = useSearchParams();
  const [asked] = useState(() => ({ code: params.get("code") ?? "", state: params.get("state") ?? "", error: params.has("error") }));
  const linking = asked.state.startsWith("link.");
  const exit = linking ? "/account/security" : "/login";
  const [code, setCode] = useState("");
  const finish = useMutation({
    mutationFn: async () => {
      if (!linking) return enterWithProvider(asked.state, asked.code);
      await finishProviderLink(asked.state, asked.code);
      return { mfaRequired: false };
    },
    onSuccess: ({ mfaRequired }) => { if (!mfaRequired) navigate(linking ? exit : "/", { replace: true }); },
  });
  const confirm = useMutation({ mutationFn: () => confirmProvider(code), onSuccess: () => navigate("/", { replace: true }) });
  const once = useRef(false);
  const ready = !linking || (!isLoading && isAuthenticated);
  useEffect(() => {
    if (!asked.code || !ready || once.current) return;
    once.current = true; // O código só vale uma vez.
    finish.mutate();
  }, [asked.code, finish, ready]);

  const back = <Link className="btn-secondary justify-self-start" to={exit}>{t(linking ? "providerReturn.account" : "accountMail.back")}</Link>;
  if (finish.data?.mfaRequired) {
    return (
      <EntryScreen title={t("providerReturn.mfaTitle")}>
        <form className="grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); confirm.mutate(); }}>
          <FormField hint={t("auth.mfaHint")} label={t("auth.mfa")}><input autoComplete="one-time-code" autoFocus className="field" maxLength={24} onChange={(event) => setCode(event.target.value)} required value={code} /></FormField>
          {confirm.isError ? <p className="field-error" role="alert">{codedMessage(confirm.error, "providerReturn.errors")}</p> : null}
          <button className="btn-primary" disabled={confirm.isPending} type="submit">{t("auth.signIn")}</button>
        </form>
      </EntryScreen>
    );
  }
  if (finish.isError) return <EntryScreen title={t("providerReturn.failed")}><p role="alert">{codedMessage(finish.error, "providerReturn.errors")}</p>{back}</EntryScreen>;
  if (asked.error || !asked.code) return <EntryScreen title={t("providerReturn.denied")}>{back}</EntryScreen>;
  if (linking && !isLoading && !isAuthenticated) return <EntryScreen title={t("providerReturn.failed")}><p role="alert">{t("providerReturn.errors.trip_invalid")}</p>{back}</EntryScreen>;
  return <LoadingState label={t("providerReturn.receiving")} />;
}
