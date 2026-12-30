import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { credentials, login } from "./helpers";

const ZONE = "America/Sao_Paulo";

async function loginReception(page: Page) {
  await page.goto("/login");
  await page.getByLabel(/e-mail/i).fill(credentials.recepcao[0]);
  await page.getByLabel(/senha/i).fill(credentials.recepcao[1]);
  await page.getByRole("button", { name: /^Entrar$/ }).click();
  // Recepção não tem painel clínico: a agenda é a página inicial.
  await expect(page.getByRole("heading", { level: 1, name: "Agenda" })).toBeVisible();
}

function localNow(offsetMinutes: number) {
  const text = new Date(Date.now() + offsetMinutes * 60_000).toLocaleString("sv-SE", { timeZone: ZONE });
  return { day: text.slice(0, 10), time: text.slice(11, 16) };
}

test("recepção marca, registra chegada, e o prontuário só abre durante o atendimento", async ({ page }) => {
  const now = localNow(0);
  const start = localNow(3);
  test.skip(start.day !== now.day, "a jornada precisa caber no mesmo dia local");

  await loginReception(page);
  await page.getByRole("button", { name: "Marcar horário" }).click();
  const booking = page.getByRole("dialog", { name: "Marcar horário" });
  await booking.getByRole("searchbox", { name: "Paciente" }).fill("ana");
  const patient = booking.locator("li").getByRole("button").first();
  const name = (await patient.locator("strong").textContent()) ?? "";
  await patient.click();
  await booking.getByLabel("Serviço").selectOption({ index: 1 });
  await booking.getByLabel(/Encaixe fora/).check();
  await booking.getByLabel("Dia", { exact: true }).fill(start.day);
  await booking.getByLabel("Hora", { exact: true }).fill(start.time);
  await booking.getByLabel("Profissional").last().selectOption({ label: "Médico geral demo" });
  await booking.getByRole("button", { name: "Marcar horário" }).click();
  await expect(page.getByText(/^Horário marcado:/)).toBeVisible();

  await page.getByRole("button", { name: new RegExp(name) }).click();
  const detail = page.getByRole("dialog", { name });
  await detail.getByRole("button", { name: "Registrar chegada" }).click();
  await expect(detail.getByText("Chegou", { exact: true })).toBeVisible();
  await expect(detail.getByRole("button", { name: "Iniciar atendimento" })).toHaveCount(0);

  await page.context().clearCookies();
  await login(page, "medico");
  await page.goto("/schedule");
  await page.getByRole("button", { name: new RegExp(name) }).click();
  await detail.getByRole("button", { name: "Iniciar atendimento" }).click();
  await expect(detail.getByRole("link", { name: "Abrir prontuário" })).toBeVisible();
  await detail.getByLabel(/Retorno em quantos dias/).fill("30");
  await detail.getByRole("button", { name: "Encerrar atendimento" }).click();
  await expect(detail.getByText("Atendido", { exact: true })).toBeVisible();
  await expect(detail.getByText("30 dias")).toBeVisible();
});

test("recepção não alcança telas clínicas pelo endereço", async ({ page }) => {
  await loginReception(page);
  for (const path of ["/patients", "/patients/1", "/reports", "/users"]) {
    await page.goto(path);
    await expect(page).toHaveURL(/access-denied/);
  }
});

test("agenda sem violações de acessibilidade nem rolagem lateral @responsive", async ({ page }) => {
  await loginReception(page);
  for (const view of ["Semana", "Lista", "Dia"]) {
    await page.getByText(view, { exact: true }).click();
    await expect(page.getByRole("radio", { name: view })).toBeChecked();
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  }
});

test("agenda responde ao teclado", async ({ page }) => {
  await loginReception(page);
  await page.getByRole("radio", { name: "Dia" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("radio", { name: "Semana" })).toBeChecked();
  const entry = page.locator(".appointment-block, .agenda-row").first();
  if (!(await entry.count())) await page.getByRole("button", { name: "Próxima semana" }).press("Enter");
  await entry.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
});
