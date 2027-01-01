#!/usr/bin/env node
/* global console, document, innerWidth, process */
// Abre o site construído em navegador real: axe em cada idioma e tema, reflow, teclado e console limpo.
// Uso: node scripts/check-site-browser.mjs [pasta-de-capturas]
import { createReadStream, existsSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const site = path.join(root, "_site");
const require = createRequire(path.join(root, "frontend", "package.json"));
const { chromium } = require("@playwright/test");
const { default: AxeBuilder } = require("@axe-core/playwright");
const shots = process.argv[2];
const types = { ".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".png": "image/png", ".mp4": "video/mp4", ".vtt": "text/vtt", ".woff2": "font/woff2" };

// O endereço usa o mesmo prefixo do GitHub Pages, para flagrar caminho absoluto.
const server = createServer((request, response) => {
  const url = decodeURIComponent(new URL(request.url, "http://localhost").pathname);
  let file = path.join(site, url.replace(/^\/Prescripta/, ""));
  if (url.startsWith("/Prescripta/") && file.startsWith(site) && existsSync(file) && statSync(file).isDirectory()) file = path.join(file, "index.html");
  if (!url.startsWith("/Prescripta/") || !file.startsWith(site) || !existsSync(file)) { response.writeHead(404).end(); return; }
  response.writeHead(200, { "Content-Type": types[path.extname(file)] ?? "application/octet-stream" });
  createReadStream(file).pipe(response);
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const base = `http://127.0.0.1:${server.address().port}/Prescripta/`;
const failures = [];
const browser = await chromium.launch();
try {
  for (const lang of ["", "en/", "es/"]) for (const scheme of ["light", "dark"]) for (const width of [320, 768, 1440]) {
    const name = `${lang.slice(0, 2) || "pt"}-${scheme}-${width}`;
    const context = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: scheme, reducedMotion: "reduce" });
    const page = await context.newPage();
    page.on("console", (message) => { if (["error", "warning"].includes(message.type())) failures.push(`${name}: ${message.text()}`); });
    page.on("pageerror", (error) => failures.push(`${name}: ${error.message}`));
    page.on("response", (response) => { if (response.status() >= 400) failures.push(`${name}: ${response.status()} ${response.url()}`); });
    await page.goto(base + lang);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    if (overflow > 0) failures.push(`${name}: rolagem lateral de ${overflow}px`);
    for (const id of ["missing", "dose", "allergy"]) {
      await page.locator(`.pick input[value=${id}]`).check();
      if (await page.locator(".answer:visible").count() !== 1 || !await page.locator(`#answer-${id}`).isVisible()) failures.push(`${name}: resposta ${id} não aparece sozinha`);
      if (shots && id === "missing") await page.screenshot({ path: path.join(shots, `${name}-top.png`) });
    }
    const { violations } = await new AxeBuilder({ page }).analyze();
    failures.push(...violations.map((item) => `${name}: axe ${item.id} (${item.nodes.length}) ${item.nodes[0].target}`));
    const opener = page.locator(".shot").first();
    await opener.focus();
    await page.keyboard.press("Enter");
    if (!await page.locator("dialog").isVisible()) failures.push(`${name}: imagem não amplia pelo teclado`);
    await page.keyboard.press("Escape");
    if (!await opener.evaluate((element) => element === document.activeElement)) failures.push(`${name}: foco não volta ao fechar`);
    if (shots) {
      for (const image of await page.locator("img[loading=lazy]").all()) await image.scrollIntoViewIfNeeded();
      await page.screenshot({ path: path.join(shots, `${name}.png`), fullPage: true });
    }
    await context.close();
  }
  const plain = await browser.newContext({ javaScriptEnabled: false });
  const page = await plain.newPage();
  await page.goto(base);
  if (await page.locator(".answer:visible").count() !== 3) failures.push("sem JavaScript: respostas ausentes");
} finally {
  await browser.close();
  server.close();
}
if (failures.length) {
  console.error(failures.join("\n"));
  process.exitCode = 1;
} else console.log("Site em navegador OK: 3 idiomas, 2 temas, 3 larguras, teclado e modo sem JavaScript.");
