import AxeBuilder from "@axe-core/playwright";
import { devices, expect, test, type Page } from "@playwright/test";

import { allowConsoleMessage, login, type DemoRole } from "./helpers";

const ZONE = "America/Sao_Paulo";
const phone = { ...devices["Pixel 7"], locale: "pt-BR", colorScheme: "light", baseURL: "http://127.0.0.1:5177" } as const;
const overflow = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);

function localNow(offsetMinutes: number) {
  const text = new Date(Date.now() + offsetMinutes * 60_000).toLocaleString("sv-SE", { timeZone: ZONE });
  return { day: text.slice(0, 10), time: text.slice(11, 16) };
}

test("recepção no telefone e fisioterapia no computador veem o mesmo atendimento, mesmo com a rede caindo", async ({ browser, page }) => {
  test.setTimeout(120_000);
  // Longe da hora que practice-journey marca com a mesma fisioterapeuta.
  const start = localNow(55);
  test.skip(start.day !== localNow(0).day, "a jornada precisa caber no mesmo dia local");

  const context = await browser.newContext(phone);
  const reception = await context.newPage();
  allowConsoleMessage(reception, /ERR_INTERNET_DISCONNECTED/);
  await login(reception, "recepcao");
  expect(await reception.evaluate(() => navigator.maxTouchPoints)).toBeGreaterThan(0);

  await reception.getByRole("button", { name: "Marcar horário" }).tap();
  const booking = reception.getByRole("dialog", { name: "Marcar horário" });
  await booking.getByRole("searchbox", { name: "Paciente" }).fill("carlos");
  const patient = booking.locator("li").getByRole("button").first();
  const name = (await patient.locator("strong").textContent()) ?? "";
  await patient.tap();
  await booking.getByLabel("Serviço").selectOption({ index: 1 });
  await booking.getByLabel(/Encaixe fora/).check();
  await booking.getByLabel("Dia", { exact: true }).fill(start.day);
  await booking.getByLabel("Hora", { exact: true }).fill(start.time);
  await booking.getByLabel("Profissional").last().selectOption({ label: "Fisioterapia demonstração" });
  await booking.getByRole("button", { name: "Marcar horário" }).tap();
  await expect(reception.getByText(/^Horário marcado:/)).toBeVisible();

  // A chegada é registrada sem rede: a tela diz que não deu, e nada sai sozinho depois.
  let arrivals = 0;
  reception.on("request", (request) => { if (/check-in|check_in/.test(request.url()) && request.method() === "POST") arrivals += 1; });
  await reception.locator(".agenda-row, .appointment-block").filter({ hasText: name }).filter({ hasText: start.time }).tap();
  const detail = reception.getByRole("dialog", { name });
  await context.setOffline(true);
  await detail.getByRole("button", { name: "Registrar chegada" }).tap();
  await expect(detail.getByRole("alert")).toContainText("Verifique a conexão");
  await context.setOffline(false);
  await expect(detail.getByText("Chegou", { exact: true })).toHaveCount(0);
  await detail.getByRole("button", { name: "Registrar chegada" }).tap();
  await expect(detail.getByText("Chegou", { exact: true })).toBeVisible();
  expect(arrivals).toBeLessThanOrEqual(2);
  await reception.keyboard.press("Escape");

  // Tema e idioma ficam neste aparelho.
  await reception.evaluate(() => { localStorage.setItem("prescripta:theme", "dark"); localStorage.setItem("prescripta:locale", "es-ES"); });
  await reception.reload();
  await expect(reception.getByRole("heading", { level: 1, name: "Agenda" })).toBeVisible();
  await expect(reception.locator("html")).toHaveAttribute("lang", "es-ES");
  await expect(reception.locator("html")).toHaveAttribute("data-theme", "dark");
  expect(await overflow(reception)).toBeLessThanOrEqual(0);
  expect((await new AxeBuilder({ page: reception }).analyze()).violations).toEqual([]);
  await context.close();

  await login(page, "fisioterapia");
  const today = page.getByRole("list", { name: "Ainda hoje" });
  await expect(today.getByRole("listitem").filter({ hasText: start.time })).toContainText("Chegou");
  await page.keyboard.press("Control+k");
  await page.getByRole("combobox", { name: "Ir para" }).fill(name.toLowerCase().slice(0, 6));
  await page.getByRole("option", { name }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
});

test("busca rápida é acessível e devolve o foco", async ({ page }) => {
  await login(page, "farmaceutico");
  const opener = page.getByRole("button", { name: "Ir para" });
  await opener.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("combobox", { name: "Ir para" })).toBeFocused();
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await page.keyboard.press("Escape");
  await expect(opener).toBeFocused();
});

const WIDTHS = [320, 375, 430, 768, 1024, 1280, 1440];
const SCREENS: [DemoRole, string[]][] = [
  ["admin", ["/organization", "/record-templates"]],
  ["medico", ["/", "/prescription-check", "/patients", "/help"]],
];
for (const [role, paths] of SCREENS) {
  test(`de 320 a 1440 px nenhuma tela rola para o lado: ${role}`, async ({ page }) => {
    await login(page, role);
    for (const path of paths) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.getByText(/^Carregando/)).toHaveCount(0);
      for (const width of WIDTHS) {
        await page.setViewportSize({ width, height: 900 });
        expect(await overflow(page), `${path} em ${width}px`).toBeLessThanOrEqual(0);
      }
    }
  });
}
