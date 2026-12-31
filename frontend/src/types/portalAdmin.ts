import type { DataRequest, Relation, Scope, Term, Upload } from "../portal/types";

export type { Relation, Scope };
export const RELATIONS = ["self", "legal_representative", "authorized"] as const satisfies readonly Relation[];
export const SCOPES = ["appointments", "documents", "requests"] as const satisfies readonly Scope[];

export type PortalAccess = {
  id: number;
  kind: "link" | "invitation";
  name: string;
  email: string;
  relation: Relation;
  scopes: Scope[];
  basis: string | null;
  valid_until: string | null;
  created_at: string;
  expires_at: string | null;
  blocked: boolean;
};

export type PortalInvite = {
  patient_id: number;
  name: string;
  email: string;
  relation: Relation;
  scopes: Scope[];
  basis: string | null;
  valid_until: string | null;
};

export type PortalSettings = { cancel_notice_hours: number; contact: string | null; sender_name: string | null };

export type PortalShare = {
  id: number;
  kind: "document" | "record" | "guidance";
  title: string;
  document_id: number | null;
  record_id: number | null;
  with_representatives: boolean;
  shared_by_name: string;
  created_at: string;
  valid_until: string | null;
  first_opened_at: string | null;
  viewers: string[];
  withheld_fields: string[];
  newer_addenda: number;
};

/** Quem leria hoje e, para um registro, o que não sai. */
export type PortalAudience = { patient: string[]; others: string[]; withheld_fields: string[] };
/** Sem título: quem administra acessos retira sem ler. */
export type ReleasedItem = Pick<PortalShare, "id" | "kind" | "shared_by_name" | "created_at" | "viewers">;

export type PortalSharePayload = {
  patient_id: number;
  document_id?: number;
  record_id?: number;
  text?: string;
  title?: string;
  replaces?: number;
  with_representatives: boolean;
  valid_until: string | null;
};

export type ReceivedUpload = Upload & { patient_id: number; patient_name: string; sent_by: string };
export type ReceivedRequest = DataRequest & { patient_id: number; patient_name: string; sent_by: string; assigned_user_id: number | null };
export const OUTCOMES = ["done", "partial", "refused"] as const;
export type Outcome = (typeof OUTCOMES)[number];

export type PublishedTerm = Omit<Term, "accepted" | "decided_at"> & { retired_at: string | null; accepted: number; declined: number };
export type TermPayload = Pick<Term, "kind" | "title" | "purpose" | "body"> & { replaces?: number };
export type TermAnswer = { name: string; accepted: boolean; created_at: string };

export const MESSAGE_STATUSES = ["dead", "pending", "sent", "delivered", "cancelled"] as const;
export type MessageStatus = (typeof MESSAGE_STATUSES)[number];
export type PortalMessage = {
  id: number;
  to: string;
  kind: string;
  channel: "email" | "sms" | "whatsapp";
  status: MessageStatus;
  attempts: number;
  problem: string | null;
  due_at: string;
  created_at: string;
  sent_at: string | null;
  delivered_at: string | null;
};
