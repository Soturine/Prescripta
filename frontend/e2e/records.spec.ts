import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { allowConsoleMessage, login } from "./helpers";

async function expectAccessible(page: Page) {
  await expect(page.locator(".page-enter")).toHaveCSS("opacity", "1");
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.filter((item) => ["serious", "critical"].includes(item.impact ?? "")).map((item) => item.id)).toEqual([]);
}

async function shot(page: Page, name: string) {
  if (process.env.RECORD_SHOTS) await page.screenshot({ path: `${process.env.RECORD_SHOTS}/${name}.png`, fullPage: true });
}

const api = async (page: Page, path: string) => page.request.get(`http://127.0.0.1:8013/api${path}`);

async function startRecord(page: Page, template: string) {
  await page.goto("/patients");
  await page.locator("a[href^='/patients/']").first().click();
  await page.getByRole("link", { name: "Registros de atendimento" }).click();
  await page.getByLabel("Modelo").selectOption({ label: template });
  await page.getByRole("button", { name: "Começar registro" }).click();
  await expect(page.getByRole("heading", { level: 1, name: template })).toBeVisible();
}

test("fisioterapia escreve, assina e acrescenta; a medicina lê e não altera", async ({ page }) => {
  page.on("dialog", (dialog) => void dialog.accept());
  await login(page, "fisioterapia");
  await startRecord(page, "Evolução de fisioterapia");
  await expectAccessible(page);
  await shot(page, "rascunho");
  await expect(page.getByLabel(/^Intensidade/)).toHaveCount(0);
  await page.getByRole("group", { name: /dor/i }).getByLabel("Sim").check();
  await expect(page.getByLabel(/^Intensidade/)).toBeVisible();

  allowConsoleMessage(page, /status of 422/);
  await page.getByRole("button", { name: "Assinar registro" }).click();
  await expect(page.getByText("Falta responder alguns campos")).toBeVisible();
  await shot(page, "recusa");
  for (const box of await page.locator("form textarea").all()) await box.fill("Texto fictício do teste.");
  await page.getByLabel(/^Intensidade/).fill("4");
  await page.getByRole("button", { name: "Assinar registro" }).click();
  await expect(page.getByText("Assinado", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Salvar rascunho" })).toHaveCount(0);

  await page.getByText("Acrescentar ou corrigir").click();
  await page.getByLabel("Texto", { exact: true }).fill("Adendo fictício.");
  await page.getByRole("button", { name: "Registrar", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Acréscimos e correções" })).toBeVisible();
  await expectAccessible(page);
  await shot(page, "assinado");
  const address = new URL(page.url()).pathname;

  await page.context().clearCookies();
  await login(page, "medico");
  await page.goto(address);
  await expect(page.getByText("Adendo fictício.")).toBeVisible();
  await page.getByText("Acrescentar ou corrigir").click();
  await expect(page.getByLabel("Tipo").getByRole("option", { name: "Correção" })).toHaveCount(0);

  // O registro chega à linha do tempo sem cópia: o item aponta para ele.
  await page.goto("/patients");
  await page.locator("a[href^='/patients/']").first().click();
  const timeline = page.getByRole("list", { name: /do mais recente ao mais antigo/ });
  await expect(timeline.locator(`a[href='${address}']`)).toBeVisible();
  await expectAccessible(page);
  await shot(page, "linha-do-tempo");
});

test("o registro restrito da psicologia só existe para quem o escreveu", async ({ page }) => {
  await login(page, "psicologo");
  // A ficha pergunta pelo contexto psicológico, que esta pessoa ainda não tem.
  allowConsoleMessage(page, /status of 404/);
  await startRecord(page, "Registro documental restrito");
  await expect(page.getByText("Só você lê este registro")).toBeVisible();
  await expectAccessible(page);
  await shot(page, "restrito");
  await page.locator("form textarea").first().fill("Anotação fictícia reservada.");
  await page.getByRole("button", { name: "Salvar rascunho" }).click();
  await expect(page.getByText("Rascunho salvo")).toBeVisible();
  const id = page.url().split("/").pop();
  for (const role of ["medico", "admin", "recepcao"] as const) {
    await page.context().clearCookies();
    await login(page, role);
    expect([403, 404]).toContain((await api(page, `/records/${id}`)).status());
  }
});

test("a administração monta e publica um modelo sem código @responsive", async ({ page }, info) => {
  await login(page, "admin");
  await page.goto("/record-templates");
  await expect(page.getByRole("heading", { level: 1, name: "Modelos de registro" })).toBeVisible();
  await expectAccessible(page);
  await shot(page, `modelos-${info.project.name}`);
  const title = `Triagem ${Date.now()}`;
  await page.getByRole("button", { name: "Criar modelo" }).click();
  await page.getByLabel("Nome do modelo").fill(title);
  await page.locator("details > summary", { hasText: "Novo campo" }).click();
  await page.getByLabel("Pergunta", { exact: true }).fill("Usa óculos?");
  await page.getByLabel("Tipo de resposta").selectOption("yes_no");
  await page.getByLabel("Pergunta do novo campo").fill("Desde quando?");
  await page.getByRole("button", { name: "Adicionar campo" }).click();
  await page.locator("details > summary", { hasText: "Desde quando?" }).click();
  await page.getByLabel("Mostrar conforme a resposta de").last().selectOption({ label: "Usa óculos?" });
  await expectAccessible(page);
  await shot(page, `editor-${info.project.name}`);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole("button", { name: "Salvar rascunho" }).click();
  const row = page.getByRole("article").filter({ hasText: title });
  await row.getByRole("button", { name: "Publicar" }).click();
  await expect(row.getByText("Versão 1 em uso")).toBeVisible();
});

test("a recepção cadastra só o administrativo e não lê registros", async ({ page }) => {
  await login(page, "recepcao");
  await page.getByRole("button", { name: "Marcar horário" }).first().click();
  const name = `Pessoa Nova ${Date.now()}`;
  await page.getByRole("searchbox").fill(name);
  await page.getByText("Cadastrar paciente").click();
  await page.getByLabel("Data de nascimento").fill("1990-02-03");
  await expectAccessible(page);
  await shot(page, "recepcao");
  await page.getByRole("button", { name: "Cadastrar e escolher" }).click();
  await expect(page.getByRole("button", { name: "Trocar paciente" })).toBeVisible();
  expect((await api(page, "/records")).status()).toBe(403);
});

test("número com zero depois da vírgula é gravado como foi digitado", async ({ page }) => {
  page.on("dialog", (dialog) => void dialog.accept());
  await login(page, "fisioterapia");
  await startRecord(page, "Evolução de fisioterapia");
  await page.getByRole("group", { name: /dor/i }).getByLabel("Sim").check();
  const scale = page.getByLabel(/^Intensidade/);
  // Tecla por tecla: preencher de uma vez esconderia o defeito.
  await scale.pressSequentially("1.05");
  await expect(scale).toHaveValue("1.05");
  await page.locator("form textarea").first().fill("Texto fictício.");
  // Sair pelo menu salva antes.
  await page.getByRole("link", { name: "Meus registros" }).click();
  // Os assinados podem chegar antes, e um de outro teste seria aberto no lugar deste.
  await page.getByRole("region", { name: "Rascunhos" }).getByRole("link", { name: /Evolução de fisioterapia/ }).first().click();
  await expect(page.getByLabel(/^Intensidade/)).toHaveValue("1.05");
  await page.getByRole("button", { name: "Descartar" }).click();
});
