import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { EmailStatus, ExternalAccount } from "../components/AccountIdentity";
import CalendarFeed from "../components/CalendarFeed";
import Connections from "../components/Connections";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import PasswordForm from "../components/PasswordForm";
import StatusPanel from "../components/ui/StatusPanel";
import { SCHEDULE_CAPABILITIES } from "../config/routes";
import { useAuth } from "../context/AuthContext";
import {
  authErrorCode,
  confirmMfaEnrollment,
  disableMfa,
  endOtherSessions,
  fetchMfaStatus,
  renewRecoveryCodes,
  startMfaEnrollment,
  type MfaEnrollment,
} from "../services/account";

const ERRORS = ["reauthentication_failed", "mfa_invalid", "mfa_state", "locked"];

export default function AccountSecurity() {
  const { t } = useTranslation();
  const { canAny, user } = useAuth();
  const client = useQueryClient();
  const status = useQuery({ queryKey: ["mfa"], queryFn: fetchMfaStatus });
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [enrollment, setEnrollment] = useState<MfaEnrollment | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);

  const settle = async () => {
    setPassword("");
    setCode("");
    await client.invalidateQueries({ queryKey: ["mfa"] });
  };
  const start = useMutation({
    mutationFn: () => startMfaEnrollment(password),
    onSuccess: async (value) => { setEnrollment(value); await settle(); },
  });
  const confirm = useMutation({
    mutationFn: () => confirmMfaEnrollment(code),
    onSuccess: async (codes) => { setEnrollment(null); setRecoveryCodes(codes); await settle(); },
  });
  const renew = useMutation({
    mutationFn: () => renewRecoveryCodes(password, code),
    onSuccess: async (codes) => { setRecoveryCodes(codes); await settle(); },
  });
  const disable = useMutation({
    mutationFn: () => disableMfa(password, code),
    onSuccess: async () => { setRecoveryCodes([]); await settle(); },
  });
  const endOthers = useMutation({ mutationFn: endOtherSessions });

  const actions = [start, confirm, renew, disable];
  const busy = actions.some((item) => item.isPending);
  const failure = actions.find((item) => item.isError)?.error;
  const run = (event: FormEvent, action: { mutate: () => void }) => {
    event.preventDefault();
    actions.forEach((item) => item.reset());
    action.mutate();
  };

  const passwordField = (
    <label className="grid gap-1.5">
      <span className="label">{t("account.currentPassword")}</span>
      <input autoComplete="current-password" className="field" onChange={(event) => setPassword(event.target.value)} required type="password" value={password} />
    </label>
  );
  const codeField = (label: string, digitsOnly: boolean) => (
    <label className="grid gap-1.5">
      <span className="label">{label}</span>
      <input autoComplete="one-time-code" className="field" inputMode={digitsOnly ? "numeric" : "text"} maxLength={digitsOnly ? 6 : 24} onChange={(event) => setCode(event.target.value)} pattern={digitsOnly ? "[0-9]{6}" : undefined} required value={code} />
    </label>
  );

  return (
    <div className="grid gap-6 lg:gap-8">
      <PageHeader description={t("account.description")} title={t("account.title")} />

      {recoveryCodes.length ? (
        <section aria-labelledby="recovery-title" className="surface-card grid gap-4 p-5" role="status">
          <h2 className="text-lg font-bold" id="recovery-title">{t("account.recoveryTitle")}</h2>
          <p className="max-w-[70ch] text-sm leading-6 text-slate-700">{t("account.recoveryBody")}</p>
          <ul className="grid gap-2 font-mono text-base sm:grid-cols-2">
            {recoveryCodes.map((item) => <li key={item}>{item}</li>)}
          </ul>
          <div className="flex flex-wrap gap-2">
            <button className="btn-secondary" onClick={() => void navigator.clipboard?.writeText(recoveryCodes.join("\n"))} type="button">{t("common.copy")}</button>
            <button className="btn-primary" onClick={() => setRecoveryCodes([])} type="button">{t("account.recoverySaved")}</button>
          </div>
        </section>
      ) : null}

      {failure ? (
        <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-semibold text-danger" role="alert">
          {t(`account.error.${ERRORS.includes(authErrorCode(failure)) ? authErrorCode(failure) : "unknown"}`)}
        </p>
      ) : null}

      <section className="surface-card grid gap-5 p-5">
        <h2 className="text-lg font-bold">{t("account.mfaTitle")}</h2>
        {status.isLoading ? <LoadingState label={t("common.loading")} /> : null}
        {status.isError ? <StatusPanel actions={<button className="btn-secondary" onClick={() => void status.refetch()} type="button">{t("common.tryAgain")}</button>} title={t("account.loadError")} tone="danger" /> : null}

        {status.data?.enabled === false && !enrollment ? (
          <form className="grid max-w-md gap-4" onSubmit={(event) => run(event, start)}>
            <p className="text-sm leading-6 text-slate-700">{t("account.mfaOff")}</p>
            {passwordField}
            <button className="btn-primary justify-self-start" disabled={busy} type="submit">{t("account.enable")}</button>
          </form>
        ) : null}

        {enrollment ? (
          <form className="grid max-w-xl gap-4" onSubmit={(event) => run(event, confirm)}>
            <p className="text-sm leading-6 text-slate-700">{t("account.enrollHint")}</p>
            <div>
              <p className="label">{t("account.secret")}</p>
              <p className="mt-1 break-all font-mono text-base">{enrollment.secret.match(/.{1,4}/g)?.join(" ")}</p>
              <a className="mt-2 inline-flex min-h-11 items-center text-sm font-bold text-ocean underline" href={enrollment.otpauth_uri}>{t("account.openApp")}</a>
            </div>
            {codeField(t("account.appCode"), true)}
            <div className="flex flex-wrap gap-2">
              <button className="btn-primary" disabled={busy} type="submit">{t("account.confirm")}</button>
              <button className="btn-secondary" onClick={() => { setEnrollment(null); setCode(""); }} type="button">{t("common.cancel")}</button>
            </div>
          </form>
        ) : null}

        {status.data?.enabled ? (
          <form className="grid max-w-md gap-4" onSubmit={(event) => run(event, renew)}>
            <p className="text-sm leading-6 text-slate-700">{t("account.mfaOn", { count: status.data.recovery_codes_remaining })}</p>
            {passwordField}
            {codeField(t("account.anyCode"), false)}
            <div className="flex flex-wrap gap-2">
              <button className="btn-primary" disabled={busy} type="submit">{t("account.renew")}</button>
              <button className="btn-danger" disabled={busy || !password || !code} onClick={(event) => run(event, disable)} type="button">{t("account.disable")}</button>
            </div>
          </form>
        ) : null}
      </section>

      <EmailStatus />
      <ExternalAccount />
      <PasswordForm needsCode={status.data?.enabled ?? false} />

      <section className="surface-card grid gap-4 p-5">
        <h2 className="text-lg font-bold">{t("account.sessionsTitle")}</h2>
        <p className="max-w-[70ch] text-sm leading-6 text-slate-700">{t("account.sessionsBody")}</p>
        <button className="btn-secondary justify-self-start" disabled={endOthers.isPending} onClick={() => endOthers.mutate()} type="button">{t("account.endOthers")}</button>
        {endOthers.isSuccess ? <p className="text-sm font-semibold text-emerald-800" role="status">{t("account.endedOthers")}</p> : null}
        {endOthers.isError ? <p className="field-error" role="alert">{t("account.error.unknown")}</p> : null}
      </section>

      {canAny(...SCHEDULE_CAPABILITIES) && user?.organization.modules.includes("scheduling") ? <CalendarFeed /> : null}
      <Connections />
    </div>
  );
}
