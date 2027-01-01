import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { allowConsoleMessage, login } from "./helpers";

test("the other record system authorizes and the data waits for review @responsive", async ({ page }) => {
  await login(page, "farmaceutico");
  await page.goto("/clinical-imports");
  await page.getByRole("link", { name: "Buscar em outro prontuário" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Buscar em outro prontuário" })).toBeVisible();
  await page.getByLabel("Finalidade").fill("Teste com dados fictícios");
  await page.getByLabel("Autorizado por").fill("Eva Fictícia");
  await page.getByRole("checkbox").check();
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations).toEqual([]);
  await page.getByRole("button", { name: "Ir ao outro prontuário" }).click();

  await expect(page.getByRole("heading", { name: "Prontuário de teste" })).toBeVisible();
  await page.getByRole("button", { name: "Autorizar" }).click();

  await expect(page).toHaveURL(/\/clinical-imports$/);
  await expect(page.getByText("127.0.0.1:8014").first()).toBeVisible();
  await expect(page.getByLabel("Motivo da recusa").first()).toBeVisible();
  const review = await new AxeBuilder({ page }).analyze();
  expect(review.violations).toEqual([]);
  await page.goBack();
  expect(page.url()).not.toContain("code=");
});

test("a administração liga os avisos de uma conexão e traz modelos prontos, sem código", async ({ page }) => {
  test.setTimeout(90_000);
  allowConsoleMessage(page, /status of 4\d\d/);
  const system = `Prontuário ${Date.now()}`;
  await login(page, "farmaceutico");
  await page.goto("/account/security");
  await page.getByRole("button", { name: "Pedir conexão" }).click();
  await page.getByLabel("Nome do outro sistema").fill(system);
  await page.getByLabel("Para que serve").fill("Teste com dados fictícios");
  for (const scope of await page.getByRole("group", { name: "O sistema poderá" }).getByRole("checkbox").all()) await scope.check();
  await page.getByRole("button", { name: "Enviar pedido" }).click();
  await expect(page.getByText("Código de acesso")).toBeVisible();
  await page.context().clearCookies();

  await login(page, "admin");
  await page.goto("/organization");
  const connection = page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: system }) });
  await connection.getByRole("button", { name: `Aprovar ${system}` }).click();
  await connection.getByRole("button", { name: `Enviar avisos a ${system}` }).click();
  await connection.getByLabel("Endereço que recebe os avisos").fill("https://outro.exemplo.org/avisos");
  await connection.getByRole("button", { name: "Salvar avisos" }).click();
  await expect(connection.getByRole("alert")).toContainText("não foi liberado");
  await connection.getByLabel("Endereço que recebe os avisos").fill("https://ehr.exemplo.org/avisos");
  await connection.getByRole("button", { name: "Salvar avisos" }).click();
  await expect(connection.getByText(/^whsec_/).or(connection.getByLabel("Segredo da assinatura"))).toBeVisible();
  await connection.getByRole("button", { name: `Enviar teste para ${system}` }).click();
  await expect(connection.getByRole("list").last().getByRole("listitem")).toHaveCount(1);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);

  await page.goto("/record-templates");
  await page.getByLabel("Arquivo do pacote").setInputFiles("../examples/packs/nutrition-first-visit.json");
  await expect(page.getByRole("heading", { name: "Nutrição: primeira consulta e retorno" })).toBeVisible();
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await page.getByRole("button", { name: "Adicionar como rascunho" }).click();
  await expect(page.getByText("Modelos adicionados.", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Adicionar como rascunho" }).waitFor({ state: "detached" });
});
