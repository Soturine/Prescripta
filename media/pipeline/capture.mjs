// Grava um clipe da demonstração como estados nítidos mais uma trilha de ações.
//
// Cada mudança de tela vira uma imagem com 3 pontos por pixel; cursor, cliques, zoom e destaque não são
// gravados: entram na composição, seguindo `clip.json`. Assim a mesma captura serve a qualquer duração.
import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

import { chromium } from "playwright";

import { serve } from "./serve.mjs";

export const VIEWPORT = { width: 1280, height: 640 };
const SCALE = 3;
// Relógio fixo: agenda, datas e saudações saem iguais em qualquer dia. Sexta de manhã, horário de Brasília.
const CLOCK = "2027-01-15T12:30:00Z";

class Recorder {
  constructor(page, folder, texts, viewport) {
    Object.assign(this, { page, folder, texts, viewport, steps: {}, regions: {}, cursor: [viewport.width * 0.55, viewport.height * 0.6], count: 0 });
  }

  /** Texto da tela no idioma do clipe, pela chave do catálogo da aplicação. */
  t(key, values = {}) {
    const found = key.split(".").reduce((part, name) => part?.[name], this.texts);
    if (typeof found !== "string") throw new Error(`Texto sem tradução: ${key}`);
    return found.replace(/{{(\w+)}}/g, (_, name) => values[name]);
  }

  /** Entra com a conta fictícia e espera a primeira tela dela. */
  async enter(account) {
    const button = this.page.getByRole("button", { name: new RegExp(`${account}@`) });
    await button.evaluate((element) => scrollTo({ top: scrollY + element.getBoundingClientRect().bottom - innerHeight + 90, behavior: "instant" }));
    await this.step("sign-in");
    await this.still(200, 500);
    await this.click(button);
    await this.page.locator(".page-enter").waitFor();
    await this.settle();
    await this.still(220, 400);
  }

  /** Abre uma tela pelo menu. */
  async menu(route) {
    await this.click(this.page.locator(`aside a[href="#${route}"]`).first());
    await this.page.locator("main h1").waitFor();
    await this.settle();
    await this.still(200, 300);
  }

  /** Abre um passo: é pelo nome dele que o roteiro manda tocar este trecho. */
  async step(name) {
    if (this.steps[name]) throw new Error(`Passo repetido: ${name}`);
    this.current = this.steps[name] = { duration: 0, from: [...this.cursor], events: [] };
    await this.still(0);
  }

  event(event, duration = 0) {
    this.current.events.push({ at: this.current.duration, ...event });
    this.current.duration += duration;
  }

  wait(ms) { this.current.duration += ms; }

  async still(fade = 160, duration = 0) {
    const file = `${String(this.count++).padStart(4, "0")}.png`;
    await this.page.screenshot({ path: path.join(this.folder, file), animations: "disabled", caret: "hide" });
    this.event({ still: file, fade }, duration);
  }

  /** Espera a tela parar de mudar: sem pedido pendente, sem aviso de carregando e com a fonte pronta. */
  async settle() {
    await this.page.evaluate(() => document.fonts.ready);
    let before = "";
    for (let same = 0, tries = 0; same < 3 && tries < 80; tries += 1) {
      await new Promise((resolve) => setTimeout(resolve, 150));
      const now = await this.page.evaluate(() => `${document.body.innerHTML.length}|${scrollY}|${document.getAnimations().filter((a) => a.playState === "running").length}`);
      same = now === before ? same + 1 : 0;
      before = now;
    }
  }

  async box(locator) {
    const box = await locator.boundingBox();
    if (!box) throw new Error("Elemento sem caixa na tela.");
    return box;
  }

  async move(locator, { dx = 0.5, dy = 0.5 } = {}) {
    let box = await this.box(locator);
    if (box.y < 0 || box.y + box.height > this.viewport.height) {
      await locator.evaluate((element) => element.scrollIntoView({ block: "center", behavior: "instant" }));
      await this.still(200, 200);
      box = await this.box(locator);
    }
    const to = [box.x + box.width * dx, box.y + box.height * dy];
    if (to[0] < 0 || to[1] < 0 || to[0] > this.viewport.width || to[1] > this.viewport.height) throw new Error(`Alvo fora da tela: ${to}`);
    const distance = Math.hypot(to[0] - this.cursor[0], to[1] - this.cursor[1]);
    const duration = Math.round(Math.min(900, 320 + distance * 0.75));
    await this.page.mouse.move(...to);
    this.event({ cursor: to, duration }, duration);
    this.cursor = to;
    await this.still(120, 120);
  }

  async click(locator, options) {
    await this.move(locator, options);
    this.event({ click: this.cursor }, 110);
    await locator.click({ position: undefined });
    await this.settle();
    await this.still(180, 300);
  }

  /** O menu nativo da lista não aparece em navegador sem janela: o clique mostra direto a escolha feita. */
  async choose(locator, option, options = { dx: 0.3 }) {
    await this.move(locator, options);
    this.event({ click: this.cursor }, 110);
    await locator.selectOption(option);
    await this.settle();
    await this.still(180, 300);
  }

  async type(locator, text, perKey = 70) {
    await this.move(locator, { dx: 0.3 });
    this.event({ click: this.cursor }, 110);
    await locator.click();
    for (const key of text) {
      await locator.pressSequentially(key);
      await this.still(0, perKey);
    }
    this.wait(200);
  }

  /** Rola até o elemento ficar a `top` pixels do alto, com um estado por quadro do movimento. */
  async scrollTo(locator, top = 110, frames = 20) {
    const from = await this.page.evaluate(() => scrollY);
    const box = await this.box(locator);
    const limit = await this.page.evaluate(() => document.documentElement.scrollHeight - innerHeight);
    const to = Math.max(0, Math.min(limit, Math.round(from + box.y - top)));
    for (let i = 1; i <= frames; i += 1) {
      const t = i / frames;
      const eased = t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2;
      await this.page.evaluate((y) => scrollTo({ top: y, behavior: "instant" }), from + (to - from) * eased);
      await this.still(0, 1000 / 30);
    }
    this.wait(200);
  }

  /** Caixa só do texto, sem a sobra à direita de um título que ocupa a linha inteira. */
  async textBox(locator) {
    return locator.evaluate((element) => {
      const range = document.createRange();
      range.selectNodeContents(element);
      const { x, y, width, height } = range.getBoundingClientRect();
      return { x, y, width, height };
    });
  }

  /** Dá nome a uma área da tela atual para o roteiro aproximar ou destacar. Vários elementos viram uma caixa só. */
  async region(name, ...locators) {
    const boxes = await Promise.all(locators.map((locator) => this.textBox(locator)));
    const x = Math.min(...boxes.map((b) => b.x)), y = Math.min(...boxes.map((b) => b.y));
    const right = Math.max(...boxes.map((b) => b.x + b.width)), bottom = Math.max(...boxes.map((b) => b.y + b.height));
    if (x < -1 || y < -1 || right > this.viewport.width + 1 || bottom > this.viewport.height + 1) throw new Error(`Área ${name} sai da tela: ${[x, y, right, bottom].map(Math.round)}`);
    this.regions[name] = { x, y, width: right - x, height: bottom - y };
  }
}

export async function captureClip({ root, clip, locale }) {
  const folder = path.join(root, "build", "clips", clip, locale);
  await rm(folder, { recursive: true, force: true });
  await mkdir(folder, { recursive: true });
  const { default: play, viewport = VIEWPORT } = await import(pathToFileURL(path.join(root, "clips", `${clip}.mjs`)));
  const server = await serve(path.join(root, "app", "demo"), CLOCK);
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({ viewport, deviceScaleFactor: SCALE, locale, timezoneId: "America/Sao_Paulo", colorScheme: "light", reducedMotion: "reduce" });
    const page = await context.newPage();
    await page.clock.setFixedTime(CLOCK);
    const problems = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => { if (message.type() === "error") problems.push(message.text()); });
    page.on("request", (request) => { if (/^https?:/.test(request.url()) && !request.url().startsWith(server.url)) problems.push(`fora da demonstração: ${request.url()}`); });
    await page.goto(`${server.url}?lang=${locale}`);
    // A carga do Python no navegador leva de 10 a 20 s e fica fora do clipe.
    await page.locator('input[type="password"]').waitFor({ timeout: 180_000 });
    const shown = await page.evaluate(() => document.documentElement.lang);
    if (shown !== locale) throw new Error(`A tela está em ${shown}, não em ${locale}.`);
    const texts = JSON.parse(await readFile(path.join(root, "app", "locales", `${locale}.json`), "utf8"));
    const recorder = new Recorder(page, folder, texts, viewport);
    await recorder.settle();
    await play(recorder, page, locale);
    if (problems.length) throw new Error(`Erros na página:\n${problems.join("\n")}`);
    const version = (await readFile(path.join(root, "app", "VERSION"), "utf8")).trim();
    await writeFile(path.join(folder, "clip.json"), JSON.stringify({ clip, locale, appVersion: version, viewport, scale: SCALE, steps: recorder.steps, regions: recorder.regions }, null, 1));
    console.log(`${clip} ${locale}: ${recorder.count} estados`);
  } finally {
    await browser.close();
    await server.close();
  }
}
