import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = process.cwd();
const version = (await fs.readFile(path.join(root, "VERSION"), "utf8")).trim();
const apiUrl = "http://127.0.0.1:8014/api";
const frontendUrl = "http://127.0.0.1:5178";
const currentDir = path.join(root, "docs", "assets", "current");
const stageDir = path.join(root, "docs", "assets", `.current-${version}-stage`);
const backupDir = path.join(root, "docs", "assets", ".current-backup");
const releaseDir = path.join(root, "docs", "assets", `v${version}`);
const releaseStageDir = path.join(root, "docs", "assets", `.release-${version}-stage`);
const releaseBackupDir = path.join(root, "docs", "assets", `.release-${version}-backup`);
const tempDir = await fs.mkdtemp(path.join(os.tmpdir(), `prescripta-${version}-assets-`));
const python = process.env.PRESCRIPTA_PYTHON
  ?? (process.platform === "win32"
    ? path.join(root, ".venv", "Scripts", "python.exe")
    : path.join(root, ".venv", "bin", "python"));
const playwrightModule = path.join(root, "frontend", "node_modules", "playwright", "index.mjs");
const viteEntry = path.join(root, "frontend", "node_modules", "vite", "bin", "vite.js");
const { chromium } = await import(pathToFileURL(playwrightModule).href);
const children = [];

const overview = { gif: "overview.gif", video: "overview.mp4", poster: "overview-poster.png", captions: ["overview.pt-BR.vtt", "overview.en-US.vtt", "overview.es-ES.vtt"] };
const images = [];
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
// Laudo fictício: uma alergia, um uso atual e uma menção a familiar que não pode virar dado do paciente.
const LETTER = `<style>body{font:16px/1.6 Georgia,serif;margin:64px}h1{font-size:24px}</style>
  <h1>Resumo de consulta (documento fictício)</h1>
  <p>Paciente sintética, sem vínculo com pessoa real.</p>
  <p>Alergias:</p><p>- Ibuprofeno (urticária em 2019)</p>
  <p>Em uso de sertralina 50 mg pela manhã.</p>
  <p>Mãe com diabetes.</p>`;
const SCANNED_REPORT = `<style>body{font:26px/1.7 Georgia,serif;margin:110px;transform:rotate(.6deg)}h1{font-size:38px}td{padding:4px 90px 4px 0}</style>
  <h1>Resultado de exames (documento fictício)</h1>
  <p>Paciente: Ana Exemplo</p>
  <table><tr><td>Creatinina</td><td>1,4</td><td>mg/dL</td></tr><tr><td>Potássio</td><td>5,1</td><td>mEq/L</td></tr>
  <tr><td>Hemoglobina</td><td>11,2</td><td>g/dL</td></tr></table>
  <p>Nega alergia a penicilina. Em acompanhamento de hipertensão.</p>`;

const wait = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

async function waitFor(url, timeout = 60_000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url);
      if (response.ok) return;
    } catch {
      // O processo ainda está iniciando.
    }
    await wait(300);
  }
  throw new Error(`Timeout aguardando readiness de ${url}`);
}

function start(command, args, options) {
  const child = spawn(command, args, { ...options, stdio: "ignore" });
  children.push(child);
  return child;
}

async function settle(page) {
  await page.waitForLoadState("domcontentloaded");
  await page.locator(".page-enter").waitFor({ state: "visible" });
  await page.waitForFunction(() => {
    const element = document.querySelector(".page-enter");
    return element && getComputedStyle(element).opacity === "1";
  });
  await page.evaluate(() => document.fonts.ready);
}

async function login(page, role) {
  const [email, password] = accounts[role];
  await page.context().clearCookies();
  await page.goto(`${frontendUrl}/login`);
  await page.getByLabel(/e-mail/i).fill(email);
  await page.getByLabel(/senha/i).fill(password);
  await page.getByRole("button", { name: /^Entrar$/ }).click();
  await page.waitForURL((url) => url.pathname !== "/login");
  await settle(page);
}

/** O portal é outro aplicativo: não tem a moldura nem a sessão da equipe. */
async function openPortal(page) {
  await page.goto(`${frontendUrl}/portal/demo`);
  await page.getByRole("button", { name: "Preencher com a conta fictícia" }).click();
  await page.getByRole("button", { name: "Entrar", exact: true }).click();
  await page.getByRole("button", { name: "Li e quero continuar" }).click();
  await page.locator(".portal-card").first().waitFor();
}

async function navigate(page, route) {
  await page.goto(`${frontendUrl}${route}`);
  await settle(page);
  if (page.url().includes("access-denied")) throw new Error(`Perfil sem acesso a ${route}.`);
  await page.getByRole("main").getByRole("status").filter({ hasText: /Carregando|Loading/ }).first()
    .waitFor({ state: "hidden" });
}

// O seed marca os horários demonstrativos no próximo dia útil da unidade.
async function openSeededDay(page) {
  const day = new Date();
  do day.setDate(day.getDate() + 1); while ([0, 6].includes(day.getDay()));
  const value = [day.getFullYear(), day.getMonth() + 1, day.getDate()].map((part) => String(part).padStart(2, "0")).join("-");
  await page.getByLabel("Ir para a data").fill(value);
  await page.getByText("Ana Exemplo").first().waitFor();
}

async function generateReport(page) {
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Baixar relatório técnico" }).click();
  await download;
}

async function screenshot(page, name) {
  const file = `${name}.png`;
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: path.join(stageDir, file), animations: "disabled", caret: "hide" });
  images.push(file);
}

async function setTheme(page, theme) {
  await page.evaluate((value) => window.localStorage.setItem("prescripta:theme", value), theme);
  await page.reload();
  await settle(page);
}

async function makeLetter(context) {
  const printer = await context.newPage();
  await printer.setContent(LETTER);
  const buffer = await printer.pdf({ format: "A4" });
  await printer.close();
  return { name: "resumo-ficticio.pdf", mimeType: "application/pdf", buffer };
}

/** O mesmo laudo como saído de um digitalizador: só imagem, sem texto dentro do arquivo. */
async function makeScan(context) {
  const printer = await context.newPage();
  await printer.setViewportSize({ width: 1240, height: 1754 });
  await printer.setContent(SCANNED_REPORT);
  const picture = (await printer.screenshot()).toString("base64");
  await printer.setContent(`<style>@page{margin:0}body{margin:0}img{width:210mm;display:block}</style><img src="data:image/png;base64,${picture}">`);
  const buffer = await printer.pdf({ format: "A4" });
  await printer.close();
  return { name: "exame-digitalizado-ficticio.pdf", mimeType: "application/pdf", buffer };
}

async function fillCheck(page, medication, amount) {
  await page.locator('[name="patient_id"]').selectOption("1");
  await page.locator('[name="medication_id"]').selectOption({ label: medication });
  await page.locator('[name="amount"]').fill(amount);
  await page.locator('[name="frequency_per_day"]').fill("2");
  await page.locator('[name="route"]').selectOption("oral");
}

function trackBrowserErrors(page, browserErrors, prefix = "") {
  page.on("pageerror", (error) => browserErrors.push(`${prefix}pageerror: ${error.message}`));
  page.on("console", (message) => {
    if (message.type() !== "error") return;
    const location = message.location().url;
    const expectedAnonymousProbe = /\/api\/(auth|portal)\/me$/.test(location) && message.text().includes("Failed to load resource");
    if (!expectedAnonymousProbe) browserErrors.push(`${prefix}console: ${message.text()} (${location || "sem URL"})`);
  });
}

/** Grava a página pelo protocolo do navegador: quadros nítidos, com o tempo real de cada um. */
async function record(page, story) {
  const session = await page.context().newCDPSession(page);
  const frames = [];
  const captions = [];
  const seconds = () => frames.at(-1)?.at ?? 0;
  session.on("Page.screencastFrame", ({ data, metadata, sessionId }) => {
    const at = metadata.timestamp - (frames[0]?.absolute ?? metadata.timestamp);
    frames.push({ at, absolute: metadata.timestamp, data });
    void session.send("Page.screencastFrameAck", { sessionId }).catch(() => undefined);
  });
  await session.send("Page.startScreencast", { format: "png", maxWidth: 1280, maxHeight: 800 });
  const started = Date.now();
  await story((pt, en, es) => captions.push({ at: (Date.now() - started) / 1000, pt, en, es }));
  const total = (Date.now() - started) / 1000;
  await session.send("Page.stopScreencast");
  if (frames.length < 20 || seconds() < 30) throw new Error("A gravação ficou curta demais.");
  const list = [];
  for (const [index, frame] of frames.entries()) {
    const file = path.join(tempDir, `frame-${String(index).padStart(5, "0")}.png`);
    await fs.writeFile(file, Buffer.from(frame.data, "base64"));
    const until = frames[index + 1]?.at ?? total;
    list.push(`file '${file.replaceAll("\\", "/")}'`, `duration ${Math.max(0.01, until - frame.at).toFixed(3)}`);
  }
  list.push(list.at(-2));
  const listPath = path.join(tempDir, "frames.txt");
  await fs.writeFile(listPath, `${list.join("\n")}\n`, "utf8");
  return { listPath, captions, total };
}

function ffmpeg(args) {
  const result = spawnSync("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", ...args], { stdio: "inherit" });
  if (result.status !== 0) throw new Error("O ffmpeg falhou ao gerar a apresentação.");
}

async function writeOverview({ listPath, captions, total }) {
  const input = ["-f", "concat", "-safe", "0", "-i", listPath];
  ffmpeg([...input, "-vf", "fps=6,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle", "-loop", "0", path.join(stageDir, overview.gif)]);
  ffmpeg([...input, "-vf", "fps=24,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-movflags", "+faststart", "-an", path.join(stageDir, overview.video)]);
  ffmpeg(["-ss", String(captions.at(-2).at + 2), "-i", path.join(stageDir, overview.video), "-frames:v", "1", path.join(stageDir, overview.poster)]);
  const clock = (value) => `00:${String(Math.floor(value / 60)).padStart(2, "0")}:${(value % 60).toFixed(3).padStart(6, "0")}`;
  for (const [index, language] of ["pt", "en", "es"].entries()) {
    const cues = captions.map((item, position) =>
      `${clock(item.at)} --> ${clock(captions[position + 1]?.at ?? total)}\n${item[language]}`);
    await fs.writeFile(path.join(stageDir, overview.captions[index]), `WEBVTT\n\n${cues.join("\n\n")}\n`, "utf8");
  }
}

/** Cursor desenhado só durante a gravação; o navegador sem janela não mostra o dele. */
function showCursor() {
  const cursor = document.createElement("div");
  cursor.setAttribute("aria-hidden", "true");
  cursor.innerHTML = '<svg width="26" height="26" viewBox="0 0 24 24"><path d="M4 2l15 11-6.6 1.1L9 20z" fill="#111827" stroke="#fff" stroke-width="1.6"/></svg>';
  cursor.style.cssText = "position:fixed;z-index:2147483647;pointer-events:none;left:0;top:0";
  const place = (x, y) => { cursor.style.transform = `translate(${x}px,${y}px)`; };
  const [x, y] = (sessionStorage.getItem("capture:cursor") ?? "640,400").split(",");
  place(x, y);
  addEventListener("mousemove", (event) => {
    place(event.clientX, event.clientY);
    sessionStorage.setItem("capture:cursor", `${event.clientX},${event.clientY}`);
  }, true);
  addEventListener("DOMContentLoaded", () => document.documentElement.append(cursor));
}

async function pointAt(page, locator) {
  await locator.evaluate((element) => element.scrollIntoView({ behavior: "smooth", block: "center" }));
  await wait(650);
  const box = await locator.boundingBox();
  await page.mouse.move(box.x + Math.min(box.width / 2, 180), box.y + box.height / 2, { steps: 24 });
  await wait(250);
}

async function press(page, locator) {
  await pointAt(page, locator);
  await locator.click();
}

async function overviewStory(page, letter, caption) {
  caption("O médico entra com uma conta de demonstração.", "The physician signs in with a demo account.", "El médico inicia sesión con una cuenta de demostración.");
  await page.goto(`${frontendUrl}/login`);
  await wait(1500);
  const [email, password] = accounts.medico;
  await press(page, page.getByLabel(/e-mail/i));
  await page.getByLabel(/e-mail/i).pressSequentially(email, { delay: 28 });
  await press(page, page.getByLabel(/senha/i));
  await page.getByLabel(/senha/i).pressSequentially(password, { delay: 28 });
  await press(page, page.getByRole("button", { name: /^Entrar$/ }));
  await page.getByRole("heading", { name: /^Olá,/ }).waitFor();
  await wait(3000);
  const menu = page.getByRole("navigation").first();
  caption("A agenda mostra os horários da própria equipe.", "The schedule shows the team's own appointments.", "La agenda muestra las citas de su propio equipo.");
  await press(page, menu.getByRole("link", { name: "Agenda" }));
  await settle(page);
  await openSeededDay(page);
  await wait(3200);
  caption("No prontuário sintético, um laudo em PDF é anexado e lido.", "In the synthetic record, a PDF letter is attached and read.", "En la historia clínica sintética se adjunta y se lee un informe en PDF.");
  await press(page, menu.getByRole("link", { name: "Pacientes" }));
  await settle(page);
  await wait(1200);
  await press(page, page.locator('a[href="/patients/1"]').first());
  await settle(page);
  await wait(1800);
  const documents = page.getByRole("region", { name: "Documentos clínicos" });
  await pointAt(page, documents.getByLabel(/Arquivo PDF, até/));
  await documents.getByLabel(/Arquivo PDF, até/).setInputFiles(letter);
  await wait(900);
  await press(page, documents.getByRole("button", { name: "Anexar documento" }));
  await press(page, documents.getByRole("button", { name: "Extrair itens" }));
  const allergy = documents.getByRole("checkbox", { name: /^ibuprofeno/i });
  await allergy.waitFor();
  caption("Cada item vem com o trecho de origem. Nada é aceito sozinho.", "Each item comes with its source excerpt. Nothing is accepted on its own.", "Cada elemento viene con su fragmento de origen. Nada se acepta solo.");
  await pointAt(page, allergy);
  await wait(3500);
  await allergy.click();
  await wait(1200);
  await press(page, documents.getByRole("button", { name: /^Registrar 1 aceitos/ }));
  await documents.getByRole("heading", { name: "Aceitos (1)" }).waitFor();
  await pointAt(page, documents.getByRole("heading", { name: "Aceitos (1)" }));
  await wait(3000);
  caption("Agora uma checagem de ibuprofeno para a mesma pessoa.", "Now an ibuprofen check for the same person.", "Ahora, una comprobación de ibuprofeno para la misma persona.");
  await press(page, menu.getByRole("link", { name: "Checagem clínica" }));
  await settle(page);
  await wait(1200);
  await pointAt(page, page.locator('[name="patient_id"]'));
  await fillCheck(page, "Ibuvida (ibuprofeno)", "400");
  await wait(2000);
  await press(page, page.getByRole("button", { name: "Executar checagem" }));
  const blocked = page.getByRole("heading", { name: "Prescrição bloqueada" });
  await blocked.waitFor();
  caption("A alergia recém-aceita bloqueia a prescrição, com a regra e a fonte.", "The allergy just accepted blocks the prescription, with its rule and source.", "La alergia recién aceptada bloquea la prescripción, con su regla y su fuente.");
  await pointAt(page, blocked);
  await wait(5000);
  await page.mouse.wheel(0, 420);
  await wait(4500);
  caption("O mesmo sistema em tema escuro.", "The same system in the dark theme.", "El mismo sistema en tema oscuro.");
  await page.evaluate(() => scrollTo({ top: 0, behavior: "smooth" }));
  await wait(600);
  await press(page, page.locator("details > summary").first());
  await wait(500);
  await press(page, page.getByRole("radio", { name: "Escuro" }));
  await wait(3500);
}

function imageDimensions(buffer, extension) {
  if (extension === ".png") {
    return { width: buffer.readUInt32BE(16), height: buffer.readUInt32BE(20) };
  }
  if (extension === ".gif") {
    return { width: buffer.readUInt16LE(6), height: buffer.readUInt16LE(8) };
  }
  if (extension === ".mp4") return { width: 1280, height: 800 };
  if (extension === ".vtt") return {};
  throw new Error(`Formato não suportado no manifesto: ${extension}`);
}

async function writeManifest(directory, files) {
  const assets = [];
  for (const file of files) {
    const buffer = await fs.readFile(path.join(directory, file));
    assets.push({
      file,
      bytes: buffer.length,
      ...imageDimensions(buffer, path.extname(file).toLowerCase()),
      sha256: crypto.createHash("sha256").update(buffer).digest("hex"),
    });
  }
  await fs.writeFile(path.join(directory, "manifest.json"), `${JSON.stringify({ version, generator: "scripts/capture-current-assets.mjs", assets }, null, 2)}\n`, "utf8");
}

async function replaceDirectoryAtomically(target, stage, backup) {
  await fs.rm(backup, { recursive: true, force: true });
  try {
    await fs.rename(target, backup);
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
  try {
    await fs.rename(stage, target);
    await fs.rm(backup, { recursive: true, force: true });
  } catch (error) {
    try { await fs.rename(backup, target); } catch { /* preserve the original error */ }
    throw error;
  }
}

function allFiles() {
  return [...images, overview.gif, overview.video, overview.poster, ...overview.captions].sort();
}

async function stageReleaseArchive() {
  await fs.rm(releaseStageDir, { recursive: true, force: true });
  await fs.mkdir(releaseStageDir, { recursive: true });
  const releaseFiles = [];
  for (const file of allFiles()) {
    const extension = path.extname(file);
    const archived = `${path.basename(file, extension)}-v${version}${extension}`;
    await fs.copyFile(path.join(stageDir, file), path.join(releaseStageDir, archived));
    releaseFiles.push(archived);
  }
  await writeManifest(releaseStageDir, releaseFiles.sort());
}

await fs.rm(stageDir, { recursive: true, force: true });
await fs.mkdir(stageDir, { recursive: true });
let backend;

/** Banco novo a cada chamada: a gravação começa sem o que as capturas criaram. */
async function startBackend(database) {
  backend = start(python, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8014"], {
    cwd: path.join(root, "backend"),
    env: {
      ...process.env,
      PRESCRIPTA_DATABASE_URL: `sqlite:///${path.join(tempDir, database).replaceAll("\\", "/")}`,
      PRESCRIPTA_CORS_ORIGINS: frontendUrl,
      PRESCRIPTA_AI_ENABLE_EXTERNAL_CALLS: "false",
      PRESCRIPTA_WEBHOOK_HOSTS: "ehr.exemplo.org",
    },
  });
  await waitFor(`${apiUrl}/health`);
}

async function stopBackend() {
  const exited = new Promise((resolve) => backend.once("exit", resolve));
  backend.kill();
  await exited;
}

start(process.execPath, [viteEntry, "--host", "127.0.0.1", "--port", "5178"], {
  cwd: path.join(root, "frontend"),
  env: { ...process.env, VITE_API_URL: apiUrl },
});

let browser;
try {
  await startBackend("capture.db");
  await waitFor(frontendUrl);
  browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    colorScheme: "light",
    locale: "pt-BR",
    reducedMotion: "reduce",
  });
  const page = await context.newPage();
  const browserErrors = [];
  trackBrowserErrors(page, browserErrors);

  await page.goto(`${frontendUrl}/login`);
  await page.getByRole("heading", { name: "Entrar" }).waitFor();
  await screenshot(page, "login");

  await login(page, "medico");
  await screenshot(page, "dashboard");
  await page.getByLabel("Selecionar idioma").selectOption("en-US");
  await page.getByRole("heading", { name: /^Hello,/ }).waitFor();
  await screenshot(page, "dashboard-en-US");
  await page.getByLabel("Select language").selectOption("es-ES");
  await page.getByRole("heading", { name: /^Hola,/ }).waitFor();
  await screenshot(page, "dashboard-es-ES");
  await page.getByLabel("Seleccionar idioma").selectOption("pt-BR");
  await page.getByRole("heading", { name: /^Olá,/ }).waitFor();

  await navigate(page, "/patients/1");
  await screenshot(page, "patient-workspace");
  const documents = page.getByRole("region", { name: "Documentos clínicos" });
  await documents.getByLabel(/Arquivo PDF, até/).setInputFiles(await makeLetter(context));
  await documents.getByRole("button", { name: "Anexar documento" }).click();
  await documents.getByRole("button", { name: "Extrair itens" }).click();
  const allergy = documents.getByRole("checkbox", { name: /^ibuprofeno/i });
  await allergy.check();
  await documents.getByText(/^Citados, mas não propostos/).click();
  await documents.getByRole("heading", { name: "Itens encontrados" }).evaluate((element) => element.scrollIntoView({ block: "center" }));
  await screenshot(page, "document-review");
  await documents.getByRole("button", { name: /^Registrar 1 aceitos/ }).click();
  await documents.getByRole("heading", { name: "Aceitos (1)" }).waitFor();

  await documents.getByLabel(/Arquivo PDF, até/).setInputFiles(await makeScan(context));
  await documents.getByRole("button", { name: "Anexar documento" }).click();
  await documents.getByRole("button", { name: "Ler 1 página digitalizada" }).click();
  await documents.getByRole("button", { name: "Extrair itens" }).first().click();
  await documents.getByRole("heading", { name: "Itens encontrados" }).evaluate((element) => element.scrollIntoView({ block: "start" }));
  await screenshot(page, "scanned-review");

  await navigate(page, "/prescription-check");
  await fillCheck(page, "Ibuvida (ibuprofeno)", "400");
  await screenshot(page, "clinical-check");
  for (const [medication, file, heading] of [
    ["Ibuvida (ibuprofeno)", "clinical-result", "Prescrição bloqueada"],
    ["Metfor (metformina)", "clinical-abstention", /Dados insuficientes|Cobertura insuficiente|Revisão necessária/],
  ]) {
    await fillCheck(page, medication, "400");
    await page.getByRole("button", { name: "Executar checagem" }).click();
    const decision = page.getByRole("heading", { name: heading });
    await decision.waitFor();
    await decision.evaluate((element) => element.scrollIntoView({ block: "center" }));
    await screenshot(page, file);
    if (file === "clinical-result") await generateReport(page);
  }
  await navigate(page, "/");
  await page.keyboard.press("Control+k");
  await page.getByRole("combobox", { name: "Ir para" }).fill("ana");
  await page.getByRole("option", { name: /Ana Exemplo/ }).waitFor();
  await screenshot(page, "quick-open");
  await page.keyboard.press("Escape");
  await setTheme(page, "dark");
  await navigate(page, "/");
  await screenshot(page, "dashboard-dark");
  await navigate(page, "/patients/1");
  await screenshot(page, "patient-workspace-dark");
  await setTheme(page, "light");

  for (const [role, route, name] of [
    ["medico", "/medications", "medications"],
    ["medico", "/protocols", "protocols"],
    ["medico", "/reports", "reports"],
    ["recepcao", "/schedule", "schedule"],
    ["recepcao", "/patient-portal", "portal-access"],
    ["fisioterapia", "/patients/1/records", "clinical-record"],
    ["admin", "/record-templates", "record-templates"],
    ["farmacia", "/pharmacy", "pharmacy"],
    ["farmacia", "/clinical-imports", "reconciliation"],
    ["pesquisa", "/evidence", "evidence"],
    ["pesquisa", "/research", "research-workspace"],
    ["auditor", "/audit", "audit"],
    ["admin", "/settings/ai", "ai-settings"],
    ["admin", "/users", "users"],
    ["admin", "/account/security", "account-security"],
    ["admin", "/platform", "platform"],
    ["escuta", "/organization", "organization"],
    ["psicologia", "/", "organization-switch"],
    ["fisioterapia", "/patients/1", "portal-release"],
    ["recepcao", "/finance?tab=charges", "finance-charge"],
    ["admin", "/finance?tab=reports", "finance-report"],
    ["admin", "/stock", "stock"],
    ["escuta", "/organization", "subscription"],
    ["farmacia", "/account/security", "connection-request"],
    ["admin", "/organization", "connections"],
  ]) {
    await login(page, role);
    await navigate(page, route);
    if (name === "schedule") await openSeededDay(page);
    if (name === "portal-access") {
      await page.getByRole("searchbox").fill("Ana Exemplo");
      await page.getByRole("button", { name: /Ana Exemplo/ }).first().click();
      await page.getByRole("heading", { name: "Quem entra por Ana Exemplo" }).waitFor();
    }
    if (name === "clinical-record") {
      await page.getByRole("main").locator('a[href^="/records/"]').first().click();
      await page.getByText("Assinado", { exact: true }).waitFor();
    }
    if (name === "portal-release") {
      const title = "Exercícios para casa (documento fictício)";
      const documents = page.locator("#documents");
      await documents.getByRole("radio", { name: "Texto" }).check();
      await documents.getByLabel("Título do documento").fill(title);
      await documents.locator("textarea").first().fill("Texto fictício de orientação para casa.");
      await documents.locator("form button[type=submit]").click();
      await documents.locator("li").filter({ hasText: title }).getByRole("button", { name: "Liberar no portal" }).click();
      await page.getByRole("dialog").getByText(/^Quem vai ler/).waitFor();
    }
    if (name === "finance-charge") {
      await page.getByRole("button", { name: /Carlos Demonstração/ }).click();
      await page.getByRole("dialog").getByText("Recebimento", { exact: true }).waitFor();
    }
    if (name === "subscription") await page.getByRole("region", { name: "Assinatura do Prescripta" }).evaluate((panel) => { panel.scrollIntoView(); window.scrollBy(0, -96); });
    if (name === "connection-request") {
      // O código aparece nesta tela: preenche o pedido, sem guardar a imagem dela.
      await page.getByRole("button", { name: "Pedir conexão" }).click();
      await page.getByLabel("Nome do outro sistema").fill("Prontuário Simulado");
      await page.getByLabel("Para que serve").fill("Conferir prescrições de teste antes de assinar");
      for (const box of await page.getByRole("region", { name: "Conexões com outros sistemas" }).getByRole("checkbox").all()) await box.check();
      await page.getByRole("button", { name: "Enviar pedido" }).click();
      await page.getByLabel("Código de acesso").waitFor();
      continue;
    }
    if (name === "connections") await page.getByRole("button", { name: "Aprovar Prontuário Simulado" }).evaluate((button) => button.scrollIntoView({ block: "center" }));
    if (name === "organization-switch") {
      await page.locator("details > summary").first().click();
      await page.getByRole("button", { name: /Espaço Escuta/ }).waitFor();
    }
    await screenshot(page, name);
    if (name === "connections") {
      const connection = page.getByRole("listitem").filter({ hasText: "Prontuário Simulado" });
      await page.getByRole("button", { name: "Aprovar Prontuário Simulado" }).click();
      await connection.getByRole("button", { name: "Enviar avisos a Prontuário Simulado" }).click();
      const address = connection.getByLabel("Endereço que recebe os avisos");
      await address.fill("https://ehr.exemplo.org/avisos");
      // O segredo só aparece depois de salvar: a imagem é feita antes.
      await address.evaluate((element) => element.scrollIntoView({ block: "center" }));
      await screenshot(page, "signed-notices");
    }
    if (name !== "research-workspace") continue;
    await page.getByRole("tab", { name: "Análise" }).click();
    await page.getByRole("tab", { name: "Comparação e métodos" }).waitFor();
    await screenshot(page, "research-analysis");
  }

  const mobilePage = await context.newPage();
  await mobilePage.setViewportSize({ width: 390, height: 844 });
  trackBrowserErrors(mobilePage, browserErrors, "mobile ");
  await login(mobilePage, "recepcao");
  await openSeededDay(mobilePage);
  await screenshot(mobilePage, "mobile-schedule");
  await login(mobilePage, "medico");
  await mobilePage.getByRole("button", { name: "Abrir navegação" }).click();
  await screenshot(mobilePage, "mobile-navigation");
  await openPortal(mobilePage);
  await screenshot(mobilePage, "portal-phone");
  await mobilePage.close();
  await context.close();

  await stopBackend();
  await startBackend("overview.db");
  const stage = await browser.newContext({ viewport: { width: 1280, height: 800 }, colorScheme: "light", locale: "pt-BR" });
  await stage.addInitScript(showCursor);
  const letter = await makeLetter(stage);
  const actor = await stage.newPage();
  trackBrowserErrors(actor, browserErrors, "vídeo ");
  const recording = await record(actor, (caption) => overviewStory(actor, letter, caption));
  await stage.close();

  if (browserErrors.length) {
    throw new Error(`Captura recusada por erros no navegador:\n${browserErrors.join("\n")}`);
  }
  await writeOverview(recording);
  await writeManifest(stageDir, allFiles());
  await stageReleaseArchive();
  await replaceDirectoryAtomically(releaseDir, releaseStageDir, releaseBackupDir);
  await replaceDirectoryAtomically(currentDir, stageDir, backupDir);
  console.log(`Assets v${version} captured in current/ and v${version}/.`);
} finally {
  if (browser) await browser.close().catch(() => undefined);
  for (const child of children.reverse()) child.kill();
  await Promise.race([
    Promise.all(children.map((child) => child.exitCode === null
      ? new Promise((resolve) => child.once("exit", resolve))
      : Promise.resolve())),
    wait(3_000),
  ]);
  await fs.rm(stageDir, { recursive: true, force: true });
  await fs.rm(releaseStageDir, { recursive: true, force: true });
  await fs.rm(tempDir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
}
