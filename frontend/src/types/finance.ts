import type { Capability } from "./user";

/** Toda quantia é inteira, na menor unidade da moeda. Só a tela põe vírgula. */
export const CURRENCIES = ["BRL", "EUR", "USD", "GBP", "ARS", "CLP", "PYG", "UYU", "MXN"] as const;
export type Currency = (typeof CURRENCIES)[number];

export const METHODS = ["pix", "cash", "card_terminal", "transfer", "other"] as const;
export type Method = (typeof METHODS)[number];

export const CHARGE_STATES = ["open", "partial", "overdue", "paid", "cancelled"] as const;
export type ChargeState = (typeof CHARGE_STATES)[number];

export const EXPENSE_CATEGORIES = ["rent", "utilities", "supplies", "services", "taxes", "equipment", "other"] as const;
export type ExpenseCategory = (typeof EXPENSE_CATEGORIES)[number];

export type EntryKind = "charge" | "adjustment" | "receipt" | "refund" | "credit_deposit" | "credit_use" | "credit_return" | "bill" | "payment";

export const FINANCE_CAPABILITIES = ["finance.receive", "finance.manage"] as const satisfies readonly Capability[];

export type FinanceSettings = { currency: Currency; closed_through: string | null; currency_locked: boolean };
export type Price = { id: number; service_id: number; service_name: string; amount: number; valid_from: string };
export type PriceWrite = { service_id: number; amount: number; valid_from: string };

export type ChargeLineWrite = {
  appointment_id?: number;
  service_id?: number;
  description?: string;
  quantity?: number;
  unit_amount?: number;
  discount?: number;
};
export type ChargeCreate = { patient_id: number | null; payer_name: string | null; due_on: string; lines: ChargeLineWrite[] };
export type Settlement = { amount: number; method: Method; reference: string | null; occurred_on: string };
export type Movement = { amount: number; reason?: string | null };

export type ChargeLine = {
  id: number;
  service_id: number | null;
  appointment_id: number | null;
  description: string;
  quantity: number;
  unit_amount: number;
  discount: number;
  total: number;
};
export type Entry = {
  id: number;
  kind: EntryKind;
  effect: number;
  method: Method | null;
  reference: string | null;
  reason: string | null;
  occurred_on: string;
  receipt_number: number | null;
  reverses_id: number | null;
  refundable: number;
  undoable: boolean;
  author_name: string;
  created_at: string;
};
export type ChargeSummary = {
  id: number;
  number: number;
  patient_id: number | null;
  payer_name: string;
  total: number;
  left: number;
  state: ChargeState;
  issued_on: string;
  due_on: string;
};
export type Charge = ChargeSummary & { lines: ChargeLine[]; entries: Entry[]; package_id: number | null; credit: number };

export type Billable = {
  appointment_id: number;
  patient_id: number;
  patient_name: string;
  service_id: number;
  service_name: string;
  practitioner_name: string;
  starts_at: string;
  timezone: string;
  price: number | null;
  package_id: number | null;
};
export type PatientMoney = { patient_id: number; patient_name: string; credit: number; open: number; entries: Entry[] };

export type PackageCreate = {
  patient_id: number;
  service_id: number;
  sessions: number;
  unit_amount?: number;
  discount?: number;
  due_on: string;
  expires_on: string | null;
};
export type SessionPackage = {
  id: number;
  patient_id: number;
  patient_name: string;
  service_id: number;
  service_name: string;
  charge_id: number;
  charge_state: ChargeState;
  sessions: number;
  used: number;
  expires_on: string | null;
  closed: boolean;
  uses: { id: number; appointment_id: number; starts_at: string; practitioner_name: string }[];
};

export type BillCreate = { payee_name: string; category: ExpenseCategory; description: string | null; amount: number; due_on: string };
export type PayoutItem = {
  line_id: number;
  use_id: number | null;
  starts_at: string;
  service_name: string;
  patient_name: string;
  base_amount: number;
  percent: string;
  amount: number;
};
export type Bill = {
  id: number;
  kind: "expense" | "payout";
  payee_name: string;
  category: ExpenseCategory | "payout";
  description: string | null;
  total: number;
  left: number;
  state: ChargeState;
  issued_on: string;
  due_on: string;
  entries: Entry[];
  items: PayoutItem[];
};
export type PayoutRule = {
  id: number;
  practitioner_id: number;
  practitioner_name: string;
  service_id: number | null;
  service_name: string | null;
  percent: string;
  valid_from: string;
};
export type PayoutRuleWrite = { practitioner_id: number; service_id: number | null; percent: string; valid_from: string };
export type PayoutPreview = {
  practitioner_id: number;
  practitioner_name: string;
  through: string;
  total: number;
  items: PayoutItem[];
  without_rule: number;
};
export type FinancePractitioner = { id: number; name: string; active: boolean };
export type PayoutCreate = { practitioner_id: number; through: string; due_on: string; expected_total: number };

export type StatementStatus = "waiting" | "matched" | "ignored";
export type StatementLine = {
  id: number;
  occurred_on: string;
  amount: number;
  description: string;
  account: string;
  status: StatementStatus;
  ignored_reason: string | null;
  entry_id: number | null;
  candidates: { entry_id: number; occurred_on: string; kind: EntryKind; method: Method | null; party: string; days_apart: number }[];
};

export type Closing = {
  id: number;
  through: string;
  entries: number;
  ledger_sha256: string;
  closed_by_name: string;
  created_at: string;
  reopened_at: string | null;
  reopen_reason: string | null;
};
export type FinanceProblem = { kind: "unbalanced_entry" | "charge_differs" | "bill_differs" | "closing_differs"; id: number };
export type ReportPart = { key: string; label: string | null; amount: number };
export type FinanceReport = {
  currency: Currency;
  since: string;
  until: string;
  charged: number;
  adjusted: number;
  received: number;
  refunded: number;
  spent: number;
  paid_out: number;
  credit_held: number;
  open: number;
  overdue: number;
  owed: number;
  by_method: ReportPart[];
  by_service: ReportPart[];
  by_month: ReportPart[];
};
export type Receipt = {
  number: number;
  institution_name: string;
  currency: Currency;
  payer_name: string;
  amount: number;
  refunded: number;
  method: Method;
  occurred_on: string;
  charge_number: number | null;
  lines: ChargeLine[];
  issued_by: string;
};
