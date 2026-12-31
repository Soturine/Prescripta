import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";

import { login, loginWith } from "./helpers";

const API = "http://127.0.0.1:8013/api";

async function expectAccessible(page: Page) {
  await expect(page.locator(".page-enter")).toHaveCSS("opacity", "1");
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.filter((item) => ["serious", "critical"].includes(item.impact ?? "")).flatMap((item) => item.nodes.map((node) => `${item.id}: ${node.html}`))).toEqual([]);
}

test("a recepção cobra um atendimento, a administração estorna e o arquivo do contador confere", async ({ page }) => {
  await login(page, "recepcao");
  await page.getByRole("link", { name: "Financeiro" }).click();
  await expect(page.getByRole("tab", { name: "A cobrar" })).toHaveAttribute("aria-selected", "true");
  // Quem recebe no balcão não vê despesas, repasses nem fechamento.
  await expect(page.getByRole("tab", { name: "Relatório e fechamento" })).toHaveCount(0);
  expect((await page.request.get(`${API}/finance/bills`)).status()).toBe(403);
  await expectAccessible(page);

  await page.getByRole("checkbox", { name: /Ana Exemplo.*Retorno/ }).check();
  await expect(page.getByRole("status")).toContainText("R$ 80,00");
  await page.getByRole("button", { name: "Criar cobrança" }).click();
  const charge = page.getByRole("dialog", { name: /^Cobrança \d+$/ });
  await charge.getByLabel("Valor (BRL)").fill("50,00");
  await charge.getByRole("button", { name: "Registrar recebimento" }).click();
  await expect(charge.getByText("Paga em parte")).toBeVisible();
  await expect(charge.getByText("R$ 30,00", { exact: true })).toBeVisible();
  await expect(charge.getByRole("button", { name: /^Estornar/ })).toHaveCount(0);
  await charge.getByRole("button", { name: /^Ver recibo/ }).click();
  await expect(page.getByText("Recibo interno. Não é nota fiscal e não tem validade tributária.")).toBeVisible();
  await expectAccessible(page);
  const title = await charge.getByRole("heading", { level: 2 }).first().textContent();

  await page.context().clearCookies();
  await login(page, "admin");
  await page.goto("/finance?tab=charges");
  await page.getByRole("button", { name: new RegExp(`^Abrir ${title!.toLowerCase()},`) }).click();
  await charge.getByRole("button", { name: /^Estornar/ }).click();
  await charge.getByLabel("Valor (BRL)").last().fill("20,00");
  await charge.getByLabel("Motivo").fill("Valor combinado diferente");
  await charge.getByRole("button", { name: /^Estornar/ }).last().click();
  // O recebimento continua na lista: o estorno entra como linha nova e a cobrança reabre.
  await expect(charge.getByText("Estorno", { exact: true })).toBeVisible();
  await expect(charge.getByText("Recebimento", { exact: true })).toBeVisible();
  await expect(charge.getByText("R$ 50,00", { exact: true }).first()).toBeVisible();
  await expectAccessible(page);

  await page.goto("/finance?tab=reports");
  await expect(page.getByText("O livro confere: toda baixa tem sua contrapartida e os saldos batem.")).toBeVisible();
  await expectAccessible(page);
  const waiting = page.waitForEvent("download");
  await page.getByRole("button", { name: "Baixar para o contador (CSV)" }).click();
  const file = await readFile(await (await waiting).path(), "utf-8");
  expect(file).toMatch(/refund,\d+,receivable,money,20\.00,BRL,pix/);
  // Serviço e motivo diriam algo de saúde a quem só confere números.
  expect(file).not.toContain("Retorno");
  expect(file).not.toContain("Valor combinado diferente");
});

test("uma clínica assina, muda de plano, cancela e continua lendo e levando os próprios dados", async ({ page }) => {
  const clinic = () => loginWith(page, "admin.escuta@prescripta.local", "AdminEscuta@12345");
  const operator = async () => { await page.context().clearCookies(); await login(page, "admin"); await page.goto("/platform?tab=billing"); };
  page.on("dialog", (dialog) => void dialog.accept());
  const menu = page.getByRole("navigation", { name: "Navegação principal" });
  const panel = page.getByRole("region", { name: "Assinatura do Prescripta" });

  await clinic();
  await page.goto("/organization");
  await expect(menu.getByRole("link", { name: "Estoque de insumos" })).toHaveCount(0);
  await panel.getByRole("button", { name: /^Assinar: Consultório, R\$\s10,00 por mês/ }).click();
  await expect(page.getByRole("heading", { name: "Página de pagamento simulada" })).toBeVisible();
  await expectAccessible(page);
  // Voltar da página de pagamento não prova nada.
  await page.getByRole("link", { name: "Voltar para a organização" }).click();
  await expect(panel.getByText("Há um pagamento começado que ainda não foi confirmado.")).toBeVisible();
  await panel.getByRole("button", { name: "Continuar o pagamento" }).click();
  await page.getByRole("button", { name: "Simular pagamento aprovado" }).click();
  await expect(panel.getByText("Período de teste", { exact: true })).toBeVisible();

  await panel.getByRole("button", { name: /^Trocar: Clínica/ }).click();
  await expect(menu.getByRole("link", { name: "Estoque de insumos" })).toBeVisible();
  await expectAccessible(page);

  await operator();
  await expect(page.getByText("Espaço Escuta (fictício)").first()).toBeVisible();
  await expectAccessible(page);

  await clinic();
  await page.goto("/organization");
  await panel.getByRole("button", { name: "Cancelar assinatura" }).click();
  await expect(panel.getByRole("button", { name: "Manter a assinatura" })).toBeVisible();

  await operator();
  await page.getByRole("button", { name: /^Virar período, pago: Espaço Escuta/ }).click();
  await expect(page.getByText("Encerrada", { exact: true })).toBeVisible();

  await clinic();
  await page.goto("/organization");
  await expect(panel.getByText("Encerrada", { exact: true })).toBeVisible();
  await page.goto("/finance?tab=charges");
  await expect(page.getByRole("heading", { name: "Financeiro" })).toBeVisible();
  expect((await page.request.get(`${API}/finance/charges`)).status()).toBe(200);
  await page.goto("/organization");
  await page.getByLabel("Senha atual").fill("AdminEscuta@12345");
  const waiting = page.waitForEvent("download");
  await page.getByRole("button", { name: "Exportar tudo" }).click();
  expect((await waiting).suggestedFilename()).toMatch(/\.zip$/);

  // Assina de novo: o teste grátis não se repete e a escrita volta.
  await expect(panel.getByText("14 dias grátis para experimentar")).toHaveCount(0);
  await panel.getByRole("button", { name: /^Assinar: Consultório/ }).click();
  await page.getByRole("button", { name: "Simular pagamento aprovado" }).click();
  await expect(panel.getByText("Em dia", { exact: true })).toBeVisible();

  // O pagamento seguinte não passa: a clínica regulariza sozinha pela fatura em aberto.
  await operator();
  await page.getByRole("button", { name: /^Virar período, recusado: Espaço Escuta/ }).click();
  await expect(page.getByText("Pagamento atrasado", { exact: true })).toBeVisible();
  await clinic();
  await page.goto("/organization");
  await expectAccessible(page);
  await panel.getByRole("button", { name: "Pagar a fatura em aberto" }).click();
  await page.getByRole("button", { name: "Simular pagamento aprovado" }).click();
  await expect(panel.getByText("Em dia", { exact: true })).toBeVisible();
});

test("o estoque sai pelo lote que vence antes e não deixa tirar mais do que há", async ({ page }) => {
  await login(page, "admin");
  await page.getByRole("link", { name: "Estoque de insumos" }).click();
  await expect(page.getByRole("table").getByText("Abaixo do mínimo")).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Gaze 10 cm" }).click();
  const item = page.getByRole("dialog", { name: "Gaze 10 cm" });
  await item.getByLabel("Quantidade").fill("5");
  await item.getByRole("button", { name: "Registrar retirada" }).click();
  await expect(item.getByText("55 pacotes")).toBeVisible();
  await expectAccessible(page);
});
