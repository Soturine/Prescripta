/** Roda a API do projeto em Python dentro da aba. Nada sai para a rede depois da abertura. */
import boot from "./boot.py?raw";
import type { DemoReply, DemoRequest } from "./protocol";

type Python = {
  unpackArchive(data: Uint8Array, format: string, options: { extractDir: string }): void;
  runPythonAsync(code: string): Promise<unknown>;
  toPy(value: unknown): unknown;
  globals: { get(name: string): (...args: unknown[]) => Promise<PythonReply>; set(name: string, value: string): void };
};
type PythonReply = {
  toJs(options: { create_proxies: false }): [number, [string, string][], Uint8Array<ArrayBuffer>];
  destroy(): void;
};
type Files = Record<string, { size: number; version: string }>;
type Scope = {
  location: Location;
  /** O idioma da página, que dá nome ao worker: os dados fictícios nascem nele. */
  name: string;
  postMessage(message: DemoReply, transfer: Transferable[]): void;
  onmessage: ((event: MessageEvent<DemoRequest>) => void) | null;
};

const scope = self as unknown as Scope;
const runtime = new URL(`${import.meta.env.BASE_URL}runtime/`, scope.location.origin).href;
const send = (message: DemoReply, transfer: Transferable[] = []) => scope.postMessage(message, transfer);

async function checked(url: string, init?: RequestInit) {
  const response = await fetch(url, init);
  if (!response.ok || !response.body) throw new Error(`${response.status} ${url}`);
  return response as Response & { body: ReadableStream<Uint8Array<ArrayBuffer>> };
}

/** Baixa tudo de uma vez, contando os bytes já descompactados: é o único total que se conhece antes. */
async function downloadAll(): Promise<Map<string, Uint8Array<ArrayBuffer>>> {
  const files = (await (await checked(`${runtime}files.json`, { cache: "no-cache" })).json()) as Files;
  const total = Object.values(files).reduce((sum, file) => sum + file.size, 0);
  let received = 0;
  let shown = -1;
  const entries = Object.entries(files).map(async ([name, { size, version }]) => {
    const data = new Uint8Array(size);
    let offset = 0;
    const reader = (await checked(`${runtime}${name}?v=${version}`)).body.getReader();
    for (let part = await reader.read(); !part.done; part = await reader.read()) {
      data.set(part.value, offset);
      offset += part.value.length;
      received += part.value.length;
      const percent = Math.floor((received / total) * 100);
      if (percent > shown) send({ type: "progress", step: "download", percent: (shown = percent) });
    }
    if (offset !== size) throw new Error(`${name}: ${offset} de ${size} bytes`);
    return [name, data] as const;
  });
  return new Map(await Promise.all(entries));
}

async function start() {
  const files = await downloadAll();
  send({ type: "progress", step: "start" });
  // O Pyodide pede os próprios arquivos por `fetch`: recebe os já baixados, e nenhum outro endereço.
  for (const name of ["XMLHttpRequest", "WebSocket", "EventSource"]) {
    Object.defineProperty(scope, name, { value: undefined });
  }
  Object.defineProperty(scope, "fetch", {
    value: async (input: RequestInfo | URL) => {
      const name = String(input instanceof Request ? input.url : input).replace(runtime, "");
      const data = files.get(name);
      if (!data) throw new TypeError(`A demonstração não acessa a rede: ${name}`);
      return new Response(data, { headers: { "Content-Type": name.endsWith(".wasm") ? "application/wasm" : "application/octet-stream" } });
    },
  });
  const { loadPyodide } = (await import(/* @vite-ignore */ `${runtime}pyodide.mjs`)) as {
    loadPyodide(options: { indexURL: string }): Promise<Python>;
  };
  const python = await loadPyodide({ indexURL: runtime });
  python.unpackArchive(files.get("server.zip")!, "zip", { extractDir: "/srv" });
  files.clear();
  await python.runPythonAsync('import sys; sys.path[:0] = ["/srv/backend", "/srv/site"]');
  python.globals.set("demo_locale", scope.name);
  await python.runPythonAsync(boot);
  return python;
}

const ready = start();
ready.then(
  () => send({ type: "ready" }),
  (error: unknown) => send({ type: "failed", message: String(error) }),
);

scope.onmessage = async ({ data }) => {
  try {
    const python = await ready;
    const reply = await python.globals.get("handle")(
      data.method,
      data.path,
      python.toPy(data.headers),
      python.toPy(new Uint8Array(data.body)),
    );
    const [status, headers, content] = reply.toJs({ create_proxies: false });
    reply.destroy();
    const body = content.slice().buffer;
    send({ type: "reply", id: data.id, status, headers, body }, [body]);
  } catch (error) {
    send({ type: "reply", id: data.id, error: String(error) });
  }
};
