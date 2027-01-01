import { QueryClientProvider } from "@tanstack/react-query";
import React, { lazy, Suspense } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import App from "./App";
import ScreenFailure from "./components/ScreenFailure";
import { AuthProvider } from "./context/AuthContext";
import i18n, { localeReady } from "./i18n";
import "./i18n/validation";
import "./index.css";
import "./hooks/useInstall";
import { queryClient } from "./services/session";
import { applyTheme, watchTheme } from "./theme";

applyTheme();
watchTheme();

// O portal do paciente é outro aplicativo: a sessão da equipe nem chega a ser consultada nele.
const PortalApp = lazy(() => import("./portal/PortalApp"));
const portal = /^\/portal(\/|$)/.test(window.location.pathname);

// Guarda só a página que explica a falta de conexão: veja public/sw.js.
if (import.meta.env.PROD) void navigator.serviceWorker?.register("/sw.js").catch(() => undefined);

await localeReady;
document.documentElement.lang = i18n.resolvedLanguage ?? "pt-BR";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ScreenFailure>
      {portal ? (
        <Suspense>
          <PortalApp />
        </Suspense>
      ) : (
        <QueryClientProvider client={queryClient}>
          <AuthProvider>
            <BrowserRouter>
              <App />
            </BrowserRouter>
          </AuthProvider>
        </QueryClientProvider>
      )}
    </ScreenFailure>
  </React.StrictMode>,
);
