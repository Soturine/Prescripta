import axios from "axios";

import type { LoginResponse } from "../types/auth";
import type { UserRole } from "../types/user";
import { api } from "./api";
import { rotateSession } from "./session";

export type DemoAccount = { email: string; password: string; role: UserRole };
export type MfaStatus = { enabled: boolean; recovery_codes_remaining: number };
export type MfaEnrollment = { secret: string; otpauth_uri: string };

/** `real` envia, `simulated` só finge (ambiente local) e `off` não existe nesta instalação. */
export type ChannelState = "real" | "simulated" | "off";
export type SignInOptions = { mail: ChannelState; password_recovery: boolean; provider: string | null };
export type ProviderLink = { provider: string | null; linked: boolean; linked_at: string | null; last_used_at: string | null };
type ProviderEntered = { mfa_required: boolean; session: LoginResponse | null };

export const fetchSignInOptions = async () => (await api.get<SignInOptions>("/auth/options")).data;

export const askForPassword = async (email: string) => { await api.post("/auth/password/forgotten", { email }); };
export const resetPassword = async (token: string, new_password: string) => { await api.post("/auth/password/reset", { token, new_password }); };
export const askToConfirmEmail = async () => { await api.post("/auth/email/confirmation"); };
export const confirmEmail = async (token: string) => { await api.post("/auth/email/confirm", { token }); };

export const startProvider = async () => (await api.post<{ authorize_url: string }>("/auth/provider/start")).data.authorize_url;
export const finishProvider = async (state: string, code: string) => (await api.post<ProviderEntered>("/auth/provider/finish", { state, code })).data;
export const confirmProviderCode = async (code: string) => (await api.post<ProviderEntered>("/auth/provider/mfa", { code })).data.session!;
export const fetchProviderLink = async () => (await api.get<ProviderLink>("/auth/provider/link")).data;
export const startProviderLink = async (password: string) =>
  (await api.post<{ authorize_url: string }>("/auth/provider/link/start", { password })).data.authorize_url;
export const finishProviderLink = async (state: string, code: string) => { await api.post("/auth/provider/link/finish", { state, code }); };
export const removeProviderLink = async (password: string) => { await api.post("/auth/provider/link/remove", { password }); };

export const fetchDemoAccounts = async () =>
  (await api.get<DemoAccount[]>("/auth/demo-accounts")).data;

export const fetchMfaStatus = async () => (await api.get<MfaStatus>("/auth/mfa")).data;

export const startMfaEnrollment = async (password: string) =>
  (await api.post<MfaEnrollment>("/auth/mfa/enrollment", { password })).data;

export async function confirmMfaEnrollment(code: string) {
  const { data } = await api.post<{ recovery_codes: string[] }>("/auth/mfa/enrollment/confirm", { code });
  rotateSession();
  return data.recovery_codes;
}

export const renewRecoveryCodes = async (password: string, code: string) =>
  (await api.post<{ recovery_codes: string[] }>("/auth/mfa/recovery-codes", { password, code })).data
    .recovery_codes;

export async function disableMfa(password: string, code: string) {
  await api.post("/auth/mfa/disable", { password, code });
  rotateSession();
}

export async function changePassword(password: string, new_password: string, code?: string) {
  await api.post("/auth/password", { password, new_password, ...(code ? { code } : {}) });
  rotateSession();
}

export async function endOtherSessions() {
  await api.post("/auth/sessions/end-others");
  rotateSession();
}

export const resetUserMfa = async (id: number) => {
  await api.post(`/users/${id}/mfa/reset`);
};

/** Código estável do servidor; a tela traduz e nunca mostra o texto bruto da resposta. */
export function authErrorCode(error: unknown): string {
  if (!axios.isAxiosError(error)) return "unknown";
  if (error.response?.status === 429) return "locked";
  const detail = (error.response?.data as { detail?: { code?: string } } | undefined)?.detail;
  return detail?.code ?? "unknown";
}
