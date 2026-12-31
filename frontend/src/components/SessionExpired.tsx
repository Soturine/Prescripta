import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { authErrorCode } from "../services/account";
import FormField from "./FormField";

type Props = {
  email: string;
  onEnter: (password: string, mfaCode?: string) => Promise<void>;
  onLeave: () => void;
};

/** Cobre a tela inteira: o conteúdo clínico não fica à vista, e o texto digitado não se perde. */
export default function SessionExpired({ email, onEnter, onLeave }: Props) {
  const { t } = useTranslation();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [needsCode, setNeedsCode] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      await onEnter(password, code || undefined);
    } catch (error) {
      const reason = authErrorCode(error);
      if (reason === "mfa_required" || reason === "mfa_invalid") setNeedsCode(true);
      if (reason !== "mfa_required") {
        setProblem(t(reason === "mfa_invalid" ? "auth.mfaInvalid" : reason === "locked" ? "auth.locked" : "auth.invalid"));
      }
      setBusy(false);
    }
  }

  return (
    <main className="bg-canvas grid min-h-screen place-items-center p-6 text-ink">
      <form className="surface-card grid w-full max-w-md gap-4 p-6" onSubmit={(event) => void submit(event)}>
        <div>
          <h1 className="text-2xl font-bold">{t("auth.expired.title")}</h1>
          <p className="mt-2 text-sm text-slate-600">{t("auth.expired.body", { email })}</p>
        </div>
        <input autoComplete="username" hidden name="username" readOnly value={email} />
        <FormField label={t("auth.password")}><input autoComplete="current-password" autoFocus className="field" onChange={(event) => setPassword(event.target.value)} required type="password" value={password} /></FormField>
        {needsCode ? <FormField hint={t("auth.mfaHint")} label={t("auth.mfa")}><input autoComplete="one-time-code" className="field" maxLength={24} onChange={(event) => setCode(event.target.value)} required value={code} /></FormField> : null}
        {problem ? <p className="field-error" role="alert">{problem}</p> : null}
        <div className="flex flex-wrap gap-3">
          <button className="btn-primary" disabled={busy} type="submit">{t("auth.expired.continue")}</button>
          <button className="btn-secondary" onClick={onLeave} type="button">{t("auth.expired.leave")}</button>
        </div>
      </form>
    </main>
  );
}
