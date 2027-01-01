import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  clearAuthToken,
  fetchMe,
  login as loginRequest,
  logoutSession,
} from "../services/api";
import SessionExpired from "../components/SessionExpired";
import { hasUnsavedWork } from "../hooks/useUnsavedWork";
import { confirmProviderCode, finishProvider } from "../services/account";
import { acceptInvitation, type Confirmation, switchOrganization } from "../services/organization";
import { rotateSession, sessionEpoch, startSessionEpoch } from "../services/session";
import type { LoginResponse } from "../types/auth";
import type { SessionUser } from "../types/organization";
import type { Capability, UserRole } from "../types/user";

type AuthContextValue = {
  user: SessionUser | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, password: string, mfaCode?: string) => Promise<void>;
  /** Entra em outra organização da mesma pessoa; a sessão anterior é encerrada no servidor. */
  enterOrganization: (institutionId: string) => Promise<void>;
  joinOrganization: (payload: Confirmation & { token: string; mail_proof?: string }) => Promise<void>;
  /** Volta da conta externa. Com o segundo fator ligado, ainda falta `confirmProvider`. */
  enterWithProvider: (state: string, code: string) => Promise<{ mfaRequired: boolean }>;
  confirmProvider: (code: string) => Promise<void>;
  /** Depois de mudar o cadastro da organização, a tela inteira passa a usar o novo. */
  refresh: () => Promise<void>;
  logout: () => void;
  canAccess: (roles: UserRole[]) => boolean;
  can: (...capabilities: Capability[]) => boolean;
  canAny: (...capabilities: Capability[]) => boolean;
};

const AuthContext = createContext<AuthContextValue | null>(null);

// Sincroniza logout entre abas do mesmo navegador. Nunca transporta token: só um sinal.
const AUTH_CHANNEL = "prescripta-auth";

function openAuthChannel(): BroadcastChannel | null {
  return typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel(AUTH_CHANNEL);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<SessionUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [expired, setExpired] = useState(false);
  // Login aguarda o logout em voo: senão o Set-Cookie de remoção do logout pode chegar depois
  // do cookie novo do login e apagá-lo.
  const pendingLogout = useRef<Promise<unknown>>(Promise.resolve());
  const channel = useRef<BroadcastChannel | null>(null);

  const clearLocalSession = useCallback(() => {
    startSessionEpoch();
    clearAuthToken();
    setToken(null);
    setUser(null);
    setExpired(false);
  }, []);

  const logout = useCallback(() => {
    clearLocalSession();
    pendingLogout.current = Promise.resolve(logoutSession()).catch(() => undefined);
    channel.current?.postMessage("logout");
  }, [clearLocalSession]);

  useEffect(() => {
    const opened = openAuthChannel();
    channel.current = opened;
    if (opened) {
      opened.onmessage = (event: MessageEvent) => {
        if (event.data === "logout") clearLocalSession();
        // Outra aba entrou: o cookie é compartilhado, então esta aba passa a ser daquela conta.
        if (event.data === "login") {
          startSessionEpoch();
          const epoch = sessionEpoch();
          fetchMe()
            .then((current) => {
              if (sessionEpoch() !== epoch) return;
              setUser(current);
              setToken("cookie-session");
            })
            .catch(() => undefined);
        }
      };
    }
    return () => {
      opened?.close();
      channel.current = null;
    };
  }, [clearLocalSession]);

  useEffect(() => {
    function handleExpiredSession() {
      // Fechar a tela apagaria o que ainda não foi salvo.
      if (hasUnsavedWork()) setExpired(true);
      else logout();
    }

    window.addEventListener("prescripta:auth-expired", handleExpiredSession);
    return () => window.removeEventListener("prescripta:auth-expired", handleExpiredSession);
  }, [logout]);

  useEffect(() => {
    let isMounted = true;
    const startedEpoch = sessionEpoch();
    const isCurrent = () => isMounted && sessionEpoch() === startedEpoch;
    fetchMe()
      .then((currentUser) => {
        if (!isCurrent()) {
          return;
        }
        setUser(currentUser);
        setToken("cookie-session");
      })
      .catch(() => {
        if (isCurrent()) {
          logout();
        }
      })
      .finally(() => {
        if (isMounted) {
          setIsLoading(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, [logout]);

  const open = useCallback(async (request: () => Promise<LoginResponse>) => {
    startSessionEpoch();
    await pendingLogout.current;
    const response = await request();
    startSessionEpoch();
    clearAuthToken();
    setToken("cookie-session");
    setUser(response.user);
    setIsLoading(false);
    channel.current?.postMessage("login");
  }, []);

  /** A mesma pessoa volta para a mesma tela. O cache fica: esvaziá-lo fecharia o formulário. */
  const comeBack = async (password: string, mfaCode?: string) => {
    if (!user) return;
    let response = await loginRequest({ email: user.email, password, mfa_code: mfaCode });
    if (response.user.organization.id !== user.organization.id) response = await switchOrganization(user.organization.id);
    rotateSession();
    setUser(response.user);
    setExpired(false);
    channel.current?.postMessage("login");
  };

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      token,
      isAuthenticated: Boolean(token && user),
      isLoading,
      login: (email, password, mfaCode) =>
        open(() => loginRequest({ email, password, mfa_code: mfaCode || undefined })),
      enterOrganization: (institutionId) => open(() => switchOrganization(institutionId)),
      joinOrganization: (payload) => open(() => acceptInvitation(payload)),
      async enterWithProvider(state, code) {
        const { mfa_required: mfaRequired, session } = await finishProvider(state, code);
        if (session) await open(() => Promise.resolve(session));
        return { mfaRequired };
      },
      confirmProvider: (code) => open(() => confirmProviderCode(code)),
      async refresh() {
        const epoch = sessionEpoch();
        const current = await fetchMe();
        if (sessionEpoch() === epoch) setUser(current);
      },
      logout,
      canAccess(roles: UserRole[]) {
        return Boolean(user && roles.includes(user.role));
      },
      can(...capabilities: Capability[]) {
        const available = new Set(user?.capabilities ?? []);
        return Boolean(user && capabilities.every((capability) => available.has(capability)));
      },
      canAny(...capabilities: Capability[]) {
        const available = new Set(user?.capabilities ?? []);
        return Boolean(user && capabilities.some((capability) => available.has(capability)));
      },
    }),
    [isLoading, logout, open, token, user],
  );

  return (
    <AuthContext.Provider value={value}>
      <div className="contents" hidden={expired}>{children}</div>
      {expired && user ? <SessionExpired email={user.email} onEnter={comeBack} onLeave={logout} /> : null}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth deve ser usado dentro de AuthProvider.");
  }
  return context;
}
