import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation } from "react-router-dom";

import EntryScreen from "../components/EntryScreen";
import FormField from "../components/FormField";
import LoadingState from "../components/LoadingState";
import { useAuth } from "../context/AuthContext";
import { askForPassword, confirmEmail, fetchSignInOptions, resetPassword } from "../services/account";
import { codedMessage } from "../services/errors";
import { mailedToken } from "../utils/mailedToken";

const Back = () => {
  const { t } = useTranslation();
  return <Link className="inline-flex min-h-11 items-center justify-self-start font-bold text-ocean underline" to="/login">{t("accountMail.back")}</Link>;
};
const Problem = ({ error }: { error: unknown }) => error ? <p className="field-error" role="alert">{codedMessage(error, "accountMail.errors")}</p> : null;

export function ForgotPassword() {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const options = useQuery({ queryKey: ["sign-in-options"], queryFn: fetchSignInOptions, staleTime: Infinity });
  const ask = useMutation({ mutationFn: () => askForPassword(email.trim()) });
  return (
    <EntryScreen title={t("accountMail.forgot.title")}>
      {options.isPending ? <LoadingState label={t("common.loading")} /> : null}
      {options.isError ? <Problem error={options.error} /> : null}
      {options.data && !options.data.password_recovery ? <p>{t("accountMail.forgot.off")}</p> : null}
      {options.data?.password_recovery && ask.isSuccess ? <p role="status">{t("accountMail.forgot.sent", { email: email.trim() })}</p> : null}
      {options.data?.password_recovery && !ask.isSuccess ? (
        <form className="grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); ask.mutate(); }}>
          <p>{t("accountMail.forgot.body")}</p>
          <FormField label={t("auth.email")}><input autoComplete="username" className="field" onChange={(event) => setEmail(event.target.value)} required type="email" value={email} /></FormField>
          <Problem error={ask.error} />
          <button className="btn-primary" disabled={ask.isPending} type="submit">{t("accountMail.forgot.submit")}</button>
        </form>
      ) : null}
      <Back />
    </EntryScreen>
  );
}

export function ResetPassword() {
  const { t } = useTranslation();
  const { isAuthenticated, logout } = useAuth();
  const { token } = mailedToken(useLocation().hash);
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const different = Boolean(again) && again !== password;
  // A senha nova encerra as sessões abertas, inclusive a deste navegador.
  const reset = useMutation({ mutationFn: () => resetPassword(token!, password), onSuccess: () => { if (isAuthenticated) logout(); } });
  return (
    <EntryScreen title={t("accountMail.reset.title")}>
      {reset.isSuccess ? <p role="status">{t("accountMail.reset.done")}</p> : !token ? <p role="alert">{t("accountMail.errors.reset_invalid")}</p> : (
        <form className="grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); reset.mutate(); }}>
          <FormField hint={t("account.newPasswordHint")} label={t("account.newPassword")}><input autoComplete="new-password" className="field" maxLength={128} minLength={8} onChange={(event) => setPassword(event.target.value)} required type="password" value={password} /></FormField>
          <FormField error={different ? t("account.passwordsDiffer") : undefined} label={t("account.repeatPassword")}><input autoComplete="new-password" className="field" maxLength={128} onChange={(event) => setAgain(event.target.value)} required type="password" value={again} /></FormField>
          <Problem error={reset.error} />
          <button className="btn-primary" disabled={reset.isPending || different} type="submit">{t("account.savePassword")}</button>
        </form>
      )}
      <Back />
    </EntryScreen>
  );
}

/** Só confirma com um clique: o filtro do servidor de e-mail abre os endereços antes da pessoa. */
export function ConfirmEmail() {
  const { t } = useTranslation();
  const { isAuthenticated, refresh } = useAuth();
  const { token } = mailedToken(useLocation().hash);
  const confirm = useMutation({ mutationFn: () => confirmEmail(token!), onSuccess: () => isAuthenticated ? refresh() : undefined });
  return (
    <EntryScreen title={t("accountMail.confirm.title")}>
      {confirm.isSuccess ? <p role="status">{t("accountMail.confirm.done")}</p> : !token ? <p role="alert">{t("accountMail.errors.reset_invalid")}</p> : (
        <>
          <p>{t("accountMail.confirm.body")}</p>
          <Problem error={confirm.error} />
          <button className="btn-primary justify-self-start" disabled={confirm.isPending} onClick={() => confirm.mutate()} type="button">{t("accountMail.confirm.submit")}</button>
        </>
      )}
      {isAuthenticated ? <Link className="inline-flex min-h-11 items-center justify-self-start font-bold text-ocean underline" to="/">{t("accountMail.home")}</Link> : <Back />}
    </EntryScreen>
  );
}
