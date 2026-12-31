import axios from "axios";

import type { UserRole } from "../types/user";
import { api } from "./api";
import { rotateSession } from "./session";

export type DemoAccount = { email: string; password: string; role: UserRole };
export type MfaStatus = { enabled: boolean; recovery_codes_remaining: number };
export type MfaEnrollment = { secret: string; otpauth_uri: string };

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
