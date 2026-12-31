import type {
  BillingEvent, BillingPrice, BillingPriceCreate, Outcome, PlatformSubscription, Reconciliation, SimulatedCheckout, Subscription,
} from "../types/billing";
import { api } from "./api";
import { codedMessage } from "./errors";

const data = async <T>(call: Promise<{ data: T }>) => (await call).data;
const keyed = (key: string) => ({ headers: { "Idempotency-Key": key } });

export const fetchSubscription = () => data(api.get<Subscription>("/subscription"));
export const openCheckout = (priceId: number, key: string) => data(api.post<{ url: string | null }>("/subscription/checkouts", { price_id: priceId }, keyed(key)));
export const changePlan = (priceId: number, key: string) => data(api.post<Subscription>("/subscription/change", { price_id: priceId }, keyed(key)));
export const cancelSubscription = () => data(api.post<Subscription>("/subscription/cancel"));
export const refreshSubscription = () => data(api.post<Subscription>("/subscription/refresh"));
export const openInvoicePage = () => data(api.post<{ url: string }>("/subscription/payment"));
export const resumeSubscription = () => data(api.post<Subscription>("/subscription/resume"));
export const fetchSimulatedCheckout = (reference: string) => data(api.get<SimulatedCheckout>(`/subscription/simulator/${reference}`));
export const paySimulatedCheckout = (reference: string, outcome: Outcome) => api.post(`/subscription/simulator/${reference}`, { outcome });

const PLATFORM = "/platform/billing";
export const fetchPlanPrices = () => data(api.get<BillingPrice[]>(`${PLATFORM}/prices`));
export const addPlanPrice = (payload: BillingPriceCreate) => data(api.post<BillingPrice>(`${PLATFORM}/prices`, payload));
export const retirePlanPrice = (id: number) => data(api.post<BillingPrice>(`${PLATFORM}/prices/${id}/retire`));
export const fetchSubscriptions = () => data(api.get<PlatformSubscription[]>(`${PLATFORM}/subscriptions`));
export const fetchBillingEvents = () => data(api.get<BillingEvent[]>(`${PLATFORM}/events`, { params: { limit: 50 } }));
export const reconcileBilling = () => data(api.post<Reconciliation>(`${PLATFORM}/reconcile`));
export const advanceSimulated = (institutionId: string, outcome: Outcome) => api.post(`${PLATFORM}/simulator/${institutionId}/advance`, { outcome });

export const billingErrorMessage = (error: unknown) => codedMessage(error, "billing.errors");
