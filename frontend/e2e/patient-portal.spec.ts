import AxeBuilder from "@axe-core/playwright";
import { devices, expect, test, type Browser, type BrowserContext, type Page } from "@playwright/test";

import { login, type DemoRole } from "./helpers";

const API = "http://127.0.0.1:8013/api";
const HOME = "/portal/demo";
const ANA = { email: "ana@portal.local", password: "Portal@12345" };
const phone = { ...devices["Pixel 7"], locale: "pt-BR", colorScheme: "light" } as const;

/** Cada pessoa no seu aparelho: nada de um acesso serve de atalho para o outro. */
const opened: BrowserContext[] = [];
async function device(browser: Browser, options: object = { locale: "pt-BR" }) {
  const context = await browser.newContext({ ...options, reducedMotion: "reduce", baseURL: "http://127.0.0.1:5177" });
  opened.push(context);
  return context.newPage();
}
test.afterEach(async () => {
  await Promise.all(opened.splice(0).map((context) => context.close()));
});

async function staff(browser: Browser, role: DemoRole) {
  const page = await device(browser);
  await login(page, role);
  return page;
}

async function patient(browser: Browser) {
  const page = await device(browser, phone);
  await enter(page);
  return page;
}

async function enter(page: Page) {
  await page.goto(HOME);
  await page.getByLabel("E-mail").fill(ANA.email);
  await page.getByLabel("Senha").fill(ANA.password);
  await page.getByRole("button", { name: "Entrar", exact: true }).click();
  const heading = page.getByRole("heading", { level: 1, name: /horários/i });
  const notice = page.getByRole("button", { name: "Li e quero continuar" });
  await expect(heading.or(notice)).toBeVisible();
  if (await notice.isVisible()) await notice.click();
  await expect(heading).toBeVisible();
}

async function openAna(page: Page) {
  await page.goto("/patients");
  await page.getByRole("link", { name: /Ana Exemplo/ }).first().click();
  await expect(page.getByRole("heading", { level: 2, name: "No portal do paciente" })).toBeVisible();
}

const accessible = async (page: Page) => {
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
};

test("paciente pede, recepção aprova, profissional libera e o paciente lê até a retirada", async ({ browser }) => {
  test.setTimeout(90_000);
  const ana = await patient(browser);

  // O número termina em 0001: o canal simulado responde que está fora do ar.
  await ana.goto(`${HOME}/conta`);
  await ana.getByLabel("SMS", { exact: true }).check();
  await ana.getByLabel("Telefone com código do país").fill("+55 11 90000-0001");
  await ana.getByRole("combobox", { name: "De", exact: true }).selectOption("0");
  await ana.getByRole("combobox", { name: "Até", exact: true }).selectOption("0");
  await ana.getByRole("button", { name: "Salvar escolhas" }).click();
  await expect(ana.getByText("Escolhas salvas.")).toBeVisible();

  await ana.goto(`${HOME}/marcar`);
  await ana.getByRole("group", { name: "O que você precisa?" }).getByRole("radio").first().check();
  await ana.getByRole("group", { name: "Onde?" }).getByRole("radio").first().check();
  // Duas semanas adiante, longe dos horários que as outras jornadas usam.
  await ana.getByRole("button", { name: "Datas seguintes" }).click();
  await expect(ana.getByRole("button", { name: "Datas anteriores" })).toBeVisible();
  await ana.locator(".slot-chip").first().click();
  const answer = ana.waitForResponse((response) => response.request().method() === "POST" && response.url().includes("/appointments"));
  await ana.getByRole("button", { name: "Enviar pedido" }).click();
  const booked = (await (await answer).json()) as { id: number; starts_at: string; };
  await expect(ana.getByRole("heading", { name: "Pedido enviado" })).toBeVisible();
  await ana.getByRole("link", { name: "Ver os horários" }).click();
  await expect(ana.getByText("Esperando a clínica confirmar").first()).toBeVisible();

  const reception = await staff(browser, "recepcao");
  const local = new Date(booked.starts_at).toLocaleString("sv-SE", { timeZone: "America/Sao_Paulo" });
  const day = new Date(booked.starts_at).toLocaleDateString("pt-BR", { timeZone: "America/Sao_Paulo", day: "numeric", month: "long" });
  // O pedido é para daqui a semanas: a recepção o acha na lista, sem adivinhar o dia na agenda.
  await reception.goto("/schedule?tab=requested");
  const waiting = reception.getByRole("listitem").filter({ hasText: "Ana Exemplo" }).filter({ hasText: day }).filter({ hasText: local.slice(11, 16) });
  await waiting.getByRole("button", { name: /Responder/ }).click();
  await reception.getByRole("dialog").getByRole("button", { name: "Aprovar pedido" }).click();
  await expect(reception.getByRole("dialog").getByRole("button", { name: "Aprovar pedido" })).toHaveCount(0);
  await expect(waiting).toHaveCount(0);

  await ana.reload();
  // O próximo horário abre em cartão; os demais ficam recolhidos, com dia, hora e situação à vista.
  const visit = ana.locator("main summary, main .portal-card:not(details *)").filter({ hasText: day }).filter({ hasText: local.slice(11, 16) });
  await expect(visit).toContainText("Marcado");

  const title = `Laudo fictício ${Date.now()}`;
  const clinician = await staff(browser, "fisioterapia");
  await openAna(clinician);
  const documents = clinician.locator("#documents");
  await documents.getByRole("radio", { name: "Texto" }).check();
  await documents.getByLabel("Título do documento").fill(title);
  await documents.locator("textarea").first().fill("Conteúdo fictício do laudo liberado.");
  await documents.locator("form button[type=submit]").click();
  const row = documents.locator("li").filter({ hasText: title }).first();
  await expect(row).toBeVisible();

  // Anexar não publica nada.
  await ana.goto(`${HOME}/documentos`);
  await expect(ana.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(ana.getByText(title)).toHaveCount(0);

  await row.getByRole("button", { name: "Liberar no portal" }).click();
  await expect(clinician.getByRole("dialog").getByText(/^Quem vai ler: Ana Exemplo/)).toBeVisible();
  await clinician.getByRole("dialog").getByRole("button", { name: "Liberar agora" }).click();
  await expect(row.getByText("Liberado no portal")).toBeVisible();

  await ana.reload();
  await ana.getByRole("link", { name: new RegExp(title) }).click();
  await expect(ana.getByText("Conteúdo fictício do laudo liberado.")).toBeVisible();
  const reading = ana.url();

  // O aviso tentou sair, o canal falhou, e há nova tentativa com hora marcada. Repetir não duplica.
  const admin = await staff(browser, "admin");
  const dispatch = () => admin.request.post(`${API}/clinic/reminders/dispatch`);
  expect((await dispatch()).ok()).toBe(true);
  expect((await dispatch()).ok()).toBe(true);
  await reception.goto("/patient-portal?tab=messages");
  await reception.getByLabel("Mostrar").selectOption({ label: "Na fila" });
  const message = reception.getByRole("listitem").filter({ hasText: "Conteúdo novo no portal" });
  await expect(message).toHaveCount(1);
  await expect(message).toContainText("O canal estava fora do ar.");
  await expect(message).toContainText("1 tentativa.");
  await expect(message).not.toContainText(title);

  await clinician.reload();
  clinician.on("dialog", (dialog) => void dialog.accept());
  await clinician.getByRole("listitem").filter({ hasText: title }).filter({ hasText: "Quem vê" }).getByRole("button", { name: "Retirar" }).click();
  await expect(row.getByRole("button", { name: "Liberar no portal" })).toBeVisible();
  await ana.goto(reading);
  await expect(ana.getByRole("alert")).toHaveText("Isto não está mais disponível para você.");
  await expect(ana.getByText("Conteúdo fictício do laudo liberado.")).toHaveCount(0);
});

test("responsável entra só com o convite, vê só o recorte, e perde tudo quando o acesso termina", async ({ browser }) => {
  test.setTimeout(120_000);
  const reception = await staff(browser, "recepcao");
  const patients = (await (await reception.request.get(`${API}/clinic/patients?q=Ana Exemplo`)).json()) as { id: number; name: string; birth_date: string }[];
  const { id, birth_date: birthDate } = patients.find((item) => item.name === "Ana Exemplo")!;
  await reception.goto("/patient-portal");
  await reception.getByRole("searchbox").fill("Ana Exemplo");
  await reception.getByRole("button", { name: /Ana Exemplo/ }).first().click();
  await reception.getByLabel("Pessoa autorizada pelo paciente").check();
  await reception.getByLabel("Nome de quem recebe").fill("Caio Fictício");
  await reception.getByLabel("E-mail").fill("caio@portal.local");
  await reception.getByLabel("Em que se baseia o acesso").fill("Autorização fictícia assinada");
  const until = reception.getByLabel("Vale até");
  await until.fill((await until.getAttribute("max"))!);
  await reception.getByLabel("Documentos liberados").uncheck();
  await reception.getByLabel("Pedidos sobre os dados").uncheck();
  await reception.getByRole("button", { name: "Criar convite" }).click();
  const link = await reception.getByLabel("Convite de Caio Fictício").inputValue();

  const caio = await device(browser, phone);
  await caio.goto(`${link.slice(0, -1)}${link.endsWith("A") ? "B" : "A"}`);
  await expect(caio.getByRole("alert")).toContainText("Este convite venceu, já foi usado ou foi cancelado.");
  // A mesma página com outro fragmento não recarrega sozinha.
  await caio.goto("about:blank");
  await caio.goto(link);
  await caio.getByLabel("Data de nascimento do paciente").fill("1901-01-01");
  await caio.getByLabel("Crie uma senha").fill("uma frase fictícia");
  await caio.getByRole("button", { name: "Criar acesso e entrar" }).click();
  await expect(caio.getByRole("alert")).toHaveText("A data de nascimento não confere com a do cadastro.");
  await accessible(caio);
  await caio.getByLabel("Data de nascimento do paciente").fill(birthDate);
  await caio.getByRole("button", { name: "Criar acesso e entrar" }).click();
  await caio.getByRole("button", { name: "Li e quero continuar" }).click();
  await expect(caio.getByRole("heading", { level: 1, name: /horários/i })).toBeVisible();
  await expect(caio.getByRole("link", { name: "Documentos" })).toHaveCount(0);

  // Esconder a aba não protege nada: o servidor recusa o mesmo pedido.
  const refused = async (path: string) => (await caio.request.get(`${API}${path}`)).status();
  expect(await refused(`/portal/patients/${id}/appointments`)).toBe(200);
  for (const part of ["shares", "uploads", "requests"]) expect(await refused(`/portal/patients/${id}/${part}`), part).toBe(404);
  expect(await refused(`/portal/patients/${id + 1}/appointments`)).toBe(404);
  expect(await refused("/portal/shares/1")).toBe(404);
  // As duas sessões não se misturam.
  expect(await refused("/patients")).toBe(401);
  expect(await refused("/portal-admin/messages")).toBe(401);
  expect((await reception.request.get(`${API}/portal/me`)).status()).toBe(401);

  const again = await device(browser, phone);
  await again.goto(link);
  await expect(again.getByRole("alert")).toContainText("já foi usado");

  await reception.reload();
  await reception.getByRole("searchbox").fill("Ana Exemplo");
  await reception.getByRole("button", { name: /Ana Exemplo/ }).first().click();
  reception.on("dialog", (dialog) => void dialog.accept());
  await reception.getByRole("listitem").filter({ hasText: "Caio Fictício" }).getByRole("button", { name: "Encerrar acesso" }).click();
  await expect(reception.getByText("caio@portal.local")).toHaveCount(0);
  expect(await refused(`/portal/patients/${id}/appointments`)).toBe(404);
  await caio.reload();
  await expect(caio.getByText("Nenhum acesso em vigor.", { exact: false })).toBeVisible();
});

test("foto do telefone vira PDF, espera conferência e só então entra no prontuário", async ({ browser }) => {
  test.setTimeout(120_000);
  const ana = await patient(browser);
  await ana.goto(`${HOME}/documentos`);
  // Uma foto diferente a cada execução: o servidor recusa o mesmo arquivo duas vezes.
  const photo = await ana.evaluate(async () => {
    const canvas = Object.assign(document.createElement("canvas"), { width: 900, height: 1200 });
    const context = canvas.getContext("2d")!;
    context.fillStyle = "#eee"; context.fillRect(0, 0, 900, 1200);
    context.fillStyle = "#111"; context.font = "48px sans-serif"; context.fillText(`Exame ficticio ${Date.now()}`, 60, 200);
    return canvas.toDataURL("image/png").split(",")[1];
  });
  const title = `Exame fictício ${Date.now()}`;
  await ana.getByLabel("PDF ou fotos").setInputFiles({ name: "foto.png", mimeType: "image/png", buffer: Buffer.from(photo, "base64") });
  await ana.getByLabel("O que é").fill(title);
  await ana.getByRole("button", { name: "Enviar arquivo" }).click();
  await expect(ana.getByText("Arquivo enviado. A clínica vai conferir.")).toBeVisible();
  await expect(ana.getByRole("listitem").filter({ hasText: title })).toContainText("Esperando a clínica conferir");

  const clinician = await staff(browser, "fisioterapia");
  await openAna(clinician);
  await expect(clinician.getByText(title)).toHaveCount(0);
  await clinician.goto("/patient-portal");
  // O título aparece no próprio campo, que a pessoa pode corrigir.
  await expect(clinician.getByRole("tab", { name: "Arquivos recebidos" })).toHaveAttribute("aria-selected", "true");
  const accept = clinician.getByRole("button", { name: "Guardar no prontuário" }).first();
  await expect(accept).toBeDisabled();
  const download = clinician.waitForEvent("download");
  await clinician.getByRole("button", { name: "Abrir o PDF" }).first().click();
  await download;
  await accept.click();
  await expect(clinician.getByText("Nenhum arquivo esperando")).toBeVisible();
  await openAna(clinician);
  await expect(clinician.locator("#documents").getByText(title).first()).toBeVisible();
  await ana.reload();
  await expect(ana.getByRole("listitem").filter({ hasText: title })).toContainText("Guardado no prontuário");
});

test("encerrar outro aparelho derruba a sessão dele, e cookie trocado não entra", async ({ browser }) => {
  const mine = await patient(browser);
  const other = await patient(browser);
  await mine.goto(`${HOME}/conta`);
  const devicesOpen = mine.getByRole("button", { name: "Encerrar", exact: true });
  await expect(devicesOpen.first()).toBeVisible();
  while (await devicesOpen.count()) {
    const before = await devicesOpen.count();
    await devicesOpen.first().click();
    await expect(devicesOpen).toHaveCount(before - 1);
  }
  await other.reload();
  await expect(other.getByRole("button", { name: "Entrar", exact: true })).toBeVisible();

  const cookie = (await mine.context().cookies()).find((item) => item.name === "prescripta_portal")!;
  expect(cookie.httpOnly).toBe(true);
  expect(await mine.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }]))).not.toContain(cookie.value);
  await mine.context().addCookies([{ ...cookie, value: `${cookie.value.slice(0, -2)}xx` }]);
  await mine.reload();
  await expect(mine.getByRole("button", { name: "Entrar", exact: true })).toBeVisible();
});

test("portal e página da equipe são acessíveis e cabem na tela @responsive", async ({ page }) => {
  test.setTimeout(120_000);
  // A entrada suave das telas deixaria o axe medir a cor no meio do caminho.
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(HOME);
  await expect(page.getByRole("button", { name: "Entrar", exact: true })).toBeVisible();
  await accessible(page);
  await enter(page);
  for (const path of ["", "/marcar", "/documentos", "/pedidos", "/conta"]) {
    await page.goto(`${HOME}${path}`);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("status").filter({ hasText: "Carregando" })).toHaveCount(0);
    await accessible(page);
  }
  await login(page, "recepcao");
  for (const tab of ["access", "requests", "messages"]) {
    await page.goto(`/patient-portal?tab=${tab}`);
    await expect(page.getByRole("heading", { level: 1, name: "Portal do paciente" })).toBeVisible();
    await expect(page.getByText("Carregando")).toHaveCount(0);
    await accessible(page);
  }
});
