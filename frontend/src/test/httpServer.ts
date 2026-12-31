import type { AxiosResponse, InternalAxiosRequestConfig } from "axios";

export type Call = { method: string; path: string; body: Record<string, unknown> | null; params: Record<string, unknown>; headers: Record<string, unknown> };
export type Reply = unknown | ((call: Call) => unknown);

class Refusal {
  constructor(readonly status: number, readonly code: string) {}
}
export const refuse = (status: number, code: string) => new Refusal(status, code);

class Page {
  constructor(readonly items: unknown[], readonly total: number) {}
}
/** Uma página de uma lista maior: o total vai no cabeçalho, como no servidor. */
export const listed = (items: unknown[], total: number) => new Page(items, total);

/** Rotas de cada teste, por "MÉTODO /caminho". O que falta responde 404. */
export const server = { routes: {} as Record<string, Reply>, calls: [] as Call[] };
export const sent = (route: string) => server.calls.filter((call) => `${call.method} ${call.path}` === route);

export function startServer(routes: Record<string, Reply>) {
  server.routes = routes;
  server.calls = [];
}

/**
 * Para `vi.mock("axios", ...)`: o cliente, os interceptadores e a leitura de erros são os de verdade;
 * só o transporte é trocado.
 */
export async function fakeTransport(original: <T>() => Promise<T>) {
  const actual = await original<typeof import("axios")>();
  actual.default.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    const call: Call = {
      method: config.method!.toUpperCase(), path: config.url!, params: config.params ?? {}, headers: { ...config.headers },
      body: typeof config.data === "string" ? JSON.parse(config.data) : null,
    };
    server.calls.push(call);
    const route = `${call.method} ${call.path}` in server.routes ? server.routes[`${call.method} ${call.path}`] : refuse(404, "not_found");
    const given = typeof route === "function" ? route(call) : route;
    const refused = given instanceof Refusal ? given : null;
    let data: unknown = refused ? { detail: { code: refused.code, message: "texto do servidor" } } : given instanceof Page ? given.items : given;
    if (config.responseType === "blob") data = new Blob([refused ? JSON.stringify(data) : "conteudo"]);
    const response = { data, status: refused?.status ?? 200, statusText: "", headers: given instanceof Page ? { "x-total-count": String(given.total) } : {}, config } as AxiosResponse;
    if (refused) throw new actual.AxiosError("recusado", undefined, config, undefined, response);
    return response;
  };
  return actual;
}
