export type TimelineKind =
  | "visit"
  | "appointment"
  | "record"
  | "document"
  | "clinical_event"
  | "prescription_check"
  | "protocol";

export type TimelineItem = {
  kind: TimelineKind;
  source: { kind: TimelineKind; id: number; system: string | null };
  title: string;
  summary: string | null;
  occurred_at: string;
  precision: "instant" | "day" | "recorded";
  status: string;
  author: string | null;
  visit_id: number | null;
  restricted: boolean;
  addenda: number;
  follow_up_days: number | null;
};

export type CareTimeline = { items: TimelineItem[]; total: number; not_shown: TimelineKind[] };
