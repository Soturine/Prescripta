export type AppointmentStatus =
  | "requested"
  | "scheduled"
  | "confirmed"
  | "checked_in"
  | "in_progress"
  | "completed"
  | "cancelled"
  | "no_show";

export type AppointmentAction = "approve" | "confirm" | "check_in" | "cancel" | "no_show";

export const REASON_CODES = [
  "patient_request",
  "practitioner_unavailable",
  "clinic_unavailable",
  "duplicate",
  "fit_in",
  "other",
] as const;
export type ReasonCode = (typeof REASON_CODES)[number];

export type Named = { id: number; name: string };
export type ClinicLocation = Named & { timezone: string };
export type ClinicService = Named & { duration_minutes: number; buffer_minutes: number; portal_bookable: boolean };
export type ClinicResource = Named & { location_id: number };

/** Hora local da unidade; `weekday` 0 é segunda-feira. */
export type Availability = {
  id: number;
  practitioner_id: number;
  location_id: number;
  weekday: number;
  start_time: string;
  end_time: string;
  valid_from: string;
  valid_until: string | null;
};

export type BlockKind = "holiday" | "vacation" | "block";
export type ClinicBlock = {
  id: number;
  location_id: number | null;
  practitioner_id: number | null;
  kind: BlockKind;
  starts_at: string;
  ends_at: string;
};

export type ClinicSetup = {
  locations: ClinicLocation[];
  services: ClinicService[];
  resources: ClinicResource[];
  practitioners: Named[];
  availabilities: Availability[];
  blocks: ClinicBlock[];
  public_booking_enabled: boolean;
};

export type DirectoryPatient = Named & { birth_date: string | null };
export type PatientRegistration = { name: string; birth_date: string; phone: string | null; email: string | null };
export type Slot = { starts_at: string; ends_at: string; practitioner: Named };

export type Appointment = {
  id: number;
  status: AppointmentStatus;
  origin: string;
  version: number;
  starts_at: string;
  ends_at: string;
  reminder_opt_in: boolean;
  patient: Named;
  practitioner: Named;
  location: ClinicLocation;
  service: ClinicService;
  resource: ClinicResource | null;
  encounter: {
    id: number;
    started_at: string;
    finished_at: string | null;
    follow_up_days: number | null;
  } | null;
  series: { id: number; every_weeks: number; count: number; position: number; detached: boolean } | null;
};

export type SeriesPlan = Omit<BookingPayload, "fit_in" | "waitlist_id"> & {
  every_weeks: number;
  count: number;
  skip_dates: string[];
};
export type SeriesDate = { date: string; starts_at: string | null; problem: string | null };
export type SeriesChange = { changed: number; kept: number[] };

export type AppointmentEvent = {
  id: number;
  action: string;
  from_status: AppointmentStatus | null;
  to_status: AppointmentStatus;
  reason_code: ReasonCode | null;
  details: Record<string, unknown>;
  actor_user_id: number | null;
  occurred_at: string;
};

export type BookingPayload = {
  patient_id: number;
  practitioner_id: number;
  location_id: number;
  service_id: number;
  resource_id: number | null;
  starts_at: string;
  reminder_opt_in: boolean;
  fit_in: boolean;
  waitlist_id: number | null;
};

export type ReschedulePayload = {
  starts_at: string;
  practitioner_id: number;
  expected_version: number;
  reason_code: ReasonCode;
  fit_in: boolean;
};

export type WaitlistEntry = {
  id: number;
  status: string;
  created_at: string;
  patient: Named;
  service: ClinicService;
  location: ClinicLocation;
  practitioner: Named | null;
};

export type ClinicMetrics = {
  timezone: string;
  date_from: string;
  date_to: string;
  by_status: Record<AppointmentStatus, number>;
  offered_minutes: number;
  booked_minutes: number;
  occupancy_rate: number | null;
  attended_or_missed: number;
  no_show_rate: number | null;
  waited_count: number;
  median_wait_minutes: number | null;
};
