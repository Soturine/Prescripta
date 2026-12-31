import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { login } from "./helpers";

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
