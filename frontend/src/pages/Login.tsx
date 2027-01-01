import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import { LogIn } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useForm } from "react-hook-form";
import { Link, Navigate, useLocation, type Path } from "react-router-dom";
import { z } from "zod";

import FormField from "../components/FormField";
import LanguageSelector from "../components/LanguageSelector";
import ThemeSelector from "../components/ThemeSelector";
import { useAuth } from "../context/AuthContext";
import { authErrorCode, fetchDemoAccounts, fetchSignInOptions, startProvider } from "../services/account";
import { codedMessage } from "../services/errors";
import { formatRole } from "../utils/formatters";

type LoginFormValues = { email: string; password: string; mfa_code?: string };

const bands = ["blocked", "review", "insufficient"] as const;

export default function Login({ leave = (url: string) => window.location.assign(url) }: { leave?: (url: string) => void }) {
  const { isAuthenticated, login } = useAuth();
  const { t } = useTranslation();
  const [needsCode, setNeedsCode] = useState(false);
  // Só o servidor local com dados de demonstração devolve contas; nos demais a lista vem vazia.
  const { data: demoAccounts = [] } = useQuery({ queryKey: ["demo-accounts"], queryFn: fetchDemoAccounts, staleTime: Infinity });
  const { data: options } = useQuery({ queryKey: ["sign-in-options"], queryFn: fetchSignInOptions, staleTime: Infinity });
  const provider = useMutation({ mutationFn: startProvider, onSuccess: leave });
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

  // Um só caminho de volta, seja a sessão aberta aqui, em outra aba ou por um roteiro da demonstração.
  const from = (location.state as { from?: Partial<Path> } | null)?.from;
  if (isAuthenticated) return <Navigate replace to={from?.pathname ? { pathname: from.pathname, search: from.search, hash: from.hash } : "/"} />;

  async function submit(values: LoginFormValues) {
    try {
      await login(values.email, values.password, values.mfa_code);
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
            <FormField error={errors.email?.message} label={t("auth.email")}><input autoComplete="username" className="field" type="email" {...register("email")} /></FormField>
            <FormField error={errors.password?.message} label={t("auth.password")}><input autoComplete="current-password" className="field" type="password" {...register("password")} /></FormField>
            {needsCode ? <FormField error={errors.mfa_code?.message} hint={t("auth.mfaHint")} label={t("auth.mfa")}><input autoComplete="one-time-code" autoFocus className="field" maxLength={24} {...register("mfa_code")} /></FormField> : null}
            {errors.root ? <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-semibold text-danger" role="alert">{errors.root.message}</p> : null}
            <button className="btn-primary" disabled={isSubmitting} type="submit"><LogIn aria-hidden="true" className="h-4 w-4" />{t("auth.signIn")}</button>
            <Link className="inline-flex min-h-11 items-center justify-self-start font-bold text-ocean underline" to="/forgot-password">{t("auth.forgot")}</Link>
          </form>
          {options?.provider ? <div className="mt-4 grid gap-2 border-t border-slate-200 pt-4">
            <button className="btn-secondary" disabled={provider.isPending || provider.isSuccess} onClick={() => provider.mutate()} type="button">{t("auth.withProvider", { name: options.provider })}</button>
            {provider.isError ? <p className="field-error" role="alert">{codedMessage(provider.error, "providerReturn.errors")}</p> : null}
          </div> : null}
          {demoAccounts.length ? <div className="mt-8 border-t border-slate-200 pt-6">
            <h3 className="text-sm font-bold">{t("auth.demoCredentials")}</h3>
            <p className="mt-1 text-sm text-slate-600">{t("auth.profileHint")}</p>
            <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
              {demoAccounts.map(({ email, password, role }) => (
                <button className="min-h-11 rounded-lg border border-slate-200 px-3 py-2 text-left text-sm transition-colors hover:border-ocean hover:text-ocean" key={email} disabled={isSubmitting} onClick={() => { setValue("email", email); setValue("password", password); void handleSubmit(submit)(); }} type="button"><span className="block font-bold">{formatRole(role)}</span><span className="block truncate text-xs text-slate-600">{email}</span></button>
              ))}
            </div>
          </div> : null}
        </div>
      </section>
    </main>
  );
}
