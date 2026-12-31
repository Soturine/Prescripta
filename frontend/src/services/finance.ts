import i18n from "../i18n";
import type {
  Bill, BillCreate, Billable, Charge, ChargeCreate, ChargeState, ChargeSummary, Closing, Currency, FinancePractitioner, FinanceProblem, FinanceReport,
  FinanceSettings, Movement, PackageCreate, PatientMoney, PayoutCreate, PayoutPreview, PayoutRule, PayoutRuleWrite, Price, PriceWrite,
  Receipt, SessionPackage, Settlement, StatementLine, StatementStatus,
} from "../types/finance";
import { api, saveResponse } from "./api";
import { codedMessage } from "./errors";

const BASE = "/finance";
export const FINANCE_PAGE_SIZE = 50;

const data = async <T>(call: Promise<{ data: T }>) => (await call).data;
const keyed = (key: string) => ({ headers: { "Idempotency-Key": key } });

export type Listed<T> = { items: T[]; total: number };
async function listed<T>(path: string, page: number, params: Record<string, unknown>): Promise<Listed<T>> {
  const response = await api.get<T[]>(`${BASE}/${path}`, {
    params: { ...params, limit: FINANCE_PAGE_SIZE, offset: (page - 1) * FINANCE_PAGE_SIZE },
  });
  return { items: response.data, total: Number(response.headers["x-total-count"] ?? response.data.length) };
}

export const fetchFinanceSettings = () => data(api.get<FinanceSettings>(`${BASE}/settings`));
export const saveFinanceCurrency = (currency: Currency) => data(api.put<FinanceSettings>(`${BASE}/settings`, { currency }));
export const fetchPrices = () => data(api.get<Price[]>(`${BASE}/prices`));
export const setPrice = (payload: PriceWrite) => data(api.post<Price>(`${BASE}/prices`, payload));

export const fetchBillable = (since: string, until: string) => data(api.get<Billable[]>(`${BASE}/billable`, { params: { since, until } }));
export const fetchCharges = (page: number, filters: { state?: ChargeState; q?: string }) => listed<ChargeSummary>("charges", page, filters);
export const fetchCharge = (id: number) => data(api.get<Charge>(`${BASE}/charges/${id}`));
export const createCharge = (payload: ChargeCreate, key: string) => data(api.post<Charge>(`${BASE}/charges`, payload, keyed(key)));
export const receivePayment = (id: number, payload: Settlement, key: string) => data(api.post<Charge>(`${BASE}/charges/${id}/receipts`, payload, keyed(key)));
export const spendCredit = (id: number, payload: Movement, key: string) => data(api.post<Charge>(`${BASE}/charges/${id}/credit`, payload, keyed(key)));
export const adjustCharge = (id: number, payload: Movement, key: string) => data(api.post<Charge>(`${BASE}/charges/${id}/adjustments`, payload, keyed(key)));
export const cancelCharge = (id: number, reason: string) => data(api.post<Charge>(`${BASE}/charges/${id}/cancel`, { reason }));
export const refundPayment = (entryId: number, payload: Movement, key: string) => data(api.post<Charge>(`${BASE}/entries/${entryId}/refunds`, payload, keyed(key)));
export const undoEntry = (entryId: number, reason: string) => api.post(`${BASE}/entries/${entryId}/undo`, { reason });
export const fetchReceipt = (entryId: number) => data(api.get<Receipt>(`${BASE}/entries/${entryId}/receipt`));

export const fetchPatientMoney = (id: number) => data(api.get<PatientMoney>(`${BASE}/patients/${id}`));
export const depositCredit = (id: number, payload: Settlement, key: string) => data(api.post<PatientMoney>(`${BASE}/patients/${id}/credit`, payload, keyed(key)));
export const returnCredit = (id: number, payload: Settlement, key: string) => data(api.post<PatientMoney>(`${BASE}/patients/${id}/credit/returns`, payload, keyed(key)));

export const fetchPackages = (page: number, patientId?: number) => listed<SessionPackage>("packages", page, { patient_id: patientId });
export const sellPackage = (payload: PackageCreate, key: string) => data(api.post<SessionPackage>(`${BASE}/packages`, payload, keyed(key)));
export const spendSession = (packageId: number, appointmentId: number) => data(api.post<SessionPackage>(`${BASE}/packages/${packageId}/uses`, { appointment_id: appointmentId }));
export const returnSession = (packageId: number, useId: number) => data(api.delete<SessionPackage>(`${BASE}/packages/${packageId}/uses/${useId}`));
export const closePackage = (id: number) => data(api.post<SessionPackage>(`${BASE}/packages/${id}/close`));

export const fetchBills = (page: number, filters: { kind?: Bill["kind"]; state?: ChargeState }) => listed<Bill>("bills", page, filters);
export const fetchBill = (id: number) => data(api.get<Bill>(`${BASE}/bills/${id}`));
export const createBill = (payload: BillCreate, key: string) => data(api.post<Bill>(`${BASE}/bills`, payload, keyed(key)));
export const payBill = (id: number, payload: Settlement, key: string) => data(api.post<Bill>(`${BASE}/bills/${id}/payments`, payload, keyed(key)));
export const cancelBill = (id: number, reason: string) => data(api.post<Bill>(`${BASE}/bills/${id}/cancel`, { reason }));
export const fetchPractitioners = () => data(api.get<FinancePractitioner[]>(`${BASE}/practitioners`));
export const fetchPayoutRules = () => data(api.get<PayoutRule[]>(`${BASE}/payout-rules`));
export const setPayoutRule = (payload: PayoutRuleWrite) => data(api.post<PayoutRule>(`${BASE}/payout-rules`, payload));
export const previewPayout = (practitionerId: number, through: string) => data(api.get<PayoutPreview>(`${BASE}/payouts/preview`, { params: { practitioner_id: practitionerId, through } }));
export const createPayout = (payload: PayoutCreate, key: string) => data(api.post<Bill>(`${BASE}/payouts`, payload, keyed(key)));

export const importStatement = (content: string, account: string) => data(api.post<{ added: number; repeated: number }>(`${BASE}/statement`, { content, account }));
export const fetchStatement = (page: number, status: StatementStatus) => listed<StatementLine>("statement", page, { status });
export const matchLine = (id: number, entryId: number) => data(api.post<StatementLine>(`${BASE}/statement/${id}/match`, { entry_id: entryId }));
export const ignoreLine = (id: number, reason: string) => data(api.post<StatementLine>(`${BASE}/statement/${id}/ignore`, { reason }));
export const reopenLine = (id: number) => data(api.post<StatementLine>(`${BASE}/statement/${id}/reopen`));

export const fetchClosings = () => data(api.get<Closing[]>(`${BASE}/closings`));
export const closePeriod = (through: string) => data(api.post<Closing>(`${BASE}/closings`, { through }));
export const reopenPeriod = (reason: string) => data(api.post<Closing>(`${BASE}/closings/reopen`, { reason }));
export const fetchProblems = () => data(api.get<FinanceProblem[]>(`${BASE}/problems`));
export const fetchReport = (since: string, until: string) => data(api.get<FinanceReport>(`${BASE}/report`, { params: { since, until } }));
export async function downloadLedger(since: string, until: string) {
  saveResponse(await api.post<Blob>(`${BASE}/exports`, null, { params: { since, until }, responseType: "blob" }), `financeiro-${since}-${until}.csv`);
}

export const financeErrorMessage = (error: unknown) => codedMessage(error, "finance.errors");
export const methodLabel = (method: string) => i18n.t(`finance.methods.${method}`);
