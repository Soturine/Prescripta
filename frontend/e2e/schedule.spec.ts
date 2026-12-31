import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { login } from "./helpers";

const ZONE = "America/Sao_Paulo";

function localNow(offsetMinutes: number) {
  const text = new Date(Date.now() + offsetMinutes * 60_000).toLocaleString("sv-SE", { timeZone: ZONE });
  return { day: text.slice(0, 10), time: text.slice(11, 16) };
}

test("recepção marca, registra chegada, e o prontuário só abre durante o atendimento", async ({ page }) => {
  const now = localNow(0);
  const start = localNow(3);
  test.skip(start.day !== now.day, "a jornada precisa caber no mesmo dia local");

  await login(page, "recepcao");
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
  // Perto da meia-noite, os horários do seed também podem cair neste dia.
  const booked = page.locator(".appointment-block").filter({ hasText: name }).filter({ hasText: start.time });

  await booked.click();
  const detail = page.getByRole("dialog", { name });
  await detail.getByRole("button", { name: "Registrar chegada" }).click();
  await expect(detail.getByText("Chegou", { exact: true })).toBeVisible();
  await expect(detail.getByRole("button", { name: "Iniciar atendimento" })).toHaveCount(0);

  await page.context().clearCookies();
  await login(page, "medico");
  await page.goto("/schedule");
  await booked.click();
  await detail.getByRole("button", { name: "Iniciar atendimento" }).click();
  await expect(detail.getByRole("link", { name: "Abrir prontuário" })).toBeVisible();
  await detail.getByLabel(/Retorno em quantos dias/).fill("30");
  await detail.getByRole("button", { name: "Encerrar atendimento" }).click();
  await expect(detail.getByText("Atendido", { exact: true })).toBeVisible();
  await expect(detail.getByText("30 dias")).toBeVisible();
});

test("recepção marca uma série, vê o que não cabe e encerra o que falta", async ({ page }) => {
  await login(page, "recepcao");
  // Segundas-feiras distantes, livres no seed. Cada unidade atende de segunda a sexta.
  const monday = (weeks: number) => {
    const day = new Date(`${localNow(0).day}T12:00:00Z`);
    day.setUTCDate(day.getUTCDate() + ((8 - day.getUTCDay()) % 7) + 7 * weeks);
    return day.toISOString().slice(0, 10);
  };
  const booking = page.getByRole("dialog", { name: "Marcar horário" });
  const start = async (patient: string, from: string, count: number) => {
    await page.getByRole("button", { name: "Marcar horário" }).click();
    await booking.getByRole("searchbox", { name: "Paciente" }).fill(patient);
    await booking.locator("li").getByRole("button").first().click();
    await booking.getByLabel("Serviço").selectOption({ index: 1 });
    await booking.getByLabel("Profissional").selectOption({ label: "Médico geral demo" });
    await booking.getByLabel("A partir de").fill(from);
    await booking.locator(".slot-chip").filter({ hasText: "08:00" }).first().click();
    await booking.getByLabel("Repetir").selectOption({ label: "Toda semana" });
    await booking.getByLabel("Quantidade de datas").fill(String(count));
  };

  await start("Ana Exemplo", monday(6), 3);
  await booking.getByRole("button", { name: "Marcar 3 horários" }).click();
  await expect(page.getByText(/^3 horários marcados:/)).toBeVisible();

  // A segunda série começa uma semana antes e encontra a primeira no caminho.
  await start("Carlos", monday(5), 2);
  await expect(booking.getByText("O profissional já está ocupado neste horário. Escolha outro.")).toBeVisible();
  await expect(booking.getByRole("button", { name: "Marcar horário" })).toBeDisabled();
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  if (process.env.SERIES_SHOTS) {
    await booking.getByLabel("Quantidade de datas").scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${process.env.SERIES_SHOTS}/series.png` });
  }
  await booking.getByRole("checkbox", { name: /^Pular / }).last().check();
  await booking.getByRole("button", { name: "Marcar 1 horário" }).click();
  await expect(page.getByText(/^Horário marcado:|^1 horário marcado:/)).toBeVisible();

  await page.getByLabel("Ir para a data").fill(monday(6));
  await page.locator(".appointment-block").first().click();
  const detail = page.getByRole("dialog");
  await expect(detail.getByText(/Data 1 de 3, toda semana/)).toBeVisible();
  await detail.getByRole("button", { name: "Cancelar horário" }).click();
  await detail.getByLabel("Esta e as próximas").check();
  await detail.getByLabel(/Motivo administrativo/).selectOption({ index: 1 });
  if (process.env.SERIES_SHOTS) await page.screenshot({ path: `${process.env.SERIES_SHOTS}/cancel.png` });
  await detail.getByRole("button", { name: "Cancelar horário" }).click();
  await expect(page.getByText("3 datas canceladas.")).toBeVisible();
});

test("recepção não alcança telas clínicas pelo endereço", async ({ page }) => {
  await login(page, "recepcao");
  for (const path of ["/patients", "/patients/1", "/reports", "/users"]) {
    await page.goto(path);
    await expect(page).toHaveURL(/access-denied/);
  }
});

test("agenda sem violações de acessibilidade nem rolagem lateral @responsive", async ({ page }) => {
  await login(page, "recepcao");
  for (const view of ["Semana", "Lista", "Dia"]) {
    await page.getByText(view, { exact: true }).click();
    await expect(page.getByRole("radio", { name: view })).toBeChecked();
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  }
});

test("agenda responde ao teclado", async ({ page }) => {
  await login(page, "recepcao");
  await page.getByRole("radio", { name: "Dia" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("radio", { name: "Semana" })).toBeChecked();
  const entry = page.locator(".appointment-block, .agenda-row").first();
  // A semana ainda pode estar carregando: contar agora trocaria de semana no meio da resposta.
  const thisWeek = await entry.waitFor({ timeout: 3_000 }).then(() => true, () => false);
  if (!thisWeek) await page.getByRole("button", { name: "Próxima semana" }).press("Enter");
  await entry.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
});
