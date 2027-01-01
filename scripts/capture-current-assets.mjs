// Captura a vitrine em docs/assets/current/<idioma>/, nos três idiomas da interface.
// Cada idioma tem banco, servidor e navegação próprios, e os três correm ao mesmo tempo.
// Requer as dependências do backend e do frontend, os dados de idioma da leitura de imagem
// (`python -m app.cli.ocr_data`, na pasta backend), o Chromium do Playwright e o ffmpeg.
import { spawn } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs/promises";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = process.cwd();
const frontend = path.join(root, "frontend");
const version = (await fs.readFile(path.join(root, "VERSION"), "utf8")).trim();
const assetsDir = path.join(root, "docs", "assets");
const currentDir = path.join(assetsDir, "current");
const stageDir = path.join(assetsDir, ".current-stage");
const backupDir = path.join(assetsDir, ".current-backup");
const tempDir = await fs.mkdtemp(path.join(os.tmpdir(), "prescripta-assets-"));
const python = process.env.PRESCRIPTA_PYTHON
  ?? path.join(root, ".venv", ...(process.platform === "win32" ? ["Scripts", "python.exe"] : ["bin", "python"]));
const load = (...file) => import(pathToFileURL(path.join(frontend, "node_modules", ...file)).href);
const { chromium } = await load("playwright", "index.mjs");
const vite = await load("vite", "dist", "node", "index.js");

const LOCALES = ["pt-BR", "en-US", "es-ES"];
const DESKTOP = { viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1.5 };
const TABLET = { viewport: { width: 820, height: 1180 }, deviceScaleFactor: 1.5 };
const PHONE = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 };
const ZONE = "America/Sao_Paulo";
const WEBP_QUALITY = "82";

const accounts = {
  admin: ["admin@prescripta.local", "Admin@12345"],
  auditor: ["auditor@prescripta.local", "Auditor@12345"],
  medico: ["medico@prescripta.local", "Medico@12345"],
  farmacia: ["farmacia@prescripta.local", "Farmacia@12345"],
  pesquisa: ["pesquisa@prescripta.local", "Pesquisa@12345"],
  recepcao: ["recepcao@prescripta.local", "Recepcao@12345"],
  fisioterapia: ["fisioterapia@prescripta.local", "Fisioterapia@12345"],
  psicologia: ["psicologia@prescripta.local", "Psicologia@12345"],
  escuta: ["admin.escuta@prescripta.local", "AdminEscuta@12345"],
};

// O que uma pessoa digitaria nas telas. Rótulos da interface vêm sempre dos catálogos, por t().
const typed = {
  "pt-BR": { exercises: "Exercícios para casa (documento fictício)", guidance: "Texto fictício de orientação para casa.", system: "Prontuário Simulado", reason: "Conferir prescrições de teste antes de assinar", clinic: "Clínica Nova (fictícia)", owner: "Helena Fictícia" },
  "en-US": { exercises: "Home exercises (fictional document)", guidance: "Fictional text with guidance for home.", system: "Simulated EHR", reason: "Check test prescriptions before signing", clinic: "New Clinic (fictional)", owner: "Helena Example" },
  "es-ES": { exercises: "Ejercicios para casa (documento ficticio)", guidance: "Texto ficticio con indicaciones para casa.", system: "Historia Simulada", reason: "Comprobar prescripciones de prueba antes de firmar", clinic: "Clínica Nueva (ficticia)", owner: "Helena Ejemplo" },
};

// Laudos fictícios, no idioma da captura. O primeiro traz uma alergia, um uso atual e uma menção a
// familiar que não pode virar dado do paciente; o segundo só existe como imagem e passa pelo OCR.
const LETTER = {
  "pt-BR": ["Resumo de consulta (documento fictício)", "Paciente sintética, sem vínculo com pessoa real.", "Alergias:", "- Ibuprofeno (urticária em 2019)", "Em uso de sertralina 50 mg pela manhã.", "Mãe com diabetes."],
  "en-US": ["Visit summary (made-up document)", "Synthetic patient, not linked to a real person.", "Allergies:", "- Ibuprofen (hives in 2019)", "Taking sertraline 50 mg in the morning.", "Mother with diabetes."],
  "es-ES": ["Resumen de consulta (documento ficticio)", "Paciente sintética, sin relación con una persona real.", "Alergias:", "- Ibuprofeno (urticaria en 2019)", "En tratamiento con sertralina 50 mg por la mañana.", "Madre con diabetes."],
};
const SCANNED_REPORT = {
  "pt-BR": ["Resultado de exames (documento fictício)", "Paciente: Ana Exemplo", "Creatinina", "1,4", "Potássio", "5,1", "Hemoglobina", "11,2", "Nega alergia a penicilina. Em acompanhamento de hipertensão."],
  "en-US": ["Test results (made-up document)", "Patient: Ana Exemplo", "Creatinine", "1.4", "Potassium", "5.1", "Hemoglobin", "11.2", "Denies allergy to penicillin. Being followed up for hypertension."],
  "es-ES": ["Resultado de análisis (documento ficticio)", "Paciente: Ana Exemplo", "Creatinina", "1,4", "Potasio", "5,1", "Hemoglobina", "11,2", "Niega alergia a penicilina. En seguimiento por hipertensión."],
};
const letterHtml = ([title, ...lines]) => `<style>body{font:16px/1.6 Georgia,serif;margin:64px}h1{font-size:24px}</style>
  <h1>${title}</h1>${lines.map((line) => `<p>${line}</p>`).join("")}`;
const scannedHtml = ([title, patient, c, cv, k, kv, h, hv, notes]) => `<style>body{font:30px/1.7 Georgia,serif;margin:110px;transform:rotate(.6deg)}h1{font-size:38px}td{padding:4px 90px 4px 0}</style>
  <h1>${title}</h1><p>${patient}</p>
  <table><tr><td>${c}</td><td>${cv}</td><td>mg/dL</td></tr><tr><td>${k}</td><td>${kv}</td><td>mEq/L</td></tr>
  <tr><td>${h}</td><td>${hv}</td><td>g/dL</td></tr></table>
  <p>${notes}</p>`;

// A agenda do seed gira em torno da hora em que ele roda. Aqui ela gira sempre em torno das 10h, e o
// navegador acredita que são 10h10: a tela mostra uma manhã comum a qualquer hora da captura.
const SERVER = `
import sys
import uvicorn
from app.database import seed
seed._busy_hour = lambda now: now.replace(hour=10, minute=0, second=0, microsecond=0)
uvicorn.run("app.main:app", host="127.0.0.1", port=int(sys.argv[1]), log_level="error")
`;
const today = new Date().toLocaleDateString("sv-SE", { timeZone: ZONE });
const MORNING = new Date(`${today}T10:10:00-03:00`);

const cleanups = [];
const wait = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

/** Lê o catálogo como o i18next faria: caminho, plural por `count` e variáveis entre chaves. */
async function translator(locale) {
  const catalog = JSON.parse(await fs.readFile(path.join(frontend, "src", "i18n", "locales", `${locale}.json`), "utf8"));
  const read = (key) => key.split(".").reduce((node, part) => node?.[part], catalog);
  const plural = new Intl.PluralRules(locale);
  return (key, values = {}) => {
    const text = read(key) ?? read(`${key}_${plural.select(values.count)}`);
    if (typeof text !== "string") throw new Error(`${locale}: o catálogo não tem ${key}.`);
    return text.replace(/{{(\w+)}}/g, (_, name) => values[name]);
  };
}

function freePort() {
  return new Promise((resolve, reject) => {
    const probe = net.createServer().once("error", reject).listen(0, "127.0.0.1", () => {
      const { port } = probe.address();
      probe.close(() => resolve(port));
    });
  });
}

async function startBackend(locale, origin) {
  const port = await freePort();
  const child = spawn(python, ["-c", SERVER, String(port)], {
    cwd: path.join(root, "backend"),
    stdio: "ignore",
    env: {
      ...process.env,
      PRESCRIPTA_DATABASE_URL: `sqlite:///${path.join(tempDir, `${locale}.db`).replaceAll("\\", "/")}`,
      PRESCRIPTA_CORS_ORIGINS: origin,
      PRESCRIPTA_AI_ENABLE_EXTERNAL_CALLS: "false",
      PRESCRIPTA_DEMO_LOCALE: locale,
      PRESCRIPTA_WEBHOOK_HOSTS: "ehr.exemplo.org",
      // Liga a recuperação de senha na tela. Ninguém atende neste endereço e nenhum e-mail é pedido.
      PRESCRIPTA_MAIL_URL: "smtp://127.0.0.1:9",
      PRESCRIPTA_MAIL_FROM: "clinica@prescripta.local",
    },
  });
  cleanups.push(() => new Promise((resolve) => {
    if (child.exitCode !== null) return resolve();
    child.once("exit", resolve);
    child.kill();
  }));
  const api = `http://127.0.0.1:${port}`;
  const deadline = Date.now() + 90_000;
  while (!(await fetch(`${api}/api/health`).then((response) => response.ok, () => false))) {
    if (child.exitCode !== null || Date.now() > deadline) throw new Error(`${locale}: o backend não iniciou.`);
    await wait(300);
  }
  return api;
}

async function makePdfs(browser, locale) {
  const page = await browser.newPage({ viewport: { width: 1240, height: 1754 } });
  const pdf = async (name, html) => {
    await page.setContent(html);
    return { name, mimeType: "application/pdf", buffer: await page.pdf({ format: "A4" }) };
  };
  const letter = await pdf("resumo-ficticio.pdf", letterHtml(LETTER[locale]));
  // Como saído de um digitalizador: só imagem, sem texto dentro do arquivo.
  await page.setContent(scannedHtml(SCANNED_REPORT[locale]));
  const picture = (await page.screenshot()).toString("base64");
  const scan = await pdf("exame-digitalizado-ficticio.pdf", `<style>@page{margin:0}body{margin:0}img{width:210mm;display:block}</style><img src="data:image/png;base64,${picture}">`);
  await page.close();
  return { letter, scan };
}

function toWebp(png, target) {
  return new Promise((resolve, reject) => {
    const encoder = spawn("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", "-f", "png_pipe", "-i", "-", "-c:v", "libwebp", "-quality", WEBP_QUALITY, "-compression_level", "6", target], { stdio: ["pipe", "ignore", "inherit"] });
    encoder.once("error", reject).once("exit", (code) => (code === 0 ? resolve() : reject(new Error("O ffmpeg falhou."))));
    encoder.stdin.end(png);
  });
}

async function captureLocale(locale, outDir) {
  // O navegador completo, no idioma da captura: o campo de data e o de arquivo são desenhados por ele.
  const browser = await chromium.launch({ channel: "chromium", args: [`--lang=${locale}`] });
  cleanups.push(() => browser.close());
  const { letter, scan } = await makePdfs(browser, locale);
  const t = await translator(locale);
  const words = typed[locale];
  const webPort = await freePort();
  const origin = `http://127.0.0.1:${webPort}`;
  const api = await startBackend(locale, origin);
  const web = await vite.preview({ root: frontend, logLevel: "error", build: { outDir }, preview: { host: "127.0.0.1", port: webPort, strictPort: true, proxy: { "/api": api } } });
  cleanups.push(() => web.close());
  const assets = [];
  const browserErrors = [];

  const button = (scope, key, values) => scope.getByRole("button", { name: t(key, values), exact: true });

  async function open(device) {
    const context = await browser.newContext({ ...device, colorScheme: "light", locale, timezoneId: ZONE, reducedMotion: "reduce" });
    await context.clock.setFixedTime(MORNING);
    const page = await context.newPage();
    page.device = device;
    page.theme = "light";
    page.role = null;
    page.on("pageerror", (error) => browserErrors.push(`pageerror: ${error.message}`));
    page.on("console", (message) => {
      const { url } = message.location();
      // Sem sessão, a pergunta "quem sou eu" responde 401, e isso é o esperado.
      if (message.type() === "error" && !/\/api\/(auth|portal)\/me$/.test(url)) browserErrors.push(`console: ${message.text()} (${url || "sem URL"})`);
    });
    return page;
  }

  const loaded = (page) => page.waitForFunction(() => !document.querySelector(".skeleton-line, .animate-spin, .portal-wait"));

  async function settle(page) {
    await page.waitForLoadState("networkidle");
    await loaded(page);
    // Logo depois de um clique, a tela seguinte ainda nem começou a carregar.
    await wait(250);
    await loaded(page);
    await page.evaluate(() => document.fonts.ready);
  }

  async function login(page, role) {
    if (page.role === role) return;
    await page.context().clearCookies();
    await page.goto(`${origin}/login`);
    await page.locator("input[type=email]").fill(accounts[role][0]);
    await page.locator("input[type=password]").fill(accounts[role][1]);
    await page.locator("form button[type=submit]").click();
    await page.waitForURL((url) => url.pathname !== "/login");
    page.role = role;
  }

  async function visit(page, role, route) {
    await login(page, role);
    await page.goto(origin + route);
    await page.locator("main h1").first().waitFor();
    await settle(page);
    if (page.url().includes("access-denied")) throw new Error(`${role} não abre ${route}.`);
  }

  async function shot(page, name) {
    await settle(page);
    const png = await page.screenshot({ animations: "disabled", caret: "hide" });
    const file = `${locale}/${name}.webp`;
    await toWebp(png, path.join(stageDir, file));
    const data = await fs.readFile(path.join(stageDir, file));
    const { pathname, search } = new URL(page.url());
    assets.push({
      file, locale, viewport: page.device.viewport, scale: page.device.deviceScaleFactor, theme: page.theme, role: page.role,
      route: pathname + search, width: png.readUInt32BE(16), height: png.readUInt32BE(20), bytes: data.length,
      sha256: crypto.createHash("sha256").update(data).digest("hex"),
    });
  }

  async function scene(page, role, route, name, prepare) {
    await visit(page, role, route);
    await prepare?.();
    await shot(page, name);
  }

  const center = (locator) => locator.evaluate((element) => element.scrollIntoView({ block: "center" }));

  /** No alto da tela, abaixo da barra fixa. */
  const toTop = (locator) => locator.evaluate((element) => { element.scrollIntoView(); scrollBy(0, -96); });

  async function setTheme(page, theme) {
    await page.evaluate((value) => localStorage.setItem("prescripta:theme", value), theme);
    page.theme = theme;
  }

  async function check(page, medication) {
    await page.locator('[name="patient_id"]').selectOption("1");
    await page.locator('[name="medication_id"]').selectOption({ label: medication });
    await page.locator('[name="amount"]').fill("400");
    await page.locator('[name="frequency_per_day"]').fill("2");
    await page.locator('[name="route"]').selectOption("oral");
  }

  async function decide(page, state) {
    await button(page, "prescription.form.execute").click();
    const decision = page.locator(`.decision-band[data-state=${state}] h2`).first();
    await decision.waitFor();
    await center(decision);
  }

  const page = await open(DESKTOP);
  await page.goto(`${origin}/login`);
  await page.getByRole("heading", { name: t("auth.demoCredentials") }).waitFor();
  await shot(page, "login");
  await page.goto(`${origin}/forgot-password`);
  await page.locator("input[type=email]").fill(accounts.medico[0]);
  await shot(page, "forgot-password");

  await scene(page, "medico", "/", "dashboard");
  await scene(page, "medico", "/patients/1", "patient-workspace");

  const documents = page.getByRole("region", { name: t("documents.title") });
  const found = documents.getByRole("heading", { name: t("documents.review.title") });
  async function attach(file) {
    await documents.locator("input[type=file]").setInputFiles(file);
    await button(documents, "documents.attach").click();
  }
  await attach(letter);
  await button(documents, "documents.extract").click();
  await documents.getByRole("checkbox", { name: /^ibuprofen/i }).check();
  await documents.locator("details > summary").last().click();
  await center(found);
  await shot(page, "document-review");
  await documents.locator("form").last().locator("button[type=submit]").click();
  await documents.getByRole("heading", { name: new RegExp(`^${t("documents.review.acceptedList")}`) }).waitFor();
  await attach(scan);
  await button(documents, "documents.scans.read", { count: 1 }).click();
  await found.waitFor();
  await toTop(found);
  await shot(page, "scanned-review");

  await scene(page, "medico", "/prescription-check", "clinical-check", async () => {
    await check(page, "Ibuvida (ibuprofeno)");
    await page.evaluate(() => { document.activeElement.blur(); scrollTo(0, 0); });
  });
  await decide(page, "blocked");
  await shot(page, "clinical-result");
  const report = page.waitForEvent("download");
  await button(page, "prescriptionCheckPage.downloadTechnical").click();
  await report;
  await check(page, "Metfor (metformina)");
  await decide(page, "insufficient");
  await shot(page, "clinical-abstention");

  await scene(page, "medico", "/", "quick-open", async () => {
    await page.keyboard.press("Control+k");
    await page.getByRole("combobox", { name: t("quickOpen.title") }).fill("ana");
    await page.getByRole("option", { name: /Ana Exemplo/ }).waitFor();
  });
  await setTheme(page, "dark");
  await scene(page, "medico", "/", "dashboard-dark");
  await scene(page, "medico", "/patients/1", "patient-workspace-dark");
  await setTheme(page, "light");
  await scene(page, "medico", "/medications", "medications");
  await scene(page, "medico", "/protocols", "protocols");
  await scene(page, "medico", "/reports", "reports");

  // Uma falha de verdade para a tela: a lista de pacientes não responde.
  await page.route("**/api/patients?*", (route) => route.abort());
  const before = browserErrors.length;
  await scene(page, "medico", "/patients", "error-state", () => button(page, "common.tryAgain").waitFor());
  browserErrors.length = before;
  await page.unroute("**/api/patients?*");

  await scene(page, "recepcao", "/schedule", "schedule", () => page.getByText("Ana Exemplo").first().waitFor());
  await scene(page, "recepcao", "/schedule?tab=requested", "schedule-requests", async () => {
    await page.getByRole("button", { name: t("schedule.requested.answer") }).first().click();
    await page.getByRole("dialog").waitFor();
  });
  await scene(page, "recepcao", "/patient-portal", "portal-access", async () => {
    await page.getByRole("searchbox").fill("Ana Exemplo");
    await page.getByRole("button", { name: /Ana Exemplo/ }).first().click();
    await page.getByRole("heading", { name: t("portalAdmin.access.title", { name: "Ana Exemplo" }) }).waitFor();
  });
  await scene(page, "recepcao", "/finance?tab=charges", "finance-charge", async () => {
    await page.getByRole("button", { name: /Carlos Demonstração/ }).click();
    await page.getByRole("dialog").getByText(t("finance.entries.kind.receipt"), { exact: true }).waitFor();
  });

  await scene(page, "fisioterapia", "/patients/1/records", "clinical-record", async () => {
    await page.getByRole("main").locator('a[href^="/records/"]').first().click();
    await page.waitForURL(/\/records\/\d+$/);
    await page.getByRole("heading", { level: 2 }).first().waitFor();
  });
  await scene(page, "fisioterapia", "/patients/1", "portal-release", async () => {
    const own = page.locator("#documents");
    await own.getByRole("radio", { name: t("documents.modeText") }).check();
    await own.getByLabel(t("documents.documentTitle")).fill(words.exercises);
    await own.locator("textarea").first().fill(words.guidance);
    await own.locator("form button[type=submit]").click();
    await button(own.locator("li").filter({ hasText: words.exercises }), "portalAdmin.release.action").click();
    await page.getByRole("dialog").locator("button[type=submit]:enabled").waitFor();
  });
  await scene(page, "psicologia", "/", "organization-switch", async () => {
    await page.locator("details > summary").first().click();
    await page.getByRole("button", { name: /Espaço Escuta|Listening Space|Espacio Escucha/ }).waitFor();
  });

  await scene(page, "pesquisa", "/evidence", "evidence");
  await scene(page, "pesquisa", "/research", "research-workspace");
  await page.getByRole("tab", { name: t("research.tabs.analysis"), exact: true }).click();
  await page.getByRole("tab", { name: t("research.analysisTabs.comparison"), exact: true }).waitFor();
  await shot(page, "research-analysis");

  await scene(page, "farmacia", "/pharmacy", "pharmacy");
  await scene(page, "farmacia", "/clinical-imports", "reconciliation");
  // O código de acesso aparece nesta tela: o pedido é feito, mas a imagem dela não é guardada.
  await visit(page, "farmacia", "/account/security");
  await button(page, "connections.ask").click();
  await page.getByLabel(t("connections.name")).fill(words.system);
  await page.getByLabel(t("connections.purpose")).fill(words.reason);
  for (const box of await page.getByRole("region", { name: t("connections.title") }).getByRole("checkbox").all()) await box.check();
  await button(page, "connections.send").click();
  await page.getByLabel(t("connections.token")).waitFor();

  await scene(page, "admin", "/organization", "connections", () => center(button(page, "connections.approveOf", { name: words.system })));
  await button(page, "connections.approveOf", { name: words.system }).click();
  const connection = page.getByRole("listitem").filter({ hasText: words.system });
  await button(connection, "webhooks.startOf", { name: words.system }).click();
  const address = connection.getByLabel(t("webhooks.address"));
  await address.fill("https://ehr.exemplo.org/avisos");
  // O segredo só aparece depois de salvar: a imagem é feita antes.
  await center(address);
  await shot(page, "signed-notices");
  await scene(page, "admin", "/record-templates", "record-templates");
  await scene(page, "admin", "/settings/ai", "ai-settings");
  await scene(page, "admin", "/users", "users");
  await scene(page, "admin", "/account/security", "account-security");
  await scene(page, "admin", "/platform", "platform");
  await scene(page, "admin", "/finance?tab=reports", "finance-report");
  await scene(page, "admin", "/stock", "stock");

  // Uma clínica recém-criada, vista por quem a administra.
  const created = await page.request.post(`${origin}/api/platform/organizations`, { data: { id: "clinica-nova", name: words.clinic, kind: "physiotherapy", plan: "clinic", locale, admin_name: words.owner, admin_email: "helena@prescripta.local" } });
  if (!created.ok()) throw new Error(`A clínica nova não foi criada: ${await created.text()}`);
  const { admin_invitation: { token } } = await created.json();
  accounts.owner = ["helena@prescripta.local", "Helena@12345"];
  const accepted = await page.request.post(`${origin}/api/auth/invitations/accept`, { data: { token, password: accounts.owner[1] } });
  if (!accepted.ok()) throw new Error(`O convite não foi aceito: ${await accepted.text()}`);
  await scene(page, "owner", "/", "first-steps");
  await scene(page, "owner", "/stock", "empty-state");

  await scene(page, "auditor", "/audit", "audit");
  await scene(page, "escuta", "/organization", "organization");
  await toTop(page.getByRole("region", { name: t("billing.title") }));
  await shot(page, "subscription");
  await page.context().close();

  const tablet = await open(TABLET);
  await scene(tablet, "recepcao", "/schedule", "tablet-schedule");
  await tablet.context().close();

  const phone = await open(PHONE);
  await scene(phone, "recepcao", "/schedule", "mobile-schedule");
  await scene(phone, "medico", "/", "mobile-navigation", () => button(phone, "shell.openNavigation").click());
  // O portal é outro aplicativo: não tem a moldura nem a sessão da equipe.
  await phone.goto(`${origin}/portal/demo`);
  await button(phone, "portal.signIn.fill").click();
  await button(phone, "portal.signIn.submit").click();
  await button(phone, "portal.terms.read").click();
  await phone.locator(".portal-card").first().waitFor();
  phone.role = "patient";
  await shot(phone, "portal-phone");
  await phone.context().close();

  if (browserErrors.length) throw new Error(`${locale}: erros no navegador:\n${browserErrors.join("\n")}`);
  return assets;
}

/** A vitrine anterior só sai depois que a nova está inteira no lugar. */
async function publish() {
  await fs.rm(backupDir, { recursive: true, force: true });
  await fs.rename(currentDir, backupDir).catch((error) => { if (error.code !== "ENOENT") throw error; });
  try {
    await fs.rename(stageDir, currentDir);
  } catch (error) {
    await fs.rename(backupDir, currentDir).catch(() => undefined);
    throw error;
  }
  await fs.rm(backupDir, { recursive: true, force: true });
}

const started = Date.now();
try {
  await fs.rm(stageDir, { recursive: true, force: true });
  for (const locale of LOCALES) await fs.mkdir(path.join(stageDir, locale), { recursive: true });
  // O aplicativo montado uma vez, com a API no mesmo endereço, serve aos três idiomas.
  const outDir = path.join(tempDir, "app");
  process.env.VITE_API_URL = "/api";
  await vite.build({ root: frontend, logLevel: "error", build: { outDir, emptyOutDir: true } });
  const assets = (await Promise.all(LOCALES.map((locale) => captureLocale(locale, outDir)))).flat();
  assets.sort((a, b) => (a.file < b.file ? -1 : 1));
  await fs.writeFile(path.join(stageDir, "manifest.json"), `${JSON.stringify({ version, generator: "scripts/capture-current-assets.mjs", assets }, null, 2)}\n`, "utf8");
  await publish();
  const megabytes = assets.reduce((sum, asset) => sum + asset.bytes, 0) / 1e6;
  console.log(`v${version}: ${assets.length} imagens, ${megabytes.toFixed(1)} MB, ${Math.round((Date.now() - started) / 1000)} s.`);
} finally {
  for (const cleanup of cleanups.reverse()) await cleanup().catch(() => undefined);
  await fs.rm(stageDir, { recursive: true, force: true });
  await fs.rm(tempDir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
}
