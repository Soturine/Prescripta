import { vi } from "vitest";

import type { Listed } from "../services/api";

/** A página que o servidor devolveria para estes itens. */
export const listed = <T,>(...items: T[]): Listed<T> => ({ items, total: items.length });

/** Uma busca do servidor que devolve sempre estes itens. */
export const finds = <T,>(...items: T[]) => vi.fn(async (): Promise<Listed<T>> => listed(...items));
