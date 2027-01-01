import type { Capability } from "../types/user";
import { api } from "./api";

/** O que cada escopo exige de quem pede. O servidor confere de novo, no pedido e em cada uso. */
export const SCOPES: Record<string, Capability> = {
  "user/Patient.rs": "patient.read",
  "user/AllergyIntolerance.rs": "patient.read",
  "user/Condition.rs": "patient.read",
  "user/MedicationStatement.rs": "patient.read",
  "import/Bundle.c": "reconciliation.review",
  "cds/order-sign": "prescription.check",
};

/** Nome do texto de cada escopo no catálogo. */
export const scopeKey = (scope: string) => scope.replace(/[^A-Za-z]+/g, "_");

export type Connection = {
  id: number;
  name: string;
  purpose: string;
  scopes: string[];
  status: "waiting" | "active" | "expired" | "revoked";
  owner: string;
  mine: boolean;
  created_at: string;
  expires_at: string;
  last_used_at: string | null;
};
export type ConnectionRequest = { name: string; purpose: string; scopes: string[]; days: number };

export const fetchConnections = async () => (await api.get<Connection[]>("/connections")).data;
export const requestConnection = async (payload: ConnectionRequest) =>
  (await api.post<{ connection: Connection; token: string }>("/connections", payload)).data;
export const approveConnection = async (id: number) => (await api.post<Connection>(`/connections/${id}/approve`)).data;
export const revokeConnection = async (id: number) => { await api.delete(`/connections/${id}`); };

/** SMART App Launch de teste: ir ao outro prontuário, autorizar lá e voltar com os dados para revisão. */
export type SmartRequest = { issuer: string; launch: string | null; purpose: string; authorized_by: string; consent_confirmed: boolean };
export const fetchSmartIssuers = async () => (await api.get<string[]>("/integrations/smart/issuers")).data;
export const startSmart = async (payload: SmartRequest) =>
  (await api.post<{ authorize_url: string }>("/integrations/smart/start", payload)).data.authorize_url;
export const finishSmart = async (code: string, state: string) =>
  (await api.post<{ id: number }>("/integrations/smart/finish", { code, state })).data;

/** O que cada aviso exige da conexão. */
export const EVENTS = { "patient.changed": "user/Patient.rs", "import.reviewed": "import/Bundle.c" } as const;
export type WebhookEvent = keyof typeof EVENTS;
export type Webhook = { connection_id: number; url: string; events: WebhookEvent[]; created_at: string; paused_at: string | null };
export type Delivery = {
  message_id: string;
  event: WebhookEvent | "connection.test";
  status: "pending" | "sent" | "failed" | "dropped";
  attempts: number;
  response_code: number | null;
  problem: string | null;
  created_at: string;
  finished_at: string | null;
  next_attempt_at: string | null;
};
export const fetchWebhooks = async () => (await api.get<{ hosts: string[]; webhooks: Webhook[] }>("/connections/webhooks")).data;
export const saveWebhook = async (id: number, payload: { url: string; events: WebhookEvent[] }) =>
  (await api.put<{ webhook: Webhook; secret: string | null }>(`/connections/${id}/webhook`, payload)).data;
export const removeWebhook = async (id: number) => { await api.delete(`/connections/${id}/webhook`); };
export const resumeWebhook = async (id: number) => { await api.post(`/connections/${id}/webhook/resume`); };
export const testWebhook = async (id: number) => { await api.post(`/connections/${id}/webhook/test`); };
export const fetchDeliveries = async (id: number) => (await api.get<Delivery[]>(`/connections/${id}/webhook/deliveries`)).data;
