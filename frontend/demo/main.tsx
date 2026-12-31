import { QueryClientProvider } from "@tanstack/react-query";
import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import { useTranslation } from "react-i18next";
import { HashRouter } from "react-router-dom";

import App from "../src/App";
import { AuthProvider } from "../src/context/AuthContext";
import i18n from "../src/i18n";
import "../src/i18n/validation";
import "./demo.css";
import { api } from "../src/services/api";
import { queryClient } from "../src/services/session";
import { applyTheme, watchTheme } from "../src/theme";
import { startBackend, type DemoStep } from "./backend";

const TEXT = {
  pt: {
    notice: "Demonstração educacional com dados fictícios. Tudo roda neste navegador e some ao recarregar. Não digite dados reais.",
    restart: "Recomeçar",
    title: "Preparando a demonstração",
    download: "Baixando o sistema. Na primeira vez são cerca de 20 MB.",
    start: "Ligando as regras e criando os pacientes fictícios.",
    failed: "A demonstração não abriu neste navegador.",
    failedHint: "Atualize o navegador ou tente em um computador. O projeto também roda localmente.",
    retry: "Tentar de novo",
  },
  en: {
    notice: "Educational demo with made-up data. Everything runs in this browser and is gone when you reload. Do not enter real data.",
    restart: "Start over",
    title: "Preparing the demo",
    download: "Downloading the system. The first time it is about 20 MB.",
    start: "Starting the rules and creating made-up patients.",
    failed: "The demo did not open in this browser.",
    failedHint: "Update the browser or try on a computer. The project also runs locally.",
    retry: "Try again",
  },
};

applyTheme();
watchTheme();
document.documentElement.lang = i18n.resolvedLanguage ?? "pt-BR";

const listeners = new Set<(step: DemoStep) => void>();
const { ready, demoFetch } = startBackend((step) => listeners.forEach((notify) => notify(step)));
api.defaults.adapter = "fetch";
api.defaults.env = { ...api.defaults.env, fetch: demoFetch };

function Demo() {
  const { i18n: { language } } = useTranslation();
  const text = language.startsWith("en") ? TEXT.en : TEXT.pt;
  const [state, setState] = useState<DemoStep | "ready" | "failed">("download");

  useEffect(() => {
    listeners.add(setState);
    ready.then(() => setState("ready"), (error: unknown) => { console.error(error); setState("failed"); });
    return () => void listeners.delete(setState);
  }, []);

  const reload = () => window.location.reload();
  return (
    <>
      <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 border-b border-amber-300 bg-amber-50 px-4 py-2 text-sm font-semibold text-amber-950" role="note">
        <span>{text.notice}</span>
        {state === "ready" ? <button className="min-h-6 underline underline-offset-4" onClick={reload} type="button">{text.restart}</button> : null}
      </div>
      {state === "ready" ? (
        <AuthProvider><HashRouter><App /></HashRouter></AuthProvider>
      ) : (
        <main className="mx-auto grid min-h-[70vh] max-w-xl content-center gap-4 px-6 text-ink">
          <p className="text-xl font-bold">Prescripta</p>
          <h1 className="text-3xl font-bold leading-tight">{state === "failed" ? text.failed : text.title}</h1>
          <p className="text-base leading-7" role="status">{state === "failed" ? text.failedHint : text[state]}</p>
          {state === "failed"
            ? <button className="btn-primary justify-self-start" onClick={reload} type="button">{text.retry}</button>
            : <progress aria-label={text.title} className="h-2 w-full" />}
        </main>
      )}
    </>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <Demo />
    </QueryClientProvider>
  </React.StrictMode>,
);
