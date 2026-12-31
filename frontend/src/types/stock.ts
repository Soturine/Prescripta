import type { Capability } from "./user";

export const STOCK_CAPABILITIES = ["stock.use", "stock.manage"] as const satisfies readonly Capability[];
export const STOCK_FILTERS = ["low", "expired", "archived"] as const;
export type StockFilter = (typeof STOCK_FILTERS)[number];

export type StockLot = { id: number; code: string; expires_on: string | null; quantity: number; expired: boolean };
export type StockItemWrite = { sku: string; name: string; unit: string; minimum: number; archived: boolean };
export type StockItem = StockItemWrite & { id: number; available: number; expired: number; low: boolean; lots: StockLot[] };
export type StockMovement = {
  id: number;
  kind: "entry" | "exit" | "discard" | "count" | "undo";
  quantity: number;
  lot: string;
  reason: string | null;
  reverses_id: number | null;
  undone: boolean;
  author_name: string;
  created_at: string;
};
