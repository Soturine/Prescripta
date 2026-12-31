import { lazy, Suspense } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, Route, Routes } from "react-router-dom";

import Layout from "./components/Layout";
import LoadingState from "./components/LoadingState";
import ProtectedRoute from "./components/ProtectedRoute";
import { APP_ROUTES, routeAllowed, SCHEDULE_CAPABILITIES } from "./config/routes";
import { useAuth } from "./context/AuthContext";

const AccessDenied = lazy(() => import("./pages/AccessDenied"));
const AccountSecurity = lazy(() => import("./pages/AccountSecurity"));
const AISettings = lazy(() => import("./pages/AISettings"));
const Audit = lazy(() => import("./pages/Audit"));
const ClinicalImports = lazy(() => import("./pages/ClinicalImports"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const Evidence = lazy(() => import("./pages/Evidence"));
const Help = lazy(() => import("./pages/Help"));
const InvitationPage = lazy(() => import("./pages/InvitationPage"));
const Login = lazy(() => import("./pages/Login"));
const Medications = lazy(() => import("./pages/Medications"));
const Organization = lazy(() => import("./pages/Organization"));
const PatientDetails = lazy(() => import("./pages/PatientDetails"));
const Patients = lazy(() => import("./pages/Patients"));
const Pharmacy = lazy(() => import("./pages/Pharmacy"));
const Platform = lazy(() => import("./pages/Platform"));
const PrescriptionCheck = lazy(() => import("./pages/PrescriptionCheck"));
const Protocols = lazy(() => import("./pages/Protocols"));
const PublicBooking = lazy(() => import("./pages/PublicBooking"));
const Reports = lazy(() => import("./pages/Reports"));
const Research = lazy(() => import("./pages/Research"));
const Schedule = lazy(() => import("./pages/Schedule"));
const Users = lazy(() => import("./pages/Users"));

/** Quem não tem painel (recepção) começa na primeira área que pode usar. */
function Home() {
  const { can, canAny, user } = useAuth();
  if (can("dashboard.view")) return <Dashboard />;
  const landing = APP_ROUTES.find((route) => route.to !== "/" && route.capability && routeAllowed(route, canAny, user?.organization));
  return <Navigate replace to={landing?.to ?? "/help"} />;
}

export default function App() {
  const { t } = useTranslation();
  const { user } = useAuth();
  return (
    <Suspense fallback={<LoadingState label={t("common.loadingScreen")} />}>
      <Routes>
        <Route path="login" element={<Login />} />
        <Route path="booking" element={<PublicBooking />} />
        <Route path="invite" element={<InvitationPage />} />
        <Route element={<ProtectedRoute />}>
          {/* Trocar de conta remonta a área: filtros e formulários não passam de uma pessoa a outra. */}
          <Route element={<Layout key={user?.id} />}>
            <Route index element={<Home />} />
            <Route path="access-denied" element={<AccessDenied />} />
            <Route path="help" element={<Help />} />
            <Route path="account/security" element={<AccountSecurity />} />

            <Route element={<ProtectedRoute capabilities={[...SCHEDULE_CAPABILITIES]} requireAnyCapability />}>
              <Route path="schedule" element={<Schedule />} />
            </Route>

            <Route element={<ProtectedRoute capabilities={["patient.read"]} />}>
              <Route path="patients" element={<Patients />} />
              <Route path="patients/:patientId" element={<PatientDetails />} />
            </Route>
            <Route element={<ProtectedRoute capabilities={["medication.read"]} />}>
              <Route path="medications" element={<Medications />} />
            </Route>
            <Route element={<ProtectedRoute capabilities={["pharmacy.intervention.read", "pharmacy.intervention.write", "pharmacy.intervention.decide"]} requireAnyCapability />}>
              <Route path="pharmacy" element={<Pharmacy />} />
            </Route>
            <Route element={<ProtectedRoute capabilities={["prescription.check"]} />}>
              <Route path="prescription-check" element={<PrescriptionCheck />} />
            </Route>

            <Route element={<ProtectedRoute capabilities={["reconciliation.review"]} />}>
              <Route path="clinical-imports" element={<ClinicalImports />} />
            </Route>
            <Route element={<ProtectedRoute capabilities={["report.read"]} />}>
              <Route path="protocols" element={<Protocols />} />
              <Route path="reports" element={<Reports />} />
            </Route>
            <Route element={<ProtectedRoute capabilities={["evidence.read"]} />}>
              <Route path="evidence" element={<Evidence />} />
            </Route>
            <Route element={<ProtectedRoute capabilities={["research.study.read"]} />}>
              <Route path="research" element={<Research />} />
            </Route>

            <Route element={<ProtectedRoute capabilities={["audit.read"]} />}>
              <Route path="audit" element={<Audit />} />
            </Route>

            <Route element={<ProtectedRoute capabilities={["ai.status.view"]} />}>
              <Route path="settings/ai" element={<AISettings />} />
            </Route>

            <Route element={<ProtectedRoute capabilities={["user.manage"]} />}>
              <Route path="users" element={<Users />} />
            </Route>

            <Route element={<ProtectedRoute capabilities={["organization.manage"]} />}>
              <Route path="organization" element={<Organization />} />
            </Route>
            <Route element={<ProtectedRoute capabilities={["platform.manage"]} />}>
              <Route path="platform" element={<Platform />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Route>
      </Routes>
    </Suspense>
  );
}
