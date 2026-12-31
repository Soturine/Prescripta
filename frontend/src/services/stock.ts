import type { StockFilter, StockItem, StockItemWrite, StockMovement } from "../types/stock";
import { api } from "./api";
import { codedMessage } from "./errors";

const BASE = "/stock";
const data = async <T>(call: Promise<{ data: T }>) => (await call).data;
const keyed = (key: string) => ({ headers: { "Idempotency-Key": key } });

export const fetchStock = (q: string, show?: StockFilter) => data(api.get<StockItem[]>(`${BASE}/items`, { params: { q, show } }));
export const saveStockItem = (payload: StockItemWrite, id?: number) =>
  data(id ? api.put<StockItem>(`${BASE}/items/${id}`, payload) : api.post<StockItem>(`${BASE}/items`, payload));
export const enterStock = (id: number, payload: { lot: string; expires_on: string | null; quantity: number }, key: string) =>
  data(api.post<StockItem>(`${BASE}/items/${id}/entries`, payload, keyed(key)));
export const takeFromStock = (id: number, payload: { quantity: number; reason: string | null }, key: string) =>
  data(api.post<StockItem>(`${BASE}/items/${id}/exits`, payload, keyed(key)));
export const discardStock = (id: number, payload: { lot_id: number; quantity: number; reason: string }, key: string) =>
  data(api.post<StockItem>(`${BASE}/items/${id}/discards`, payload, keyed(key)));
export const countStock = (id: number, payload: { lot_id: number; counted: number; reason: string }, key: string) =>
  data(api.post<StockItem>(`${BASE}/items/${id}/counts`, payload, keyed(key)));
export const fetchMovements = (itemId: number) => data(api.get<StockMovement[]>(`${BASE}/movements`, { params: { item_id: itemId } }));
export const undoMovement = (id: number, reason: string) => data(api.post<StockItem>(`${BASE}/movements/${id}/undo`, { reason }));

export const stockErrorMessage = (error: unknown) => codedMessage(error, "stock.errors");
