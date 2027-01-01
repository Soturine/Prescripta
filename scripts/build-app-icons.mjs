// Ícones do aplicativo instalado: a marca do menu (HeartPulse, da Lucide, sobre o azul de ação).
//   node scripts/build-app-icons.mjs
import { createRequire } from "node:module";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const frontend = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "frontend");
const out = path.join(frontend, "public", "icons");
const require = createRequire(path.join(frontend, "package.json"));
const { chromium } = require("@playwright/test");
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const { HeartPulse } = require("lucide-react");

await fs.mkdir(out, { recursive: true });
const browser = await chromium.launch();
// O sistema recorta o ícone "maskable" em círculo: a marca fica dentro dos 80% centrais.
for (const [name, size, mark, radius] of [
  ["app-192.png", 192, 0.6, 0.2],
  ["app-512.png", 512, 0.6, 0.2],
  ["app-maskable-512.png", 512, 0.5, 0],
  ["apple-touch-icon.png", 180, 0.6, 0],
  ["favicon.png", 48, 0.72, 0.2],
]) {
  const page = await browser.newPage({ viewport: { width: size, height: size } });
  const icon = renderToStaticMarkup(createElement(HeartPulse, { size: size * mark, color: "#fff", strokeWidth: size < 64 ? 2.5 : 2 }));
  await page.setContent(`<style>body { margin: 0; } div { display: grid; place-items: center; width: ${size}px; height: ${size}px; border-radius: ${size * radius}px; background: #143d8d; }</style><div>${icon}</div>`);
  await page.screenshot({ path: path.join(out, name), omitBackground: true });
  await page.close();
}
await browser.close();
