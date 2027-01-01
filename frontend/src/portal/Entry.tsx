import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";

import FormField from "../components/FormField";
import LanguageSelector from "../components/LanguageSelector";
import { currentLocale } from "../i18n";
import { mailedToken } from "../utils/mailedToken";
import {
  acceptInvitation,
  askForPassword,
  fetchDemoAccounts,
  fetchMailState,
  forget,
  login,
  ME,
  previewInvitation,
  resetPassword,
  sessionEnded,
} from "./client";
import Screen, { Loaded, Problem } from "./Screen";

function Entrance({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="portal portal-entry">
      <div className="justify-self-end"><LanguageSelector /></div>
      <Screen title={title}>{children}</Screen>
    </main>
  );
}

const submit = (action: () => void) => (event: FormEvent) => {
  event.preventDefault();
  action();
};

export function SignIn({ clinic }: { clinic: string }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const demo = useQuery({ queryKey: ["demo"], queryFn: fetchDemoAccounts, staleTime: Infinity });
  const enter = useMutation({
    mutationFn: () => login({ institution_id: clinic, email: email.trim(), password }),
    onSuccess: () => client.invalidateQueries({ queryKey: ME }),
  });
  const example = demo.data?.find((item) => item.institution_id === clinic);

  return (
    <Entrance title={t("portal.signIn.title")}>
      {sessionEnded(client) ? <p className="portal-note" role="status">{t("portal.signIn.ended")}</p> : null}
      <form className="grid gap-5" onSubmit={submit(() => enter.mutate())}>
        <FormField label={t("auth.email")}>
          <input autoComplete="username" className="field" onChange={(event) => setEmail(event.target.value)} required type="email" value={email} />
        </FormField>
        <FormField label={t("auth.password")}>
          <input autoComplete="current-password" className="field" maxLength={128} onChange={(event) => setPassword(event.target.value)} required type="password" value={password} />
        </FormField>
        <Problem error={enter.error} />
        <button className="btn-primary" disabled={enter.isPending} type="submit">{t("portal.signIn.submit")}</button>
      </form>
      <Link className="portal-link" to={`/portal/${clinic}/esqueci`}>{t("portal.signIn.forgot")}</Link>
      {example ? (
        <section className="portal-note grid justify-items-start gap-3">
          <p>{t("portal.signIn.demo", { name: example.name })}</p>
          <button className="btn-secondary" onClick={() => { setEmail(example.email); setPassword(example.password); }} type="button">
            {t("portal.signIn.fill")}
          </button>
        </section>
      ) : null}
      <p className="field-hint">{t("portal.signIn.noAccount")}</p>
    </Entrance>
  );
}

export function AcceptInvitation() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const navigate = useNavigate();
  const { token, proof } = mailedToken(useLocation().hash);
  const valid = token !== null;
  const [birthDate, setBirthDate] = useState("");
  const [password, setPassword] = useState("");
  const preview = useQuery({
    queryKey: ["invitation", token], queryFn: () => previewInvitation(token!), enabled: valid, staleTime: Infinity, refetchOnReconnect: false,
  });
  const accept = useMutation({
    mutationFn: () => acceptInvitation({ token: token!, birth_date: birthDate, password, locale: currentLocale(), ...(proof ? { mail_proof: proof } : {}) }),
    onSuccess: () => {
      // A entrada anterior, se havia, era de outra conta: nada dela pode aparecer nesta.
      forget(client);
      client.removeQueries({ queryKey: ME });
      navigate(`/portal/${preview.data!.institution_id}`, { replace: true });
    },
  });

  if (!valid) return <Entrance title={t("portal.invite.invalidTitle")}><p>{t("portal.errors.invitation_invalid")}</p></Entrance>;
  return (
    <Entrance title={t("portal.invite.title")}>
      <Loaded query={preview}>
        {(invitation) => (
          <>
            <p>{t(`portal.invite.about.${invitation.relation}`, { name: invitation.name, clinic: invitation.institution_name })}</p>
            <form className="grid gap-5" onSubmit={submit(() => accept.mutate())}>
              <FormField label={t("auth.email")}>
                <input autoComplete="username" className="field" readOnly type="email" value={invitation.email} />
              </FormField>
              <FormField hint={t("portal.invite.birthDateHint")} label={t(invitation.relation === "self" ? "portal.invite.birthDate" : "portal.invite.birthDateOther")}>
                <input className="field" onChange={(event) => setBirthDate(event.target.value)} required type="date" value={birthDate} />
              </FormField>
              <FormField
                hint={t(invitation.has_account ? "portal.invite.passwordKnown" : "portal.invite.passwordNew")}
                label={t(invitation.has_account ? "auth.password" : "portal.invite.createPassword")}
              >
                <input
                  autoComplete={invitation.has_account ? "current-password" : "new-password"} className="field" maxLength={128} minLength={8}
                  onChange={(event) => setPassword(event.target.value)} required type="password" value={password}
                />
              </FormField>
              <Problem error={accept.error} />
              <button className="btn-primary" disabled={accept.isPending} type="submit">{t("portal.invite.submit")}</button>
            </form>
          </>
        )}
      </Loaded>
    </Entrance>
  );
}

export function ForgotPassword() {
  const { t } = useTranslation();
  const { clinic = "" } = useParams();
  const [email, setEmail] = useState("");
  const mail = useQuery({ queryKey: ["mail-state"], queryFn: fetchMailState, staleTime: Infinity });
  const ask = useMutation({ mutationFn: () => askForPassword(clinic, email.trim()) });
  const note = mail.data === "simulated" ? t("portal.forgot.simulated") : null;
  return (
    <Entrance title={t("portal.forgot.title")}>
      {ask.isSuccess ? <p className="portal-note" role="status">{t("portal.forgot.sent")} {note}</p> : mail.data === "off" ? <p>{t("portal.forgot.off")}</p> : (
        <form className="grid gap-5" onSubmit={submit(() => ask.mutate())}>
          <p>{t("portal.forgot.body")}</p>
          {note ? <p className="portal-note">{note}</p> : null}
          <FormField label={t("auth.email")}>
            <input autoComplete="username" className="field" onChange={(event) => setEmail(event.target.value)} required type="email" value={email} />
          </FormField>
          <Problem error={ask.error} />
          <button className="btn-primary" disabled={ask.isPending} type="submit">{t("portal.forgot.submit")}</button>
        </form>
      )}
      <Link className="portal-link" to={`/portal/${clinic}`}>{t("portal.forgot.back")}</Link>
    </Entrance>
  );
}

export function ResetPassword() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const { clinic = "" } = useParams();
  const { token } = mailedToken(useLocation().hash);
  const [password, setPassword] = useState("");
  // A senha nova encerra as entradas abertas, inclusive a deste navegador.
  const reset = useMutation({ mutationFn: () => resetPassword(token!, password), onSuccess: () => forget(client) });
  return (
    <Entrance title={t("portal.reset.title")}>
      {reset.isSuccess ? <p className="portal-note" role="status">{t("portal.reset.done")}</p>
        : !token ? <p role="alert">{t("portal.errors.reset_invalid")}</p> : (
          <form className="grid gap-5" onSubmit={submit(() => reset.mutate())}>
            <FormField hint={t("portal.invite.passwordNew")} label={t("portal.reset.password")}>
              <input autoComplete="new-password" className="field" maxLength={128} minLength={8} onChange={(event) => setPassword(event.target.value)} required type="password" value={password} />
            </FormField>
            <Problem error={reset.error} />
            <button className="btn-primary" disabled={reset.isPending} type="submit">{t("portal.reset.submit")}</button>
          </form>
        )}
      <Link className="portal-link" to={`/portal/${clinic}`}>{t("portal.forgot.back")}</Link>
    </Entrance>
  );
}
