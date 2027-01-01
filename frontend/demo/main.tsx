import { QueryClientProvider } from "@tanstack/react-query";
import React, { useEffect, useState, useSyncExternalStore } from "react";
import ReactDOM from "react-dom/client";
import { useTranslation } from "react-i18next";
import { HashRouter } from "react-router-dom";
import { config as configureZod } from "zod";

import App from "../src/App";
import { AuthProvider } from "../src/context/AuthContext";
import i18n, { currentLocale, localeReady, normalizeLocale, selectLocale } from "../src/i18n";
import "../src/i18n/validation";
import { http as portalApi } from "../src/portal/client";
import PortalApp from "../src/portal/PortalApp";
import "./demo.css";
import { api } from "../src/services/api";
import { queryClient } from "../src/services/session";
import { applyTheme, watchTheme } from "../src/theme";
import { setPublicBase } from "../src/utils/publicLink";
import { startBackend } from "./backend";
import TourPanel from "./TourPanel";

const TEXT = {
  pt: {
    label: "Aviso da demonstração",
    notice: "Demonstração: não digite dados reais.",
    restart: "Recomeçar",
    asPatient: "Ver como paciente",
    asStaff: "Ver como equipe",
    title: "Preparando a demonstração",
    about: "O sistema inteiro roda nesta aba, sem servidor. O que você fizer fica só aqui e some ao recarregar. É um projeto educacional: não use para decidir tratamento.",
    download: "Baixando o sistema, cerca de 20 MB na primeira vez",
    start: "Ligando as regras e criando os pacientes fictícios",
    failed: "A demonstração não abriu neste navegador",
    failedHint: "Confira a conexão, atualize o navegador ou tente em um computador.",
    retry: "Tentar de novo",
    site: "Voltar ao site",
    licenses: "Licenças do que é baixado",
  },
  en: {
    label: "Demo notice",
    notice: "Demo: do not enter real data.",
    restart: "Start over",
    asPatient: "See it as a patient",
    asStaff: "See it as staff",
    title: "Preparing the demo",
    about: "The whole system runs in this tab, with no server. What you do stays here and is gone when you reload. This is an educational project: do not use it to decide treatment.",
    download: "Downloading the system, about 20 MB the first time",
    start: "Starting the rules and creating the made-up patients",
    failed: "The demo did not open in this browser",
    failedHint: "Check your connection, update the browser or try on a computer.",
    retry: "Try again",
    site: "Back to the website",
    licenses: "Licenses of what is downloaded",
  },
  es: {
    label: "Aviso de la demostración",
    notice: "Demostración: no introduzca datos reales.",
    restart: "Empezar de nuevo",
    asPatient: "Ver como paciente",
    asStaff: "Ver como equipo",
    title: "Preparando la demostración",
    about: "El sistema entero funciona en esta pestaña, sin servidor. Lo que haga se queda aquí y desaparece al recargar. Es un proyecto educativo: no lo use para decidir un tratamiento.",
    download: "Descargando el sistema, unos 20 MB la primera vez",
    start: "Poniendo en marcha las reglas y creando los pacientes ficticios",
    failed: "La demostración no se ha abierto en este navegador",
    failedHint: "Compruebe la conexión, actualice el navegador o pruebe en un ordenador.",
    retry: "Intentar de nuevo",
    site: "Volver al sitio",
    licenses: "Licencias de lo que se descarga",
  },
};

// A política de segurança desta página não permite gerar código.
configureZod({ jitless: true });
applyTheme();
watchTheme();
// O site abre a demonstração no idioma da página de origem; depois vale a escolha feita aqui dentro.
const asked = normalizeLocale(new URLSearchParams(window.location.search).get("lang") ?? "");
if (asked) {
  await selectLocale(asked).catch(() => undefined);
  window.history.replaceState(null, "", window.location.pathname + window.location.hash);
} else await localeReady;
document.documentElement.lang = i18n.resolvedLanguage ?? "pt-BR";

type State = { step: "download"; percent: number } | { step: "start" | "ready" | "failed" };

const listeners = new Set<(state: State) => void>();
const { ready, demoFetch } = startBackend((progress) => listeners.forEach((notify) => notify(progress)));
for (const client of [api, portalApi]) {
  client.defaults.adapter = "fetch";
  client.defaults.env = { ...client.defaults.env, fetch: demoFetch };
}
// Outra aba seria outro banco: o portal abre nesta mesma, com o que a equipe acabou de fazer.
setPublicBase({ address: `${window.location.origin}${window.location.pathname}#`, newTab: false });

// A rota mora no `#`: o atalho para o conteúdo não pode trocá-la.
document.addEventListener("click", (event) => {
  const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>("a.skip-link") : null;
  const content = link && document.getElementById(link.hash.slice(1));
  if (!content) return;
  event.preventDefault();
  content.tabIndex = -1;
  content.focus();
});

function watchAddress(notify: () => void) {
  window.addEventListener("hashchange", notify);
  window.addEventListener("popstate", notify);
  return () => { window.removeEventListener("hashchange", notify); window.removeEventListener("popstate", notify); };
}
const onPortal = () => /^#\/portal(\/|$)/.test(window.location.hash);

/** Mantém o cabeçalho e o menu da aplicação logo abaixo do aviso, que nunca sai da tela. */
function trackHeight(bar: HTMLElement | null) {
  if (!bar) return;
  const observer = new ResizeObserver(() => {
    document.documentElement.style.setProperty("--demo-bar", `${bar.offsetHeight}px`);
  });
  observer.observe(bar);
  return () => observer.disconnect();
}

function Demo() {
  useTranslation();
  const language = currentLocale().slice(0, 2) as keyof typeof TEXT;
  const text = TEXT[language];
  const [state, setState] = useState<State>({ step: "download", percent: 0 });
  const portal = useSyncExternalStore(watchAddress, onPortal);
  const [round, setRound] = useState(0);

  useEffect(() => {
    // Um arquivo pode falhar com outros ainda baixando: o erro não volta a ser progresso.
    const show = (next: State) => setState((current) => (current.step === "failed" ? current : next));
    listeners.add(show);
    ready.then(() => setState({ step: "ready" }), (error: unknown) => { console.error(error); setState({ step: "failed" }); });
    return () => void listeners.delete(show);
  }, []);

  const reload = () => window.location.reload();
  const site = language === "pt" ? "../" : `../${language}/`;
  const bar = (
    <aside aria-label={text.label} className="demo-bar flex flex-wrap items-center justify-center gap-x-4 border-b border-amber-300 bg-amber-50 px-4 py-1.5 text-sm font-semibold text-amber-950" ref={trackHeight}>
      <span>{text.notice}</span>
      {state.step === "ready" ? <TourPanel onOtherAccount={() => setRound((now) => now + 1)} /> : null}
      {state.step === "ready" ? <a className="min-h-6 underline underline-offset-4" href={portal ? "#/" : "#/portal/demo"}>{portal ? text.asStaff : text.asPatient}</a> : null}
      {state.step === "ready" ? <button className="min-h-6 underline underline-offset-4" onClick={reload} type="button">{text.restart}</button> : null}
      {state.step === "ready" ? <a className="min-h-6 underline underline-offset-4" href={site}>{text.site}</a> : null}
    </aside>
  );
  // A sessão só começa com o sistema de pé; os roteiros entram com a conta de cada papel.
  if (state.step === "ready") return <AuthProvider>{bar}{portal ? <PortalApp router={HashRouter} /> : <HashRouter key={round}><App /></HashRouter>}</AuthProvider>;
  return (
    <>
      {bar}
      <main className="mx-auto grid min-h-[70vh] max-w-xl content-center gap-4 px-6 text-ink">
        <p className="text-xl font-bold">Prescripta</p>
        <h1 className="text-3xl font-bold leading-tight">{state.step === "failed" ? text.failed : text.title}</h1>
        <p className="text-base leading-7">{state.step === "failed" ? text.failedHint : text.about}</p>
        {state.step === "failed"
          ? <button className="btn-primary justify-self-start" onClick={reload} type="button">{text.retry}</button>
          : (
            <div className="grid gap-2">
              <p className="text-sm font-semibold" id="demo-step" role="status">{text[state.step]}</p>
              <progress aria-labelledby="demo-step" className="demo-progress" max={100} value={state.step === "download" ? state.percent : undefined} />
            </div>
          )}
        <p className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
          <a className="underline underline-offset-4" href={site}>{text.site}</a>
          <a className="underline underline-offset-4" href="./licenses/demo.txt">{text.licenses}</a>
        </p>
      </main>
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
