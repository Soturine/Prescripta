import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import { CalendarDays, FileText, MessageSquareText, UserRound } from "lucide-react";
import { startTransition, useState, type ComponentType, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { BrowserRouter, Link, Navigate, NavLink, Route, Routes, useLocation, useNavigate, useParams } from "react-router-dom";

import LanguageSelector from "../components/LanguageSelector";
import Account from "./Account";
import Appointments from "./Appointments";
import Booking from "./Booking";
import { createPortalClient, fetchDemoAccounts, fetchMe, ME } from "./client";
import { DocumentReading, Documents } from "./Documents";
import { AcceptInvitation, ForgotPassword, ResetPassword, SignIn } from "./Entry";
import { PendingNotices } from "./Terms";
import "./portal.css";
import Requests from "./Requests";
import Screen, { Loaded } from "./Screen";
import { allows, SessionContext, useSession } from "./session";
import type { Me } from "./types";
import { lastDay } from "./when";

/**
 * Portal do paciente. É outro aplicativo dentro do mesmo pacote: não conhece a sessão da equipe,
 * não monta o menu profissional e só é carregado em endereços que começam com `/portal`.
 */
export default function PortalApp({ router: Router = BrowserRouter }: { router?: ComponentType<{ children: ReactNode }> }) {
  const [client] = useState(createPortalClient);
  return (
    <QueryClientProvider client={client}>
      <Router>
        <Routes>
          <Route element={<AcceptInvitation />} path="/portal/:clinic/convite" />
          <Route element={<ResetPassword />} path="/portal/:clinic/senha" />
          <Route element={<ForgotPassword />} path="/portal/:clinic/esqueci" />
          <Route element={<Session />} path="/portal/:clinic/*" />
          <Route element={<NoClinic />} path="*" />
        </Routes>
      </Router>
    </QueryClientProvider>
  );
}

function NoClinic() {
  const { t } = useTranslation();
  const demo = useQuery({ queryKey: ["demo"], queryFn: fetchDemoAccounts });
  return (
    <main className="portal portal-entry">
      <Screen title={t("portal.name")}>
        <p>{t("portal.noClinic")}</p>
        {demo.data?.map((item) => (
          <Link className="btn-secondary justify-self-start" key={item.institution_id} to={`/portal/${item.institution_id}`}>
            {t("portal.openDemo")}
          </Link>
        ))}
      </Screen>
    </main>
  );
}

function Session() {
  const { clinic = "" } = useParams();
  const query = useQuery({ queryKey: ME, queryFn: fetchMe, staleTime: 60_000, refetchOnWindowFocus: "always" });
  if (query.data === undefined) {
    return <main className="portal portal-entry"><Loaded query={query}>{() => null}</Loaded></main>;
  }
  // O mesmo navegador guarda uma entrada por vez: a de outra clínica não vale aqui.
  if (query.data === null || query.data.institution_id !== clinic) return <SignIn clinic={clinic} />;
  if (query.data.pending_notices) return <PendingNotices me={query.data} />;
  return <Portal key={query.data.account_id} me={query.data} />;
}

function Portal({ me }: { me: Me }) {
  const { t } = useTranslation();
  const [chosen, setChosen] = useState<number | null>(null);
  // Um vínculo pode terminar no meio do uso: some da lista e a tela volta para quem restou.
  const person = me.people.find((item) => item.patient_id === chosen) ?? me.people[0] ?? null;
  const home = `/portal/${me.institution_id}`;
  const tabs = [
    { to: home, end: true, icon: CalendarDays, label: "portal.tabs.appointments", shown: allows(person, "appointments") },
    { to: `${home}/documentos`, icon: FileText, label: "portal.tabs.documents", shown: allows(person, "documents") },
    { to: `${home}/pedidos`, icon: MessageSquareText, label: "portal.tabs.requests", shown: allows(person, "requests") },
    { to: `${home}/conta`, icon: UserRound, label: "portal.tabs.account", shown: true },
  ].filter((tab) => tab.shown);

  return (
    <SessionContext value={{ me, person, choose: setChosen }}>
      <div className="portal">
        <a className="skip-link" href="#portal-content">{t("portal.skip")}</a>
        <header className="portal-header">
          <div>
            <p className="portal-clinic">{me.institution_name}</p>
            <LanguageSelector compact />
          </div>
        </header>
        <nav aria-label={t("portal.menu")} className="portal-tabs">
          {tabs.map(({ to, end, icon: Icon, label }) => (
            <NavLink end={end} key={to} to={to}><Icon aria-hidden="true" />{t(label)}</NavLink>
          ))}
        </nav>
        <main id="portal-content">
          <WhoseData />
          {me.read_only ? <p className="portal-note" role="status">{t("portal.readOnly")}</p> : null}
          {/* Trocar de pessoa remonta as telas: nenhum campo preenchido para uma vai para a outra. */}
          <Routes key={person?.patient_id}>
            {allows(person, "appointments") ? (
              <>
                <Route element={<Appointments />} index />
                <Route element={<Booking />} path="marcar" />
              </>
            ) : null}
            {allows(person, "documents") ? (
              <>
                <Route element={<Documents />} path="documentos" />
                <Route element={<DocumentReading />} path="documentos/:id" />
              </>
            ) : null}
            {allows(person, "requests") ? <Route element={<Requests />} path="pedidos" /> : null}
            <Route element={<Account />} path="conta" />
            <Route element={<Navigate replace to={tabs[0].to} />} path="*" />
          </Routes>
          <footer className="portal-footer">
            {me.contact ? <p>{t("portal.contact", { contact: me.contact })}</p> : null}
            <p>{t("portal.notUrgent")}</p>
          </footer>
        </main>
      </div>
    </SessionContext>
  );
}

function WhoseData() {
  const { t } = useTranslation();
  const { me, person, choose } = useSession();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  if (!person) return <p className="portal-note" role="status">{t("portal.nobody")}</p>;
  if (me.people.length === 1 && person.relation === "self") return null;
  const documents = `/portal/${me.institution_id}/documentos`;
  const change = (patientId: number) =>
    // Um documento aberto é da pessoa anterior: a troca volta para a lista, no mesmo passo.
    startTransition(() => {
      if (pathname.startsWith(`${documents}/`)) void navigate(documents);
      choose(patientId);
    });
  return (
    <div className="portal-person" data-other={person.relation !== "self"}>
      <label>
        <span>{t("portal.whose")}</span>
        <select className="field" onChange={(event) => change(Number(event.target.value))} value={person.patient_id}>
          {me.people.map((item) => (
            <option key={item.patient_id} value={item.patient_id}>
              {item.relation === "self" ? t("portal.you", { name: item.name }) : item.name}
            </option>
          ))}
        </select>
      </label>
      {person.relation !== "self" ? (
        <p>
          {t(`portal.actingAs.${person.relation}`)}
          {person.valid_until
            ? ` ${t("portal.accessUntil", { date: lastDay(person.valid_until, me.timezone) })}`
            : null}
        </p>
      ) : null}
    </div>
  );
}
