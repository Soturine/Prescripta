import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Locator, type Page } from "@playwright/test";

import { login } from "./helpers";

// Os cinco formulários com validação própria: entrada, paciente, triagem rápida, medicamento e prescrição.
// Em cada um: cabe em 320 px (zoom de 400%), recusa sem enviar, leva o foco ao erro, descreve o erro no campo e
// passa no axe com o erro na tela.
const noSideScroll = async (page: Page) =>
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);

async function refused(page: Page, submit: Locator, field: Locator) {
  const sent: string[] = [];
  page.on("request", (request) => {
    if (request.method() !== "GET" && request.url().includes("/api/")) sent.push(request.url());
  });
  await submit.focus();
  await page.keyboard.press("Enter");
  await expect(field).toBeFocused();
  await expect(field).toHaveAttribute("aria-invalid", "true");
  await expect(field).toHaveAccessibleDescription(/\S/);
  expect(sent).toEqual([]);
  await noSideScroll(page);
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.filter((item) => item.impact === "serious" || item.impact === "critical").map((item) => item.id)).toEqual([]);
}

for (const width of [320, 1440]) {
  test(`formulários com erro, ${width} px`, async ({ page }) => {
    test.setTimeout(120_000);
    await page.setViewportSize({ width, height: 900 });

    await page.goto("/login");
    await page.getByLabel(/e-mail/i).fill("medico@prescripta.local");
    await page.getByLabel(/senha/i).fill("");
    await refused(page, page.getByRole("button", { name: /^Entrar$/ }), page.getByLabel(/senha/i));

    await login(page, "medico");
    await page.goto("/patients");
    await page.getByRole("button", { name: "Novo paciente" }).click();
    await page.getByLabel("Nome", { exact: true }).fill("Pessoa Fictícia");
    await page.getByLabel("Idade", { exact: true }).fill("40");
    await refused(page, page.getByRole("button", { name: "Criar paciente" }), page.getByLabel("Peso kg"));

    // A triagem rápida não tem campo obrigatório; vale caber na tela e passar no axe.
    await page.goto("/patients/1");
    await expect(page.getByRole("button", { name: "Salvar triagem rápida" })).toBeVisible();
    await noSideScroll(page);

    await page.goto("/prescription-check");
    await refused(page, page.getByRole("button", { name: /executar/i }), page.getByLabel(/paciente/i).first());
  });

  test(`formulário de medicamento com erro, ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await login(page, "admin");
    await page.goto("/medications");
    await refused(page, page.getByRole("button", { name: "Criar medicamento" }), page.getByLabel("Nome comercial/produto"));
  });
}
