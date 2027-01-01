import { currentLocale } from "../src/i18n";
import type { DemoReply, DemoRequest } from "./protocol";

export type DemoProgress = Extract<DemoReply, { type: "progress" }>;

/** Abre o worker e devolve um `fetch` que fala com ele em vez da rede. */
export function startBackend(onProgress: (progress: DemoProgress) => void) {
  const worker = new Worker(new URL("./backend.worker.ts", import.meta.url), { type: "module", name: currentLocale() });
  const waiting = new Map<number, { resolve: (response: Response) => void; reject: (error: Error) => void }>();
  let last = 0;

  const ready = new Promise<void>((resolve, reject) => {
    worker.onerror = (event) => reject(new Error(event.message));
    worker.onmessage = ({ data }: MessageEvent<DemoReply>) => {
      if (data.type === "progress") onProgress(data);
      else if (data.type === "ready") resolve();
      else if (data.type === "failed") reject(new Error(data.message));
      else {
        const call = waiting.get(data.id);
        waiting.delete(data.id);
        if ("error" in data) call?.reject(new TypeError(data.error));
        else {
          const empty = data.status === 204 || data.status === 304;
          call?.resolve(new Response(empty ? null : data.body, { status: data.status, headers: data.headers }));
        }
      }
    };
  });

  const demoFetch: typeof fetch = async (input, init) => {
    const request = new Request(input, init);
    const { pathname, search } = new URL(request.url);
    const body = await request.arrayBuffer();
    const id = ++last;
    return new Promise<Response>((resolve, reject) => {
      waiting.set(id, { resolve, reject });
      const message: DemoRequest = {
        id, body, method: request.method, path: pathname + search, headers: Object.fromEntries(request.headers),
      };
      worker.postMessage(message, [body]);
    });
  };

  return { ready, demoFetch };
}
