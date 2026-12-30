import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { LogIn } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useForm } from "react-hook-form";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { z } from "zod";

import LanguageSelector from "../components/LanguageSelector";
import ThemeSelector from "../components/ThemeSelector";
import { useAuth } from "../context/AuthContext";
import { authErrorCode, fetchDemoAccounts } from "../services/account";
import { formatRole } from "../utils/formatters";

type LoginFormValues = { email: string; password: string; mfa_code?: string };

const bands = ["blocked", "review", "insufficient"] as const;

export default function Login() {
  const { isAuthenticated, login } = useAuth();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [needsCode, setNeedsCode] = useState(false);
  // Só o servidor local com dados de demonstração devolve contas; nos demais a lista vem vazia.
  const { data: demoAccounts = [] } = useQuery({ queryKey: ["demo-accounts"], queryFn: fetchDemoAccounts, staleTime: Infinity });
  const location = useLocation();
  const loginSchema = useMemo(() => z.object({
    email: z.string().min(5, t("auth.emailRequired")),
    password: z.string().min(1, t("auth.passwordRequired")),
    mfa_code: z.string().regex(/^(\d{6}|[A-Za-z2-7]{4}(-?[A-Za-z2-7]{4}){3})$/, t("auth.mfaFormat")).or(z.literal("")).optional(),
  }), [t]);
  const {
    formState: { errors, isSubmitting },
    handleSubmit,
    register,
    setError,
    setValue,
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "", mfa_code: "" },
  });

  if (isAuthenticated) return <Navigate replace to="/" />;

  async function submit(values: LoginFormValues) {
    try {
      await login(values.email, values.password, values.mfa_code);
      const target = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;
      navigate(target || "/", { replace: true });
    } catch (error) {
      const code = authErrorCode(error);
      if (code === "mfa_required" || code === "mfa_invalid") setNeedsCode(true);
      if (code === "mfa_required") return;
      setError("root", { message: t(code === "mfa_invalid" ? "auth.mfaInvalid" : code === "locked" ? "auth.locked" : "auth.invalid") });
    }
  }

  return (
    <main className="bg-canvas min-h-screen text-ink lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(26rem,34rem)]">
      <section className="login-story flex flex-col justify-between gap-10 px-6 py-8 sm:px-10 lg:min-h-screen lg:px-14 lg:py-12">
        <p className="text-xl font-bold">Prescripta</p>
        <div>
          <h1 className="max-w-[18ch] text-4xl font-bold leading-[1.08] sm:text-5xl">{t("auth.title")}</h1>
          <p className="mt-5 max-w-[52ch] text-base leading-7 opacity-85">{t("auth.description")}</p>
          <ul className="mt-10 grid max-w-xl gap-px sm:mt-12">
            {bands.map((state) => (
              <li className="login-band" data-state={state} key={state}>
                <span className="font-bold">{t(`auth.band.${state}`)}</span>
                <span className="opacity-85">{t(`auth.band.${state}Detail`)}</span>
              </li>
            ))}
          </ul>
        </div>
        <p className="max-w-[60ch] text-sm leading-6 opacity-85">{t("auth.demoNotice")}</p>
      </section>

      <section className="flex flex-col bg-surface px-6 py-8 sm:px-10 lg:min-h-screen lg:py-12">
        <div className="flex flex-wrap items-center justify-end gap-2"><ThemeSelector /><LanguageSelector compact /></div>
        <div className="my-auto w-full max-w-md self-center py-8">
          <h2 className="text-2xl font-bold">{t("auth.signIn")}</h2>
          <form className="mt-6 grid gap-4" onSubmit={handleSubmit(submit)}>
            <label className="grid gap-1.5"><span className="label">{t("auth.email")}</span><input autoComplete="username" className="field" type="email" {...register("email")} />{errors.email ? <span className="field-error">{errors.email.message}</span> : null}</label>
            <label className="grid gap-1.5"><span className="label">{t("auth.password")}</span><input autoComplete="current-password" className="field" type="password" {...register("password")} />{errors.password ? <span className="field-error">{errors.password.message}</span> : null}</label>
            {needsCode ? <label className="grid gap-1.5"><span className="label">{t("auth.mfa")}</span><input autoComplete="one-time-code" autoFocus className="field" maxLength={24} {...register("mfa_code")} /><span className="text-xs text-slate-600">{t("auth.mfaHint")}</span>{errors.mfa_code ? <span className="field-error">{errors.mfa_code.message}</span> : null}</label> : null}
            {errors.root ? <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-semibold text-danger" role="alert">{errors.root.message}</p> : null}
            <button className="btn-primary" disabled={isSubmitting} type="submit"><LogIn aria-hidden="true" className="h-4 w-4" />{t("auth.signIn")}</button>
          </form>
          {demoAccounts.length ? <div className="mt-8 border-t border-slate-200 pt-6">
            <h3 className="text-sm font-bold">{t("auth.demoCredentials")}</h3>
            <p className="mt-1 text-sm text-slate-600">{t("auth.profileHint")}</p>
            <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
              {demoAccounts.map(({ email, password, role }) => (
                <button className="min-h-11 rounded-lg border border-slate-200 px-3 py-2 text-left text-sm transition-colors hover:border-ocean hover:text-ocean" key={email} onClick={() => { setValue("email", email); setValue("password", password); }} type="button"><span className="block font-bold">{formatRole(role)}</span><span className="block truncate text-xs text-slate-600">{email}</span></button>
              ))}
            </div>
          </div> : null}
        </div>
      </section>
    </main>
  );
}
