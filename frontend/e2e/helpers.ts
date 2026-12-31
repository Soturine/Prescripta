import { expect, type Page } from "@playwright/test";

export const credentials = {
  admin: ["admin@prescripta.local", "Admin@12345"],
  medico: ["medico@prescripta.local", "Medico@12345"],
  enfermagem: ["enfermagem@prescripta.local", "Enfermagem@12345"],
  auditor: ["auditor@prescripta.local", "Auditor@12345"],
  farmaceutico: ["farmacia@prescripta.local", "Farmacia@12345"],
  psicologo: ["psicologia@prescripta.local", "Psicologia@12345"],
  safety: ["safety@prescripta.local", "Safety@12345"],
  recepcao: ["recepcao@prescripta.local", "Recepcao@12345"],
  fisioterapia: ["fisioterapia@prescripta.local", "Fisioterapia@12345"],
  pesquisador: ["pesquisa@prescripta.local", "Pesquisa@12345"],
} as const;

export type DemoRole = keyof typeof credentials;

const guardedPages = new WeakSet<Page>();
const allowedConsolePatterns = new WeakMap<Page, RegExp[]>();

export function allowConsoleMessage(page: Page, pattern: RegExp) {
  const patterns = allowedConsolePatterns.get(page) ?? [];
  patterns.push(pattern);
  allowedConsolePatterns.set(page, patterns);
}

function guardBrowserConsole(page: Page) {
  if (guardedPages.has(page)) return;
  guardedPages.add(page);
  page.on("console", (message) => {
    const expectedAnonymousSessionProbe =
      message.type() === "error"
      && message.text() === "Failed to load resource: the server responded with a status of 401 (Unauthorized)";
    const explicitlyAllowed = (allowedConsolePatterns.get(page) ?? [])
      .some((pattern) => pattern.test(message.text()));
    if (
      ["warning", "error"].includes(message.type())
      && !expectedAnonymousSessionProbe
      && !explicitlyAllowed
    ) {
      throw new Error(`Unexpected browser console ${message.type()}: ${message.text()}`);
    }
  });
  page.on("pageerror", (error) => {
    throw new Error(`Unexpected page error: ${error.message}`);
  });
}

export async function login(page: Page, role: DemoRole) {
  guardBrowserConsole(page);
  const [email, password] = credentials[role];
  await page.goto("/login");
  await page.getByLabel(/e-mail/i).fill(email);
  await page.getByLabel(/senha/i).fill(password);
  await page.getByRole("button", { name: /^Entrar$/ }).click();
  // Recepção não tem painel clínico: a agenda é a página inicial.
  const landing = role === "recepcao" ? "Agenda" : /^Olá,/;
  await expect(page.getByRole("heading", { level: 1, name: landing })).toBeVisible();
}

export async function loginWith(page: Page, email: string, password: string) {
  guardBrowserConsole(page);
  await page.context().clearCookies();
  await page.goto("/login");
  await page.getByLabel(/e-mail/i).fill(email);
  await page.getByLabel(/senha/i).fill(password);
  await page.getByRole("button", { name: /^Entrar$/ }).click();
  await expect(page.getByRole("heading", { name: /^Olá,/ })).toBeVisible();
}

export async function logout(page: Page) {
  await page.locator("details > summary").click();
  await page.getByRole("button", { name: "Encerrar sessão" }).click();
  await expect(page.getByRole("heading", { name: "Entrar" })).toBeVisible();
}
