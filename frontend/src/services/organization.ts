import axios from "axios";

import type { LoginResponse } from "../types/auth";
import type {
  CountryProfile,
  Invitation,
  InvitationIssued,
  InvitationPreview,
  Membership,
  Organization,
  OrganizationStatus,
  Plan,
  PlanChoice,
  PlanUsage,
  PlatformOrganization,
  PlatformOrganizationCreate,
} from "../types/organization";
import type { UserRole } from "../types/user";
import i18n from "../i18n";
import { publicLink } from "../utils/publicLink";
import { authErrorCode } from "./account";
import { api, saveResponse } from "./api";

export type Confirmation = { password: string; mfa_code?: string };

export const fetchMemberships = async () => (await api.get<Membership[]>("/auth/memberships")).data;

export const switchOrganization = async (institution_id: string) =>
  (await api.post<LoginResponse>("/auth/switch", { institution_id })).data;

export const previewInvitation = async (token: string) =>
  (await api.post<InvitationPreview>("/auth/invitations/preview", { token })).data;

export const acceptInvitation = async (payload: Confirmation & { token: string; new_password?: string; mail_proof?: string }) =>
  (await api.post<LoginResponse>("/auth/invitations/accept", payload)).data;

export const updateOrganization = async (payload: Pick<Organization, "name" | "kind" | "country" | "timezone" | "locale">) =>
  (await api.patch<Organization>("/organization", payload)).data;

export type FirstStep = { code: "team" | "location" | "service" | "hours" | "portal_term" | "email" | "second_factor"; done: boolean };
export const fetchFirstSteps = async () => (await api.get<FirstStep[]>("/organization/first-steps")).data;

export const fetchCountries = async () =>
  (await api.get<{ version: string; reviewed: boolean; items: CountryProfile[] }>("/organization/countries")).data;

export const fetchPlanUsage = async () => (await api.get<PlanUsage>("/organization/plan")).data;

export const fetchInvitations = async () => (await api.get<Invitation[]>("/organization/invitations")).data;

export const createInvitation = async (payload: { name: string; email: string; role: UserRole }) =>
  (await api.post<InvitationIssued>("/organization/invitations", payload)).data;

export const revokeInvitation = async (id: string) => {
  await api.delete(`/organization/invitations/${id}`);
};

export async function exportOrganization(payload: Confirmation) {
  try {
    saveResponse(await api.post<Blob>("/organization/export", payload, { responseType: "blob" }), "organizacao.zip");
  } catch (error) {
    // Pedido de arquivo recebe a recusa também como arquivo; volta a ser JSON para a tela explicar.
    if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
      error.response.data = await error.response.data.text().then(JSON.parse).catch(() => null);
    }
    throw error;
  }
}

export const requestDeletion = async (payload: Confirmation & { reason: string }) =>
  (await api.post<Organization>("/organization/deletion", payload)).data;

export const cancelDeletion = async () => (await api.post<Organization>("/organization/deletion/cancel")).data;

export const fetchPlans = async () => (await api.get<Plan[]>("/platform/plans")).data;

export const PLATFORM_PAGE_SIZE = 20;
export const fetchPlatformOrganizations = async (search: string, page: number) =>
  (
    await api.get<{ items: PlatformOrganization[]; total: number }>("/platform/organizations", {
      params: { search, page, page_size: PLATFORM_PAGE_SIZE },
    })
  ).data;

export const createPlatformOrganization = async (payload: PlatformOrganizationCreate) =>
  (
    await api.post<{ organization: PlatformOrganization; admin_invitation: InvitationIssued }>(
      "/platform/organizations",
      payload,
    )
  ).data;

export const updatePlatformPlan = async (id: string, payload: PlanChoice) =>
  (await api.put<PlatformOrganization>(`/platform/organizations/${id}/plan`, payload)).data;

export const updatePlatformStatus = async (id: string, status: OrganizationStatus, reason: string) =>
  (await api.put<PlatformOrganization>(`/platform/organizations/${id}/status`, { status, reason })).data;

export const invitePlatformAdmin = async (id: string, payload: { name: string; email: string }) =>
  (await api.post<InvitationIssued>(`/platform/organizations/${id}/admin-invitation`, payload)).data;

/** O código vai no fragmento, que o navegador não envia ao servidor nem em `Referer`. */
export const invitationLink = (token: string) => publicLink("/invite", token);

/** Texto traduzido a partir do código estável do servidor. */
export function organizationErrorMessage(error: unknown, fallback?: string): string {
  const key = `organizationErrors.${authErrorCode(error)}`;
  return i18n.exists(key) ? i18n.t(key) : (fallback ?? i18n.t("organizationErrors.other"));
}
