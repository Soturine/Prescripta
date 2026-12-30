// Gera o logotipo, os recortes e o GIF curto dos READMEs em docs/assets/readme/.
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
for (const [source, name, crop] of [
  ["clinical-result.png", "blocked.png", "620:456:296:448"],
  ["clinical-abstention.png", "missing-data.png", "620:366:296:448"],
  ["document-review.png", "document-review.png", "676:400:320:428"],
]) ffmpeg("-i", path.join(current, source), "-vf", `crop=${crop}`, "-frames:v", "1", path.join(out, name));

// GIF curto: anexar o laudo, aceitar a alergia, checar o medicamento e ver o bloqueio.
// Os cortes seguem as legendas do vídeo, para uma nova gravação não deslocar as cenas.
const captions = await fs.readFile(path.join(current, "overview.pt-BR.vtt"), "utf8");
const [, , record, items, check, blocked] = [...captions.matchAll(/(\d+):(\d+):([\d.]+) -->/g)].map(([, h, m, s]) => h * 3600 + m * 60 + Number(s));
const cuts = [[record + 6.2, items - 1.4], [items + 1.1, check - 2.8], [blocked - 3.8, blocked + 6.2]];
const trims = cuts.map(([a, b], i) => `[0:v]trim=${a}:${b},setpts=PTS-STARTPTS[v${i}]`).join(";");
ffmpeg("-i", path.join(current, "overview.mp4"), "-filter_complex",
  `${trims};${cuts.map((_, i) => `[v${i}]`).join("")}concat=n=${cuts.length}:v=1,crop=566:560:276:64,fps=8,split[a][b];[a]palettegen=max_colors=96:stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle`,
  "-loop", "0", path.join(out, "demo.gif"));

const assets = [];
for (const file of (await fs.readdir(out)).filter((name) => /\.(png|gif)$/.test(name)).sort()) {
  const data = await fs.readFile(path.join(out, file));
  const [width, height] = file.endsWith(".gif") ? [data.readUInt16LE(6), data.readUInt16LE(8)] : [data.readUInt32BE(16), data.readUInt32BE(20)];
  assets.push({ file, bytes: data.length, width, height, sha256: crypto.createHash("sha256").update(data).digest("hex") });
}
const { version } = JSON.parse(await fs.readFile(path.join(current, "manifest.json"), "utf8"));
await fs.writeFile(path.join(out, "manifest.json"), `${JSON.stringify({ version, generator: "scripts/build-readme-assets.mjs", assets }, null, 2)}\n`);
console.log(assets.map((a) => `${a.file} ${a.width}x${a.height} ${Math.round(a.bytes / 1024)} KB`).join("\n"));
