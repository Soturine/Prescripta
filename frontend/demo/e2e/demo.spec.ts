import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { TOURS } from "../tours";
import { textPdf } from "./pdf";

const NOTICE = "Demonstração: não digite dados reais.";

/** Falha se a página falar com outro endereço, der erro ou registrar aviso. */
async function open(page: Page) {
  const problems: string[] = [];
  page.on("request", (request) => {
    if (/^(https?|wss?):/.test(request.url()) && !request.url().startsWith("http://127.0.0.1:5178/Prescripta/demo/")) problems.push(request.url());
  });
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => { if (message.type() === "error") problems.push(message.text()); });
  await page.goto("./");
  await expect(page.getByRole("progressbar")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Entrar" })).toBeVisible({ timeout: 75_000 });
  return problems;
}

async function enter(page: Page, account: string, first = /^Olá,/) {
  await page.getByRole("button", { name: new RegExp(`${account}@`) }).click();
  await expect(page.getByRole("heading", { level: 1, name: first })).toBeVisible();
}

const go = (page: Page, route: string) => page.evaluate((hash) => { window.location.hash = hash; }, `#/${route}`);

test("alergia aceita no laudo bloqueia a prescrição, sem servidor", async ({ page }) => {
  const problems = await open(page);
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((item) => `${item.id}: ${item.nodes.map((node) => node.target).join(", ")}`)).toEqual([]);
  await enter(page, "medico");

  await go(page, "patients/1");
  const documents = page.getByRole("region", { name: "Documentos clínicos" });
  await documents.getByLabel(/Arquivo PDF, até/).setInputFiles({
    name: "laudo.pdf",
    mimeType: "application/pdf",
    buffer: textPdf(["Resumo de consulta ficticio", "Alergias:", "- Ibuprofeno (urticaria em 2019)", "Em uso de sertralina 50 mg pela manha."]),
  });
  await documents.getByLabel("Título do documento").fill("Laudo fictício");
  await documents.getByRole("button", { name: "Anexar documento" }).click();
  await documents.getByRole("button", { name: "Extrair itens" }).click();
  await documents.getByRole("checkbox", { name: /^ibuprofeno/i }).check();
  await documents.getByRole("button", { name: /^Registrar 1 aceitos/ }).click();
  await expect(documents.getByRole("heading", { name: "Aceitos (1)" })).toBeVisible();

  await go(page, "prescription-check");
  await page.locator('[name="patient_id"]').selectOption("1");
  await page.locator('[name="medication_id"]').selectOption({ label: "Ibuvida (ibuprofeno)" });
  await page.locator('[name="amount"]').fill("400");
  await page.locator('[name="frequency_per_day"]').fill("2");
  await page.locator('[name="route"]').selectOption("oral");
  await page.getByRole("button", { name: "Executar checagem" }).click();
  await expect(page.getByRole("heading", { name: "Prescrição bloqueada" })).toBeVisible();

  // O aviso continua na tela com a página rolada, e o cabeçalho não o cobre.
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  const notice = page.getByText(NOTICE);
  await expect(notice).toBeInViewport({ ratio: 1 });
  const [bar, header] = await Promise.all([page.getByRole("complementary", { name: "Aviso da demonstração" }).boundingBox(), page.locator("header.sticky").boundingBox()]);
  expect(header!.y).toBeGreaterThanOrEqual(bar!.y + bar!.height - 1);

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Baixar relatório técnico" }).click();
  expect((await download).suggestedFilename()).toMatch(/\.pdf$/);
  expect(problems).toEqual([]);
});

test("ninguém grava chave de IA, e recarregar apaga tudo", async ({ page }) => {
  const problems = await open(page);
  await enter(page, "admin");
  await go(page, "settings/ai");
  await expect(page.getByRole("heading", { name: "Configurações de IA" })).toBeVisible();
  await expect(page.locator('input[type="password"]')).toHaveCount(0);
  await page.getByRole("button", { name: "Recomeçar" }).click();
  await expect(page.getByRole("heading", { name: "Entrar" })).toBeVisible({ timeout: 75_000 });
  expect(problems).toEqual([]);
});

test("a mesma psicóloga troca de clínica e o menu muda junto", async ({ page }) => {
  const problems = await open(page);
  await enter(page, "psicologia");
  await page.locator("details > summary").first().click();
  await page.getByRole("button", { name: /Espaço Escuta/ }).click();
  await expect(page.locator("details > summary").first()).toContainText("Espaço Escuta");
  await go(page, "patients");
  await expect(page.getByRole("heading", { level: 1, name: "Pacientes" })).toBeVisible();
  await expect(page.locator("a[href*='/medications']")).toHaveCount(0);
  expect(problems).toEqual([]);
});

test("o mesmo visitante pede como paciente e aprova como recepção", async ({ page }) => {
  const problems = await open(page);
  await page.getByRole("link", { name: "Ver como paciente" }).click();
  await page.getByRole("button", { name: "Preencher com a conta fictícia" }).click();
  await page.getByRole("button", { name: "Entrar", exact: true }).click();
  await page.getByRole("button", { name: "Li e quero continuar" }).click();
  await page.getByRole("link", { name: "Pedir um horário" }).click();
  await page.getByRole("group", { name: "O que você precisa?" }).getByRole("radio").first().check();
  await page.locator(".slot-chip").first().click();
  await page.getByRole("button", { name: "Enviar pedido" }).click();
  await expect(page.getByRole("heading", { name: "Pedido enviado" })).toBeVisible();

  await page.getByRole("link", { name: "Ver como equipe" }).click();
  await enter(page, "recepcao", /^Agenda/);
  await go(page, "schedule?tab=requested");
  const waiting = page.getByRole("button", { name: /Responder/ });
  await expect(waiting.first()).toBeVisible();
  const before = await waiting.count();
  await waiting.first().click();
  await page.getByRole("dialog").getByRole("button", { name: "Aprovar pedido" }).click();
  await expect(waiting).toHaveCount(before - 1);
  await page.keyboard.press("Escape");

  // O endereço da tela da equipe abre o portal nesta aba, com a entrada do paciente ainda válida.
  await go(page, "patient-portal");
  await page.getByRole("main").getByRole("link", { name: /#\/portal\/demo$/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Horários" })).toBeVisible();
  await expect(page.getByText("Marcado").first()).toBeAttached();
  expect(problems).toEqual([]);
});

test("a recepção cobra um atendimento e uma clínica assina com pagamento simulado", async ({ page }) => {
  const problems = await open(page);
  await enter(page, "recepcao", /^Agenda/);
  await go(page, "finance");
  await page.getByRole("checkbox", { name: /Ana Exemplo/ }).check();
  await page.getByRole("button", { name: "Criar cobrança" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Registrar recebimento" }).click();
  await expect(page.getByRole("dialog").getByText("Quitada")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.locator("details > summary").first().click();
  await page.getByRole("button", { name: "Encerrar sessão" }).click();

  await page.getByLabel(/e-mail/i).fill("admin.escuta@prescripta.local");
  await page.getByLabel(/senha/i).fill("AdminEscuta@12345");
  await page.getByRole("button", { name: "Entrar", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: /^Olá,/ })).toBeVisible();
  await go(page, "organization");
  await page.getByRole("button", { name: /^Assinar: Clínica/ }).click();
  await page.getByRole("button", { name: "Simular pagamento aprovado" }).click();
  await expect(page.getByText("Período de teste", { exact: true })).toBeVisible();
  await go(page, "stock");
  await expect(page.getByRole("heading", { level: 1, name: "Estoque de insumos" })).toBeVisible();
  expect(problems).toEqual([]);
});

test("o site abre a demonstração em inglês", async ({ page }) => {
  await page.goto("./?lang=en-US");
  await expect(page.getByRole("heading", { name: "Preparing the demo" })).toBeVisible();
  await expect(page).toHaveURL(/\/demo\/$/);
  // Os dados fictícios também nascem no idioma escolhido.
  await page.getByRole("button", { name: /psicologia@/ }).click();
  await expect(page.locator("header details > summary").first()).toContainText("Demo Clinic");
  await page.locator("header details > summary").first().click();
  await expect(page.getByRole("button", { name: /Listening Space/ })).toBeVisible();
});

test("falha no download mostra o que fazer", async ({ page }) => {
  await page.route("**/server.zip*", (route) => route.abort());
  await page.goto("./");
  await expect(page.getByRole("heading", { name: "A demonstração não abriu neste navegador" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Tentar de novo" })).toBeVisible();
});

for (const tour of TOURS) {
  test(`roteiro ${tour.id}: cada passo abre a tela e mostra o ponto que o texto cita`, async ({ page }) => {
    const problems = await open(page);
    await page.getByRole("button", { name: "Roteiros" }).click();
    await page.getByRole("button", { name: tour.title["pt-BR"] }).click();
    for (const [index, step] of tour.steps.entries()) {
      const panel = page.getByRole("region", { name: tour.title["pt-BR"] });
      await expect(panel.getByText(step.text["pt-BR"])).toBeVisible();
      const spot = page.locator("[data-tour-spot]");
      await expect(spot).toBeInViewport({ ratio: 1 });
      // Nada pode cobrir o ponto: nem o roteiro, nem o cabeçalho, nem a barra do celular.
      await expect.poll(() => spot.evaluate((item) => {
        const { left, top, width, height } = item.getBoundingClientRect();
        const above = document.elementFromPoint(left + Math.min(width, 120) / 2, top + height / 2);
        return Boolean(above && (item.contains(above) || above.contains(item)));
      })).toBe(true);
      await expect(page.getByRole("heading", { name: "Acesso negado" })).toHaveCount(0);
      expect(new URL(page.url()).hash).toBe(`#${step.route}`);
      await panel.getByRole("button", { name: index + 1 < tour.steps.length ? "Próximo" : "Concluir" }).click();
    }
    await expect(page.locator("[data-tour-spot]")).toHaveCount(0);
    expect(problems).toEqual([]);
  });
}

test("quem termina um roteiro e escolhe outro não cai em acesso negado, e o teclado fica no roteiro", async ({ page }) => {
  await open(page);
  for (const tour of TOURS) {
    await page.getByRole("button", { name: "Roteiros" }).click();
    await page.getByRole("button", { name: tour.title["pt-BR"] }).click();
    const panel = page.getByRole("region", { name: tour.title["pt-BR"] });
    await expect(panel.getByText(tour.steps[0].text["pt-BR"])).toBeVisible();
    await expect(page.locator("[data-tour-spot]")).toBeVisible();
    expect(new URL(page.url()).hash).toBe(`#${tour.steps[0].route}`);
    await expect(page.getByRole("heading", { name: "Acesso negado" })).toHaveCount(0);
    if (tour.steps.length > 1) await panel.getByRole("button", { name: "Próximo" }).click();
    await expect(page.locator("[data-tour-spot]")).toBeVisible();
    await expect(panel).toBeFocused();
    await panel.getByRole("button", { name: "Fechar roteiro" }).click();
  }
});

test("seguir o roteiro da médica ao pé da letra termina em bloqueio", async ({ page }) => {
  await open(page);
  await enter(page, "medico");
  await go(page, "prescription-check");
  await page.locator('[name="patient_id"]').selectOption({ index: 1 });
  await page.locator('[name="medication_id"]').selectOption({ label: "Novalgina Demo (dipirona)" });
  await page.locator('[name="amount"]').fill("500");
  await page.locator('[name="frequency_per_day"]').fill("3");
  await page.locator('[name="route"]').selectOption("oral");
  await page.getByRole("button", { name: "Executar checagem" }).click();
  await expect(page.getByRole("heading", { name: "Prescrição bloqueada" })).toBeVisible();
});
