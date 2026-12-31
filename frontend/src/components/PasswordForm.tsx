import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { authErrorCode, changePassword } from "../services/account";
import FormField from "./FormField";

const EMPTY = { password: "", next: "", again: "", code: "" };

export default function PasswordForm({ needsCode }: { needsCode: boolean }) {
  const { t, i18n } = useTranslation();
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState(EMPTY);
  const change = useMutation({
    mutationFn: () => changePassword(values.password, values.next, needsCode ? values.code : undefined),
    onSuccess: () => { setValues(EMPTY); setOpen(false); },
  });
  const different = Boolean(values.again) && values.next !== values.again;
  const failure = `account.error.${authErrorCode(change.error)}`;
  const field = (name: keyof typeof EMPTY) => ({
    className: "field",
    onChange: (event: { target: { value: string } }) => setValues({ ...values, [name]: event.target.value }),
    required: true,
    value: values[name],
  });

  return (
    <section className="surface-card grid gap-4 p-5">
      <h2 className="text-lg font-bold">{t("account.passwordTitle")}</h2>
      <p className="max-w-[70ch] text-sm leading-6 text-slate-700">{t("account.passwordBody")}</p>
      {open ? (
        <form className="grid max-w-md gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); if (!different) change.mutate(); }}>
          <FormField label={t("account.currentPassword")}><input {...field("password")} autoComplete="current-password" maxLength={128} type="password" /></FormField>
          <FormField hint={t("account.newPasswordHint")} label={t("account.newPassword")}><input {...field("next")} autoComplete="new-password" maxLength={128} minLength={8} type="password" /></FormField>
          <FormField error={different ? t("account.passwordsDiffer") : undefined} label={t("account.repeatPassword")}><input {...field("again")} autoComplete="new-password" maxLength={128} type="password" /></FormField>
          {needsCode ? <FormField label={t("account.anyCode")}><input {...field("code")} autoComplete="one-time-code" maxLength={24} minLength={6} /></FormField> : null}
          {change.isError ? <p className="field-error" role="alert">{i18n.exists(failure) ? t(failure) : t("account.error.unknown")}</p> : null}
          <div className="flex flex-wrap gap-2">
            <button className="btn-primary" disabled={change.isPending || different} type="submit">{t("account.savePassword")}</button>
            <button className="btn-secondary" onClick={() => { setValues(EMPTY); change.reset(); setOpen(false); }} type="button">{t("common.cancel")}</button>
          </div>
        </form>
      ) : (
        <button className="btn-secondary justify-self-start" onClick={() => { change.reset(); setOpen(true); }} type="button">{t("account.changePassword")}</button>
      )}
      <p aria-live="polite" className="text-sm font-semibold text-emerald-800 empty:hidden">{change.isSuccess ? t("account.passwordChanged") : null}</p>
    </section>
  );
}
