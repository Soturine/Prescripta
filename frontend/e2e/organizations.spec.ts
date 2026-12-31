import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { allowConsoleMessage, login, loginWith } from "./helpers";

async function expectAccessible(page: Page) {
  await expect(page.locator(".page-enter")).toHaveCSS("opacity", "1");
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.filter((item) => ["serious", "critical"].includes(item.impact ?? "")).map((item) => item.id)).toEqual([]);
}

/** Pede à API com a sessão da página, sem passar pela tela. */
const status = async (page: Page, path: string) =>
  (await page.request.get(`http://127.0.0.1:8013/api${path}`)).status();

const menu = (page: Page) => page.locator("details > summary").first();

test("quem opera cria uma clínica, a administração entra pelo convite e só vê a própria", async ({ page }) => {
  const id = `clinica-${Date.now()}`;
  await login(page, "admin");
  await page.goto("/platform");
  await expect(page.getByRole("heading", { name: "Espaço Escuta (fictício)" })).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Nova organização" }).click();
  const dialog = page.getByRole("dialog", { name: "Nova organização" });
  await dialog.getByLabel("Nome da organização").fill("Clínica Nova");
  await dialog.getByLabel("Identificador").fill(id);
  await dialog.getByLabel("Área de atuação").selectOption("physiotherapy");
  await dialog.getByLabel("Plano").selectOption("practice");
  await dialog.getByLabel("Nome de quem administra").fill("Pessoa Fictícia");
  await dialog.getByLabel("E-mail de quem administra").fill(`${id}@prescripta.local`);
  await dialog.getByRole("button", { name: "Criar organização" }).click();
  const invitation = await dialog.getByLabel(/^Convite de/).inputValue();

  await page.context().clearCookies();
  await page.goto(invitation);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Entrar em Clínica Nova" })).toBeVisible();
  await page.getByLabel("Senha").fill("Pessoa@12345");
  await page.getByRole("button", { name: "Aceitar e entrar" }).click();
  await expect(page.getByRole("heading", { name: /^Olá,/ })).toBeVisible();

  const navigation = page.getByRole("navigation", { name: "Navegação principal" });
  await expect(navigation.getByRole("link", { name: "Organização" })).toBeVisible();
  await expect(navigation.getByRole("link", { name: "Medicamentos" })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: "Plataforma" })).toHaveCount(0);
  await navigation.getByRole("link", { name: "Organização" }).click();
  await expect(page.getByText("1 de 5")).toBeVisible();
  await expectAccessible(page);
  await page.goto("/platform");
  await expect(page).toHaveURL(/access-denied/);
  expect(await status(page, "/platform/organizations")).toBe(403);
  expect(await status(page, "/medications")).toBe(403);

  // O mesmo endereço não funciona de novo.
  allowConsoleMessage(page, /status of 404/);
  await page.goto(invitation);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Convite indisponível" })).toBeVisible();
});

test("a mesma psicóloga troca de clínica e não leva os pacientes de uma para a outra", async ({ page }) => {
  await login(page, "psicologo");
  await page.goto("/patients");
  const first = page.locator("a[href^='/patients/']").first();
  await expect(first).toBeVisible();
  const patient = await first.getAttribute("href");
  expect(await status(page, patient!)).toBe(200);

  await menu(page).click();
  await page.getByRole("button", { name: /Espaço Escuta/ }).click();
  await expect(menu(page)).toContainText("Espaço Escuta");
  await expect(page.getByRole("link", { name: "Medicamentos" })).toHaveCount(0);
  await page.goto("/patients");
  await expect(page.getByRole("heading", { level: 1, name: "Pacientes" })).toBeVisible();
  await expect(page.locator("a[href^='/patients/']")).toHaveCount(0);
  expect(await status(page, patient!)).toBe(404);
  await page.goto("/medications");
  await expect(page).toHaveURL(/access-denied/);

  await menu(page).click();
  await page.getByRole("button", { name: /Clínica Demonstração/ }).click();
  await expect(menu(page)).toContainText("Clínica Demonstração");
  expect(await status(page, patient!)).toBe(200);
});

test("administração convida e a organização inteira cabe em tela estreita", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 });
  await loginWith(page, "admin.escuta@prescripta.local", "AdminEscuta@12345");
  for (const path of ["/organization", "/users"]) {
    await page.goto(path);
    await expect(page.locator("#page-title")).toBeVisible();
    await expect(page.getByRole("status").filter({ hasText: "Carregando" })).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
    await expectAccessible(page);
  }
  await page.getByRole("button", { name: "Convidar pessoa" }).click();
  const dialog = page.getByRole("dialog", { name: "Convidar pessoa" });
  await dialog.getByLabel("Nome").fill("Recepção Fictícia");
  await dialog.getByLabel(/e-mail/i).fill("recepcao.escuta@prescripta.local");
  await dialog.getByLabel("Papel").selectOption("recepcao");
  await dialog.getByRole("button", { name: "Criar convite" }).click();
  await expect(dialog.getByLabel(/^Convite de/)).toHaveValue(/\/invite#/);
  await dialog.getByRole("button", { name: "Já enviei o convite" }).click();
  await page.getByRole("button", { name: "Cancelar convite de Recepção Fictícia" }).click();
  await expect(page.getByText("Nenhum convite aguardando resposta.")).toBeVisible();
});
