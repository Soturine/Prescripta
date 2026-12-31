import i18n from "../i18n";
import type {
  MessageStatus,
  Outcome,
  PortalAccess,
  PortalAudience,
  PortalInvite,
  PortalMessage,
  PortalSettings,
  PortalShare,
  PortalSharePayload,
  PublishedTerm,
  ReceivedRequest,
  ReceivedUpload,
  ReleasedItem,
  TermAnswer,
  TermPayload,
} from "../types/portalAdmin";
import { authErrorCode } from "./account";
import { api, saveResponse } from "./api";

const BASE = "/portal-admin";
const data = async <T>(call: Promise<{ data: T }>) => (await call).data;

export const fetchPortalAccess = (patientId: number) => data(api.get<PortalAccess[]>(`${BASE}/patients/${patientId}/access`));
export const inviteToPortal = (payload: PortalInvite) => data(api.post<{ token: string; expires_at: string }>(`${BASE}/invitations`, payload));
export const endPortalAccess = (item: PortalAccess) => api.delete(`${BASE}/${item.kind === "link" ? "links" : "invitations"}/${item.id}`);
export const createPortalPasswordLink = (linkId: number) => data(api.post<{ token: string }>(`${BASE}/links/${linkId}/password`));

export const fetchPortalSettings = () => data(api.get<PortalSettings>(`${BASE}/settings`));
export const savePortalSettings = (payload: PortalSettings) => data(api.put<PortalSettings>(`${BASE}/settings`, payload));

export const fetchPatientShares = (patientId: number) => data(api.get<PortalShare[]>(`${BASE}/patients/${patientId}/shares`));
export const fetchReleased = (patientId: number) => data(api.get<ReleasedItem[]>(`${BASE}/patients/${patientId}/released`));
export const fetchAudience = (patientId: number, recordId?: number) =>
  data(api.get<PortalAudience>(`${BASE}/patients/${patientId}/audience`, { params: { record_id: recordId } }));
export const shareOnPortal = (payload: PortalSharePayload) => data(api.post<PortalShare>(`${BASE}/shares`, payload));
export const withdrawShare = (id: number) => api.delete(`${BASE}/shares/${id}`);

export const fetchReceivedUploads = () => data(api.get<ReceivedUpload[]>(`${BASE}/uploads`));
export const acceptUpload = (id: number, title: string) => data(api.post<ReceivedUpload>(`${BASE}/uploads/${id}/accept`, { title }));
export const rejectUpload = (id: number, reason: string) => data(api.post<ReceivedUpload>(`${BASE}/uploads/${id}/reject`, { reason }));
export async function downloadUpload(id: number) {
  saveResponse(await api.get<Blob>(`${BASE}/uploads/${id}/file`, { responseType: "blob" }), `envio-${id}.pdf`);
}

export const fetchReceivedRequests = (answered: boolean) => data(api.get<ReceivedRequest[]>(`${BASE}/requests`, { params: { answered } }));
export const assignRequest = (id: number, userId: number) => data(api.post<ReceivedRequest>(`${BASE}/requests/${id}/assign`, { user_id: userId }));
export const answerRequest = (id: number, outcome: Outcome, answer: string) =>
  data(api.post<ReceivedRequest>(`${BASE}/requests/${id}/answer`, { outcome, answer }));

export const fetchPublishedTerms = () => data(api.get<PublishedTerm[]>(`${BASE}/terms`));
export const publishTerm = (payload: TermPayload) => data(api.post<PublishedTerm[]>(`${BASE}/terms`, payload));
export const fetchTermAnswers = (id: number) => data(api.get<TermAnswer[]>(`${BASE}/terms/${id}/decisions`));
export const retireTerm = (id: number) => api.delete(`${BASE}/terms/${id}`);

export const fetchPortalMessages = (status: MessageStatus) => data(api.get<PortalMessage[]>(`${BASE}/messages`, { params: { status } }));
export const retryPortalMessage = (id: number) => api.post(`${BASE}/messages/${id}/retry`);
export const offerInPortal = (serviceId: number, portal_bookable: boolean) => api.patch(`/clinic/services/${serviceId}`, { portal_bookable });

/** O que vem depois do `#` não sai do navegador de quem abre o link. */
export const portalLink = (institutionId: string, page: "" | "convite" | "senha" = "", token = "") =>
  `${window.location.origin}/portal/${institutionId}${page && `/${page}`}${token && `#${token}`}`;

export function portalErrorMessage(error: unknown): string {
  const key = `portalAdmin.errors.${authErrorCode(error)}`;
  return i18n.exists(key) ? i18n.t(key) : i18n.t("portalAdmin.errors.unknown");
}
