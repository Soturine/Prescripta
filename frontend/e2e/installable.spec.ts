import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { allowConsoleMessage, login, logout } from "./helpers";

// O aplicativo montado, servido como arquivo pronto. O servidor de desenvolvimento não tem service worker.
test.use({ baseURL: "http://127.0.0.1:5178" });

const ready = (page: Page) => page.evaluate(async () => { await navigator.serviceWorker.ready; });

/** Tudo o que o navegador guarda depois que a aba fecha. */
const kept = (page: Page) =>
  page.evaluate(async () => {
    const caching = await Promise.all((await caches.keys()).map(async (name) => (await (await caches.open(name)).keys()).map(({ url }) => new URL(url).pathname)));
    return { cached: caching.flat().sort(), local: Object.keys(localStorage).sort(), session: Object.keys(sessionStorage), databases: (await indexedDB.databases()).length };
  });

test("instalável: a equipe abre no início e cada clínica tem o seu portal", async ({ page }) => {
  const manifest = async (path: string) => {
    await page.goto(path);
    const address = await page.evaluate(() => document.querySelector<HTMLLinkElement>("link[rel=manifest]")!.href);
    const found = (await (await page.request.get(address)).json()) as { start_url: string; scope: string; icons: { src: string; sizes: string }[] };
    for (const icon of found.icons) {
      const size = await page.evaluate(async (src) => { const image = new Image(); image.src = src; await image.decode(); return `${image.naturalWidth}x${image.naturalHeight}`; }, new URL(icon.src, address).href);
      expect(size).toBe(icon.sizes);
    }
    return { start: new URL(found.start_url, address).pathname, scope: new URL(found.scope, address).pathname };
  };
  expect(await manifest("/login")).toEqual({ start: "/", scope: "/" });
  expect(await manifest("/portal/demo/documentos")).toEqual({ start: "/portal/demo/", scope: "/portal/demo/" });
  // O Chrome faz a própria conferência do que é preciso para instalar.
  await page.goto("/login");
  await ready(page);
  // Sem a soma no nome, uma página de aviso nova nunca chegaria a quem já instalou.
  expect(await page.evaluate(() => caches.keys())).toEqual([expect.stringMatching(/^prescripta-offline-[0-9a-f]{8}$/)]);
  const session = await page.context().newCDPSession(page);
  const { installabilityErrors } = await session.send("Page.getInstallabilityErrors");
  expect(installabilityErrors.filter(({ errorId }) => errorId !== "in-incognito")).toEqual([]);
});

test("sem rede: explica, não mostra paciente e volta sozinho", async ({ context, page }) => {
  allowConsoleMessage(page, /ERR_INTERNET_DISCONNECTED/);
  await login(page, "medico");
  await ready(page);
  await page.goto("/patients");
  await expect(page.getByText(/Ana Exemplo/).first()).toBeVisible();
  await context.setOffline(true);

  // Com a tela aberta, o aviso aparece e o que está nela pode estar velho.
  await expect(page.getByText("Sem conexão. Dados em tela podem estar desatualizados")).toBeVisible();

  await page.goto("/patients");
  await expect(page.getByRole("heading", { name: "Sem conexão" })).toBeVisible();
  await expect(page.getByText(/Ana Exemplo/)).toHaveCount(0);
  await expect(page.locator("img")).toHaveJSProperty("naturalWidth", 192);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);

  await context.setOffline(false);
  await expect(page.getByRole("heading", { level: 1, name: "Pacientes" })).toBeVisible();
});

test("sem rede: a conferência de prescrição não conclui nem é enviada depois", async ({ context, page }) => {
  allowConsoleMessage(page, /ERR_INTERNET_DISCONNECTED/);
  const sent: string[] = [];
  page.on("request", (request) => { if (request.method() === "POST" && /prescriptions/.test(request.url())) sent.push(request.url()); });
  await login(page, "medico");
  await page.goto("/prescription-check");
  await page.locator('[name="patient_id"]').selectOption({ index: 1 });
  await page.locator('[name="medication_id"]').selectOption({ index: 1 });
  await page.locator('[name="amount"]').fill("100");
  await page.locator('[name="frequency_per_day"]').fill("1");
  await page.locator('[name="route"]').selectOption("oral");
  await context.setOffline(true);
  await page.getByRole("button", { name: "Executar checagem" }).click();
  await expect(page.getByRole("alert").first()).toBeVisible();
  const tried = sent.length;
  await context.setOffline(false);
  await expect(page.getByText("Sem conexão. Dados em tela podem estar desatualizados")).toHaveCount(0);
  await page.waitForTimeout(1500);
  expect(sent.length).toBe(tried);
});

test("depois de usar e sair, o aparelho guarda só preferências e a página de aviso", async ({ page }) => {
  await login(page, "medico");
  await ready(page);
  await page.goto("/patients");
  await page.getByRole("table").getByRole("link").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await logout(page);
  expect(await kept(page)).toEqual({
    cached: ["/icons/app-192.png", "/offline.html", "/offline.js"],
    local: ["prescripta:sidebar-collapsed"],
    session: [],
    databases: 0,
  });
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Entrar" })).toBeVisible();
});

test("versão trocada com a aba aberta: a tela diz para recarregar", async ({ page }) => {
  allowConsoleMessage(page, /.*/);
  await login(page, "medico");
  await page.route(/\/assets\/Reports-[^/]+\.js$/, (route) => route.fulfill({ status: 404, body: "" }));
  await page.keyboard.press("Control+k");
  await page.getByRole("combobox", { name: "Ir para" }).fill("relatorios");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("alert")).toContainText("O Prescripta foi atualizado");
  // O menu continua de pé, e outra tela abre.
  await page.getByRole("link", { name: "Pacientes" }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: "Pacientes" })).toBeVisible();
});
