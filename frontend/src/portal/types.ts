import type { Absences, Addendum, Answers, RecordForm } from "../types/record";
import type { Profession } from "../types/user";

export type Relation = "self" | "legal_representative" | "authorized";
export type Scope = "appointments" | "documents" | "requests";

export type Person = {
  patient_id: number;
  name: string;
  relation: Relation;
  scopes: Scope[];
  valid_until: string | null;
};

export type Me = {
  account_id: number;
  name: string;
  email: string;
  locale: string;
  institution_id: string;
  institution_name: string;
  timezone: string;
  contact: string | null;
  cancel_notice_hours: number;
  password_changed_at: string | null;
  password_reset_by_clinic_at: string | null;
  read_only: boolean;
  pending_notices: number;
  people: Person[];
};

export type InvitationPreview = {
  institution_id: string;
  institution_name: string;
  name: string;
  email: string;
  relation: Relation;
  has_account: boolean;
};

export type PortalAppointment = {
  id: number;
  status: string;
  version: number;
  starts_at: string;
  ends_at: string;
  timezone: string;
  location_name: string;
  service_name: string;
  practitioner_name: string;
  can_confirm: boolean;
  can_cancel: boolean;
  is_over: boolean;
  return_suggested_on: string | null;
};

export type BookingOptions = {
  services: { id: number; name: string; duration_minutes: number }[];
  locations: { id: number; name: string }[];
};

export type PortalSlots = {
  timezone: string;
  slots: { starts_at: string; practitioner_id: number; practitioner_name: string }[];
  next_from: string;
};

export type SharedItem = {
  id: number;
  kind: "document" | "record" | "guidance";
  title: string;
  shared_by_name: string;
  created_at: string;
  valid_until: string | null;
  opened: boolean;
};

export type SharedContent = SharedItem & {
  patient_id: number;
  text: string | null;
  record: {
    form: RecordForm;
    answers: Answers;
    absences: Absences;
    author_name: string;
    author_profession: Profession;
    author_credential: string | null;
    signed_at: string;
    addenda: Omit<Addendum, "id" | "reason">[];
  } | null;
  download_code: string | null;
  outdated: boolean;
};

export type Upload = {
  id: number;
  title: string;
  note: string | null;
  pages: number;
  byte_size: number;
  status: "waiting" | "accepted" | "rejected";
  created_at: string;
  reviewed_at: string | null;
  reason: string | null;
};

export const REQUEST_KINDS = ["correction", "copy", "deletion", "other"] as const;
export type RequestKind = (typeof REQUEST_KINDS)[number];

export type DataRequest = {
  id: number;
  kind: RequestKind;
  text: string;
  created_at: string;
  responsible: string | null;
  outcome: "done" | "partial" | "refused" | null;
  answer: string | null;
  answered_by: string | null;
  answered_at: string | null;
};

export type Term = {
  id: number;
  kind: "notice" | "consent";
  title: string;
  purpose: string;
  body: string;
  version: number;
  published_at: string;
  accepted: boolean | null;
  decided_at: string | null;
};

/** `real` envia, `simulated` só finge e `off` não existe nesta clínica. */
export type ChannelState = "real" | "simulated" | "off";

export type Preferences = {
  channels?: Partial<Record<"email" | "sms" | "whatsapp", ChannelState>>;
  by_email: boolean;
  by_sms: boolean;
  by_whatsapp: boolean;
  phone: string | null;
  timezone: string;
  quiet_start: number;
  quiet_end: number;
  email_failed_at: string | null;
  phone_failed_at: string | null;
};

export type PreferencesPayload = Omit<Preferences, "channels" | "email_failed_at" | "phone_failed_at"> & { locale: string };

export type Device = { id: number; device: string; created_at: string; expires_at: string; current: boolean };
export type Profile = { name: string; birth_date: string | null; phone: string | null; email: string | null };
