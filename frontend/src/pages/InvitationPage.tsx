import { QueryClient, useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useNavigate } from "react-router-dom";

import FormField from "../components/FormField";
import LanguageSelector from "../components/LanguageSelector";
import LoadingState from "../components/LoadingState";
import { useAuth } from "../context/AuthContext";
import { authErrorCode } from "../services/account";
import { networkDefaults } from "../services/network";
import { organizationErrorMessage, previewInvitation } from "../services/organization";
import { mailedToken } from "../utils/mailedToken";
import { formatDateTime, formatRole } from "../utils/formatters";

/** Conta que já existe confirma a própria senha; a página não diz antes se ela existe. */
export default function InvitationPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { joinOrganization } = useAuth();
  const { token, proof } = mailedToken(useLocation().hash);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const valid = token !== null;
  // Memória só desta tela: entrar limpa a da sessão, e reler um convite já aceito o mostraria como inválido.
  const [memory] = useState(() => new QueryClient({ defaultOptions: networkDefaults }));
  const preview = useQuery({ queryKey: ["invitation", token], queryFn: () => previewInvitation(token!), enabled: valid, refetchOnWindowFocus: false, refetchOnReconnect: false, retry: false }, memory);
  const accept = useMutation({
    mutationFn: () => joinOrganization({ token: token!, password, ...(proof ? { mail_proof: proof } : {}), ...(code ? { mfa_code: code } : {}), ...(newPassword ? { new_password: newPassword } : {}) }),
    onSuccess: () => navigate("/", { replace: true }),
  });
  const failure = accept.isError ? authErrorCode(accept.error) : null;
  const needsCode = Boolean(code) || failure === "mfa_required" || failure === "mfa_invalid";

  const needsNewPassword = Boolean(newPassword) || failure === "new_password_required" || failure === "same_password";

  return (
    <main className="mx-auto grid min-h-dvh max-w-xl content-start gap-6 px-5 py-10">
      <div className="flex items-center justify-between gap-4">
        <p className="font-bold">{t("common.appName")}</p>
        <LanguageSelector />
      </div>
      {preview.data ? (
        <>
          <div>
            <h1 className="text-3xl font-bold">{t("invitationPage.title", { organization: preview.data.institution_name })}</h1>
            <p className="mt-3 text-slate-600">{t("invitationPage.summary", { name: preview.data.name, role: formatRole(preview.data.role), date: formatDateTime(preview.data.expires_at) })}</p>
          </div>
          <form className="grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); accept.mutate(); }}>
            <FormField label={t("auth.email")}><input autoComplete="username" className="field" readOnly type="email" value={preview.data.email} /></FormField>
            <FormField hint={t("invitationPage.passwordHint")} label={t("auth.password")}><input autoComplete="current-password" className="field" maxLength={128} minLength={8} onChange={(event) => setPassword(event.target.value)} required type="password" value={password} /></FormField>
            {needsNewPassword ? <FormField hint={t("invitationPage.newPasswordHint")} label={t("account.newPassword")}><input autoComplete="new-password" autoFocus className="field" maxLength={128} minLength={8} onChange={(event) => setNewPassword(event.target.value)} required type="password" value={newPassword} /></FormField> : null}
            {needsCode ? <FormField hint={t("auth.mfaHint")} label={t("auth.mfa")}><input autoComplete="one-time-code" autoFocus className="field" maxLength={24} onChange={(event) => setCode(event.target.value)} required value={code} /></FormField> : null}
            {accept.isError ? <p className="field-error" role="alert">{organizationErrorMessage(accept.error)}</p> : null}
            <button className="btn-primary" disabled={accept.isPending} type="submit">{t(accept.isPending ? "invitationPage.entering" : "invitationPage.accept")}</button>
          </form>
        </>
      ) : valid && preview.isPending ? <LoadingState label={t("invitationPage.loading")} /> : (
        <>
          <h1 className="text-3xl font-bold">{t("invitationPage.invalidTitle")}</h1>
          <p role="alert">{preview.isError ? organizationErrorMessage(preview.error) : t("invitationPage.invalid")}</p>
          <Link className="btn-secondary justify-self-start" to="/login">{t("invitationPage.login")}</Link>
        </>
      )}
    </main>
  );
}
