import type { Limit, Module } from "./organization";

/** Cobrança do Prescripta à organização. Não tem nada a ver com o que a clínica cobra do paciente. */
export type BillingInterval = "month" | "year";
export type SubscriptionStatus = "incomplete" | "incomplete_expired" | "trialing" | "active" | "past_due" | "unpaid" | "paused" | "canceled";
export type InvoiceStatus = "draft" | "open" | "paid" | "uncollectible" | "void";

export type BillingPrice = {
  id: number;
  plan: string;
  interval: BillingInterval;
  currency: string;
  amount: number;
  trial_days: number;
  retired: boolean;
};
export type BillingPriceCreate = Omit<BillingPrice, "id" | "retired">;
export type PlanOption = BillingPrice & { current: boolean; loses: Module[]; over: Limit[] };
export type SubscriptionState = {
  price: BillingPrice;
  pending_price: BillingPrice | null;
  status: SubscriptionStatus;
  period_end: string;
  cancelling: boolean;
  late_since: string | null;
  writes_until: string | null;
  synced_at: string;
};
export type Subscription = {
  provider: "off" | "simulated" | "stripe";
  subscription: SubscriptionState | null;
  waiting_checkout: string | null;
  trial_available: boolean;
  options: PlanOption[];
  invoices: { id: number; status: InvoiceStatus; amount: number; currency: string; issued_on: string; paid_on: string | null }[];
};
export type SimulatedCheckout = Pick<BillingPrice, "plan" | "interval" | "currency" | "amount" | "trial_days"> & { status: string };
export type Outcome = "paid" | "declined";

export type PlatformSubscription = Pick<SubscriptionState, "price" | "status" | "period_end" | "cancelling"> & {
  institution_id: string;
  institution_name: string;
};
export type BillingEvent = {
  id: number;
  provider: string;
  kind: string;
  attempts: number;
  repeats: number;
  problem: string | null;
  received_at: string;
  handled_at: string | null;
};
export type Reconciliation = { checked: number; changed: number; unavailable: number };
