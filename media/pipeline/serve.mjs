// Serve a demonstração já montada no mesmo caminho do site publicado.
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import path from "node:path";

export const BASE = "/Prescripta/demo/";
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json", ".wasm": "application/wasm", ".png": "image/png", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8", ".webmanifest": "application/manifest+json" };

const workerClock = (start) => `{const Real=Date,base=Real.parse(${JSON.stringify(start)})-Real.now();globalThis.Date=class extends Real{constructor(...a){a.length?super(...a):super(Real.now()+base)}static now(){return Real.now()+base}};}\n`;

/** Porta 0: o sistema escolhe uma livre, sem disputar com nada que já esteja rodando. */
export async function serve(folder, clock) {
  const root = path.resolve(folder);
  const server = createServer(async (request, response) => {
    const { pathname } = new URL(request.url, "http://x");
    const file = path.join(root, decodeURIComponent(pathname.slice(BASE.length)) || "index.html");
    if (!pathname.startsWith(BASE) || !file.startsWith(root)) return response.writeHead(404).end();
    try {
      let body = await readFile(file);
      // O servidor Python da demonstração roda num worker, que o relógio do Playwright não alcança.
      if (clock && /backend\.worker.*\.js$/.test(file)) body = Buffer.concat([Buffer.from(workerClock(clock)), body]);
      response.writeHead(200, { "content-type": TYPES[path.extname(file)] ?? "application/octet-stream" }).end(body);
    } catch { response.writeHead(404).end(); }
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return { url: `http://127.0.0.1:${server.address().port}${BASE}`, close: () => new Promise((resolve) => { server.close(resolve); server.closeAllConnections(); }) };
}
