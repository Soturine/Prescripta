import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";
import axios, { isAxiosError } from "axios";

import i18n from "../i18n";
import { baseURL, saveResponse } from "../services/api";
import { networkDefaults } from "../services/network";
import type {
  BookingOptions,
  ChannelState,
  DataRequest,
  Device,
  InvitationPreview,
  Me,
  PortalAppointment,
  PortalSlots,
  Preferences,
  PreferencesPayload,
  Profile,
  RequestKind,
  SharedContent,
  SharedItem,
  Term,
  Upload,
} from "./types";

/** Cliente próprio: a sessão do paciente e a da equipe nunca compartilham cookie, memória nem saída. */
export const http = axios.create({ baseURL: `${baseURL}/portal`, withCredentials: true });

// A conta que esta aba mostra. O cookie é do navegador inteiro: outra aba pode ter entrado com outra conta,
// e o servidor recusa o pedido em vez de agir por ela.
let account: number | null = null;
http.interceptors.request.use((config) => {
  if (account !== null && config.url !== "/me") config.headers.set("X-Portal-Account", String(account));
  return config;
});

// Pedido de arquivo recebe o erro também como arquivo; aqui ele volta a ser texto com código.
http.interceptors.response.use(undefined, async (error: unknown) => {
  if (isAxiosError(error) && error.response?.data instanceof Blob) {
    error.response.data = await error.response.data.text().then(JSON.parse).catch(() => null);
  }
  throw error;
});

export function errorCode(error: unknown): string {
  if (!isAxiosError(error)) return "unknown";
  if (error.response?.status === 429) return "throttled";
  if (error.response?.status === 422 && Array.isArray(error.response.data?.detail)) return "invalid";
  return error.response?.data?.detail?.code ?? "unknown";
}

export function errorText(error: unknown): string {
  const key = `portal.errors.${errorCode(error)}`;
  return i18n.exists(key) ? i18n.t(key) : i18n.t("portal.errors.unknown");
}

export const ME = ["me"];
const ENDED = ["ended"];

const clearData = (client: QueryClient) => client.removeQueries({ predicate: (query) => query.queryKey[0] !== ME[0] });

/** A sessão acabou no servidor: nada do que foi carregado fica nesta aba. */
export function forget(client: QueryClient, ended = false) {
  account = null;
  clearData(client);
  client.getMutationCache().clear();
  client.setQueryData(ENDED, ended);
  client.setQueryData(ME, null);
}

export const sessionEnded = (client: QueryClient) => client.getQueryData<boolean>(ENDED) ?? false;

// Um aviso novo saiu, um acesso mudou ou outra conta entrou no meio do uso: a conta é lida de novo.
const REREAD = ["terms_pending", "access_not_found", "not_found", "account_changed"];

export function createPortalClient(): QueryClient {
  const onError = (error: unknown) => {
    const code = errorCode(error);
    if (code === "portal_session_ended") forget(client, true);
    if (REREAD.includes(code)) void client.invalidateQueries({ queryKey: ME });
  };
  const client: QueryClient = new QueryClient({
    defaultOptions: {
      queries: { ...networkDefaults.queries, retry: false, refetchOnWindowFocus: false },
      mutations: networkDefaults.mutations,
    },
    queryCache: new QueryCache({
      onError,
      onSuccess: (found, query) => {
        if (query.queryKey[0] !== ME[0]) return;
        const next = (found as Me | null)?.account_id ?? null;
        if (next === account) return;
        if (account !== null) clearData(client);
        account = next;
      },
    }),
    mutationCache: new MutationCache({ onError }),
  });
  return client;
}

const data = async <T>(call: Promise<{ data: T }>) => (await call).data;

export async function fetchMe(): Promise<Me | null> {
  try {
    return await data(http.get<Me>("/me"));
  } catch (error) {
    if (errorCode(error) === "portal_session_ended") return null;
    throw error;
  }
}

type DemoAccount = { institution_id: string; name: string; email: string; password: string };
export const fetchDemoAccounts = () => data(http.get<DemoAccount[]>("/demo-accounts"));
export const login = (payload: { institution_id: string; email: string; password: string }) => http.post("/login", payload);
export const previewInvitation = (token: string) => data(http.post<InvitationPreview>("/invitations/preview", { token }));
export const acceptInvitation = (payload: { token: string; birth_date: string; password: string; locale: string; mail_proof?: string }) =>
  http.post("/invitations/accept", payload);
/** Se o e-mail sai de verdade. Vale para a instalação inteira, por isso a rota não é do portal. */
export const fetchMailState = async () => (await axios.get<{ mail: ChannelState }>(`${baseURL}/auth/options`)).data.mail;
export const askForPassword = (institution_id: string, email: string) => http.post("/password/forgotten", { institution_id, email });
export const resetPassword = (token: string, new_password: string) => http.post("/password/reset", { token, new_password });

export const logout = () => http.post("/account/logout");
export const fetchDevices = () => data(http.get<Device[]>("/account/sessions"));
export const endDevice = (id: number) => http.delete(`/account/sessions/${id}`);
export const changePassword = (password: string, new_password: string) => http.post("/account/password", { password, new_password });
export const fetchPreferences = () => data(http.get<Preferences>("/account/preferences"));
export const savePreferences = (payload: PreferencesPayload) => data(http.put<Preferences>("/account/preferences", payload));
export const fetchTerms = () => data(http.get<Term[]>("/account/terms"));
export const decideTerm = (id: number, accepted: boolean) => data(http.post<Term[]>(`/account/terms/${id}`, { accepted }));

export async function exportData(patientId: number, password: string) {
  saveResponse(await http.post<Blob>(`/account/export/${patientId}`, { password }, { responseType: "blob" }), "meus-dados.zip");
}

const ofPatient = (id: number, what: string) => `/patients/${id}/${what}`;

export const fetchAppointments = (patient: number) => data(http.get<PortalAppointment[]>(ofPatient(patient, "appointments")));
export const fetchBookingOptions = (patient: number) => data(http.get<BookingOptions>(ofPatient(patient, "booking-options")));
export const fetchSlots = (patient: number, params: { service_id: number; location_id: number; date_from: string }) =>
  data(http.get<PortalSlots>(ofPatient(patient, "slots"), { params }));
export const book = (
  patient: number,
  payload: { service_id: number; location_id: number; practitioner_id: number; starts_at: string },
) => data(http.post<PortalAppointment>(ofPatient(patient, "appointments"), payload));
export const changeAppointment = (item: PortalAppointment, action: "confirm" | "cancel") =>
  data(http.post<PortalAppointment>(`/appointments/${item.id}/${action}`, { expected_version: item.version }));

export async function saveCalendar(id: number) {
  saveResponse(await http.get<Blob>(`/appointments/${id}/calendar`, { responseType: "blob" }), "compromisso.ics");
}

export const fetchShares = (patient: number) => data(http.get<SharedItem[]>(ofPatient(patient, "shares")));
export const openShare = (id: number) => data(http.get<SharedContent>(`/shares/${id}`));

export async function saveShare(id: number, code: string) {
  saveResponse(await http.get<Blob>(`/shares/${id}/file`, { params: { code }, responseType: "blob" }), `documento-${id}.pdf`);
}

export const fetchUploads = (patient: number) => data(http.get<Upload[]>(ofPatient(patient, "uploads")));
export const sendUpload = (patient: number, payload: { title: string; note: string | null; content_base64: string }) =>
  data(http.post<Upload>(ofPatient(patient, "uploads"), payload));
export const fetchRequests = (patient: number) => data(http.get<DataRequest[]>(ofPatient(patient, "requests")));
export const sendRequest = (patient: number, payload: { kind: RequestKind; text: string }) =>
  data(http.post<DataRequest>(ofPatient(patient, "requests"), payload));
export const fetchProfile = (patient: number) => data(http.get<Profile>(ofPatient(patient, "profile")));
