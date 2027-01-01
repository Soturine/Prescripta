// Gera o logotipo e os recortes dos READMEs em docs/assets/readme/, com os recortes em uma pasta por idioma.
// A origem é sempre docs/assets/current/: nada aqui abre a aplicação. Requer Chromium do Playwright e ffmpeg.
import { spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = process.cwd();
const modules = process.env.PRESCRIPTA_NODE_MODULES ?? path.join(root, "frontend", "node_modules");
const current = path.join(root, "docs", "assets", "current");
const out = path.join(root, "docs", "assets", "readme");
const load = (file) => import(pathToFileURL(path.join(modules, file)).href);
const { chromium } = await load("playwright/index.mjs");
const require = createRequire(path.join(modules, "..", "package.json"));
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const { HeartPulse } = require("lucide-react");
await fs.mkdir(out, { recursive: true });

function ffmpeg(...args) {
  const result = spawnSync("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", ...args], { stdio: "inherit" });
  if (result.status !== 0) throw new Error("O ffmpeg falhou.");
}

// Logotipo: a mesma marca do menu do sistema (ícone HeartPulse, da Lucide, sobre o azul de ação).
const font = (await fs.readFile(path.join(root, "site", "fonts", "atkinson-latin.woff2"))).toString("base64");
const icon = renderToStaticMarkup(createElement(HeartPulse, { size: 54, color: "#fff" }));
const browser = await chromium.launch();
const page = await browser.newPage({ deviceScaleFactor: 2 });
for (const [theme, ink] of [["light", "#141b2b"], ["dark", "#edf1f8"]]) {
  await page.setContent(`<style>
    @font-face { font-family: Atkinson; src: url(data:font/woff2;base64,${font}); font-weight: 200 800; }
    body { margin: 0; background: transparent; }
    .logo { display: inline-flex; align-items: center; gap: 20px; padding: 4px; color: ${ink}; font: 700 64px/1 Atkinson; letter-spacing: -0.015em; }
    .tile { display: grid; place-items: center; width: 88px; height: 88px; border-radius: 18px; background: #143d8d; }
  </style><div class="logo"><span class="tile">${icon}</span>Prescripta</div>`);
  await page.evaluate(() => document.fonts.ready);
  await page.locator(".logo").screenshot({ path: path.join(out, `logo-${theme}.png`), omitBackground: true });
}
await browser.close();

// Recortes sem menu lateral, para o texto continuar legível em um celular.
const locales = ["pt-BR", "en-US", "es-ES"];
for (const locale of locales) {
  await fs.mkdir(path.join(out, locale), { recursive: true });
  for (const [source, name, crop] of [
    ["clinical-result", "blocked", "930:684:444:672"],
    ["clinical-abstention", "missing-data", "930:548:444:672"],
    ["document-review", "document-review", "1014:600:480:642"],
  ]) ffmpeg("-i", path.join(current, locale, `${source}.webp`), "-vf", `crop=${crop}`, "-c:v", "libwebp", "-quality", "90", "-compression_level", "6", path.join(out, locale, `${name}.webp`));
}

const size = (data, type) => ({
  ".webp": () => [data.readUInt16LE(26) & 0x3fff, data.readUInt16LE(28) & 0x3fff],
  ".gif": () => [data.readUInt16LE(6), data.readUInt16LE(8)],
  ".png": () => [data.readUInt32BE(16), data.readUInt32BE(20)],
})[type]();
const assets = [];
const files = (await fs.readdir(out, { recursive: true })).map((file) => file.replaceAll("\\", "/"));
for (const file of files.filter((name) => /\.(webp|png|gif)$/.test(name)).sort()) {
  const data = await fs.readFile(path.join(out, file));
  const [width, height] = size(data, path.extname(file));
  assets.push({ file, bytes: data.length, width, height, sha256: crypto.createHash("sha256").update(data).digest("hex") });
}
const { version } = JSON.parse(await fs.readFile(path.join(current, "manifest.json"), "utf8"));
await fs.writeFile(path.join(out, "manifest.json"), `${JSON.stringify({ version, generator: "scripts/build-readme-assets.mjs", assets }, null, 2)}\n`);
console.log(assets.map((a) => `${a.file} ${a.width}x${a.height} ${Math.round(a.bytes / 1024)} KB`).join("\n"));
