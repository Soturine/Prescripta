import axios from "axios";

import i18n from "../i18n";
import type {
  Appointment,
  AppointmentAction,
  AppointmentEvent,
  BookingPayload,
  ClinicMetrics,
  ClinicSetup,
  DirectoryPatient,
  PatientRegistration,
  ReasonCode,
  ReschedulePayload,
  Slot,
  WaitlistEntry,
} from "../types/clinic";
import { api } from "./api";

type SetupResource = "locations" | "services" | "resources" | "availabilities" | "blocks";

export const fetchClinicSetup = async () => (await api.get<ClinicSetup>("/clinic/setup")).data;

export async function fetchAppointments(params: {
  starts_from: string;
  starts_until: string;
  location_id: number;
  practitioner_id?: number;
}) {
  return (await api.get<Appointment[]>("/clinic/appointments", { params })).data;
}

export async function fetchSlots(params: {
  service_id: number;
  location_id: number;
  practitioner_id?: number;
  date_from: string;
  days: number;
}) {
  return (await api.get<Slot[]>("/clinic/slots", { params })).data;
}

export async function searchDirectory(q: string) {
  return (await api.get<DirectoryPatient[]>("/clinic/patients", { params: { q } })).data;
}

export async function registerPatient(payload: PatientRegistration) {
  return (await api.post<DirectoryPatient>("/clinic/patients", payload)).data;
}

export async function bookAppointment(payload: BookingPayload, idempotencyKey: string) {
  const headers = { "Idempotency-Key": idempotencyKey };
  return (await api.post<Appointment>("/clinic/appointments", payload, { headers })).data;
}

export async function transitionAppointment(
  appointment: Appointment,
  action: AppointmentAction,
  reason?: ReasonCode,
) {
  const body = { action, expected_version: appointment.version, reason_code: reason ?? null };
  return (await api.post<Appointment>(`/clinic/appointments/${appointment.id}/transition`, body)).data;
}

export async function rescheduleAppointment(id: number, payload: ReschedulePayload) {
  return (await api.post<Appointment>(`/clinic/appointments/${id}/reschedule`, payload)).data;
}

export async function fetchAppointmentEvents(id: number) {
  return (await api.get<AppointmentEvent[]>(`/clinic/appointments/${id}/events`)).data;
}

export async function startEncounter(appointment: Appointment) {
  const params = { expected_version: appointment.version };
  return (await api.post<Appointment>(`/clinic/appointments/${appointment.id}/encounter`, null, { params })).data;
}

export async function finishEncounter(id: number, followUpDays: number | null) {
  return (await api.post<Appointment>(`/clinic/encounters/${id}/finish`, { follow_up_days: followUpDays })).data;
}

export const fetchWaitlist = async () => (await api.get<WaitlistEntry[]>("/clinic/waitlist")).data;

export async function joinWaitlist(payload: {
  patient_id: number;
  service_id: number;
  location_id: number;
  practitioner_id: number | null;
}) {
  return (await api.post<WaitlistEntry>("/clinic/waitlist", payload)).data;
}

export async function leaveWaitlist(id: number) {
  await api.delete(`/clinic/waitlist/${id}`);
}

export async function fetchClinicMetrics(params: { location_id: number; date_from: string; date_to: string }) {
  return (await api.get<ClinicMetrics>("/clinic/metrics", { params })).data;
}

export async function createSetupItem<Result = { id: number }>(
  resource: SetupResource,
  payload: Record<string, unknown>,
) {
  return (await api.post<Result>(`/clinic/${resource}`, payload)).data;
}

export async function removeSetupItem(resource: SetupResource, id: number) {
  await api.delete(`/clinic/${resource}/${id}`);
}

export async function dispatchReminders() {
  return (await api.post<{ sent: number; cancelled: number }>("/clinic/reminders/dispatch")).data;
}

export async function createInvite(payload: {
  patient_id: number;
  service_id: number;
  location_id: number;
  practitioner_id: number;
}) {
  return (await api.post<{ token: string; expires_at: string }>("/clinic/invites", payload)).data;
}

export async function fetchInviteSlots(token: string, dateFrom: string) {
  const body = { token, date_from: dateFrom };
  return (await api.post<{ timezone: string; location_name: string; slots: string[] }>("/public/booking/slots", body))
    .data;
}

export async function requestInviteSlot(token: string, startsAt: string) {
  return (await api.post<{ starts_at: string }>("/public/booking/request", { token, starts_at: startsAt })).data;
}

export function isConflict(error: unknown): boolean {
  return axios.isAxiosError(error) && error.response?.status === 409;
}

/** O servidor devolve um código estável; o texto é escolhido no idioma da interface. */
export function clinicErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const code: unknown = error.response?.data?.detail?.code;
    if (typeof code === "string" && i18n.exists(`schedule.errors.${code}`)) {
      return i18n.t(`schedule.errors.${code}`);
    }
    const byStatus = { 404: "not_found", 422: "invalid", 429: "throttled" }[error.response?.status ?? 0];
    if (byStatus) return i18n.t(`schedule.errors.${byStatus}`);
  }
  return i18n.t("schedule.errors.unknown");
}
