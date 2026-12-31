/** Roda a API do projeto em Python dentro da aba. Nada sai para a rede depois da abertura. */
import boot from "./boot.py?raw";
import type { DemoReply, DemoRequest } from "./protocol";

type Python = {
  FS: { mkdirTree(path: string): void };
  unpackArchive(data: Uint8Array, format: string, options: { extractDir: string }): void;
  runPythonAsync(code: string): Promise<unknown>;
  toPy(value: unknown): unknown;
  globals: { get(name: string): (...args: unknown[]) => Promise<PythonReply> };
};
type PythonReply = {
  toJs(options: { create_proxies: false }): [number, [string, string][], Uint8Array<ArrayBuffer>];
  destroy(): void;
};

type Scope = {
  location: Location;
  postMessage(message: DemoReply, transfer: Transferable[]): void;
  onmessage: ((event: MessageEvent<DemoRequest>) => void) | null;
};
const scope = self as unknown as Scope;
const runtime = new URL(`${import.meta.env.BASE_URL}runtime/`, scope.location.origin).href;
const send = (message: DemoReply, transfer: Transferable[] = []) => scope.postMessage(message, transfer);

async function download(url: string): Promise<Uint8Array> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status} ${url}`);
  return new Uint8Array(await response.arrayBuffer());
}

async function start() {
  send({ type: "progress", step: "download" });
  const [{ loadPyodide }, server] = await Promise.all([
    import(/* @vite-ignore */ `${runtime}pyodide.mjs`) as Promise<{
      loadPyodide(options: { indexURL: string }): Promise<Python>;
    }>,
    download(`${runtime}server.zip`),
  ]);
  const python = await loadPyodide({ indexURL: runtime });
  send({ type: "progress", step: "start" });
  python.unpackArchive(server, "zip", { extractDir: "/srv" });
  await python.runPythonAsync('import sys; sys.path[:0] = ["/srv/backend", "/srv/site"]');
  // Daqui em diante o código da demonstração não tem como chamar servidor algum.
  for (const name of ["fetch", "XMLHttpRequest", "WebSocket", "EventSource"]) {
    Object.defineProperty(scope, name, { value: undefined });
  }
  await python.runPythonAsync(boot);
  return python;
}

const ready = start();
ready.then(
  () => send({ type: "ready" }),
  (error: unknown) => send({ type: "failed", message: String(error) }),
);

scope.onmessage = async ({ data }: MessageEvent<DemoRequest>) => {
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
