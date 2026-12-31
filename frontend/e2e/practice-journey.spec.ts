import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { allowConsoleMessage, login, loginWith } from "./helpers";

const ZONE = "America/Sao_Paulo";
const RECEPTION = "recepcao.jornada@prescripta.local";

function local(minutes: number) {
  const text = new Date(Date.now() + minutes * 60_000).toLocaleString("sv-SE", { timeZone: ZONE });
  return { day: text.slice(0, 10), time: text.slice(11, 16) };
}

function monday(weeks: number) {
  const day = new Date(`${local(0).day}T12:00:00Z`);
  day.setUTCDate(day.getUTCDate() + ((8 - day.getUTCDay()) % 7) + 7 * weeks);
  return day.toISOString().slice(0, 10);
}

const status = async (page: Page, path: string) => (await page.request.get(`http://127.0.0.1:8013/api${path}`)).status();

async function expectAccessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((item) => item.id)).toEqual([]);
}

async function shot(page: Page, name: string) {
  if (process.env.JOURNEY_SHOTS) await page.screenshot({ path: `${process.env.JOURNEY_SHOTS}/${name}.png`, fullPage: true });
}

async function enterPractice(page: Page) {
  await page.context().clearCookies();
  await login(page, "psicologo");
  await page.locator("details > summary").first().click();
  await page.getByRole("button", { name: /Espaço Escuta/ }).click();
  await expect(page.locator("details > summary").first()).toContainText("Espaço Escuta");
}

test("consultório de psicologia sai do zero e atende sem o módulo de medicamentos", async ({ page }) => {
  test.setTimeout(150_000);
  page.setDefaultTimeout(10_000);
  page.on("dialog", (dialog) => void dialog.accept());
  test.skip(local(4).day !== local(0).day, "a jornada precisa caber no mesmo dia local");
  const patient = `Pessoa Jornada ${Date.now()}`;

  // Administração: unidade, serviço, sala, horário e convite da recepção.
  await loginWith(page, "admin.escuta@prescripta.local", "AdminEscuta@12345");
  await page.goto("/schedule");
  await page.getByRole("tab", { name: "Configuração" }).click();
  const units = page.getByRole("form", { name: "Adicionar em Unidades" });
  await units.getByLabel("Nome").fill("Unidade Jornada");
  await units.getByRole("button", { name: "Adicionar" }).click();
  await expect(page.getByRole("button", { name: /Remover Unidade Jornada/ })).toBeVisible();
  const services = page.getByRole("form", { name: "Adicionar em Serviços" });
  await services.getByLabel("Nome").fill("Sessão individual");
  await services.getByLabel("Duração (min)").fill("50");
  await services.getByLabel("Intervalo (min)").fill("10");
  await services.getByRole("button", { name: "Adicionar" }).click();
  await expect(page.getByRole("button", { name: /Remover Sessão individual: 50 min/ })).toBeVisible();
  const rooms = page.getByRole("form", { name: /Adicionar em Salas/ });
  await rooms.getByLabel("Nome").fill("Sala 1");
  await rooms.getByRole("button", { name: "Adicionar" }).click();
  const hours = page.getByRole("form", { name: /Adicionar em Horários de atendimento/ });
  await hours.getByLabel("Profissional").selectOption({ label: "Psicologia demo" });
  await hours.getByLabel("Início").fill("08:00");
  await hours.getByLabel("Fim").fill("12:00");
  await hours.getByRole("button", { name: "Adicionar" }).click();
  await expect(page.getByRole("button", { name: "Remover Psicologia demo, segunda-feira, das 08:00 às 12:00" })).toBeVisible();
  await expectAccessible(page);
  await shot(page, "configuracao");

  await page.goto("/users");
  await page.getByRole("button", { name: "Convidar pessoa" }).click();
  const invite = page.getByRole("dialog", { name: "Convidar pessoa" });
  await invite.getByLabel("Nome").fill("Recepção Jornada");
  await invite.getByLabel(/e-mail/i).fill(RECEPTION);
  await invite.getByLabel("Papel").selectOption("recepcao");
  await invite.getByRole("button", { name: "Criar convite" }).click();
  const invitation = await invite.getByLabel(/^Convite de/).inputValue();

  // Recepção: entra pelo convite, cadastra a pessoa e marca hoje e mais quatro semanas.
  await page.context().clearCookies();
  await page.goto(invitation);
  await page.reload();
  await page.getByLabel("Senha").fill("Recepcao@98765");
  await page.getByRole("button", { name: "Aceitar e entrar" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Agenda" })).toBeVisible();
  const booking = page.getByRole("dialog", { name: "Marcar horário" });
  const today = local(3);
  await page.getByRole("button", { name: "Marcar horário" }).click();
  await booking.getByRole("searchbox").fill(patient);
  await booking.getByText("Cadastrar paciente").click();
  await booking.getByLabel("Data de nascimento").fill("1991-04-05");
  await booking.getByRole("button", { name: "Cadastrar e escolher" }).click();
  await booking.getByLabel("Serviço").selectOption({ index: 1 });
  await booking.getByLabel(/Encaixe fora/).check();
  await booking.getByLabel("Dia", { exact: true }).fill(today.day);
  await booking.getByLabel("Hora", { exact: true }).fill(today.time);
  await booking.getByLabel("Profissional").last().selectOption({ label: "Psicologia demo" });
  await booking.getByRole("button", { name: "Marcar horário" }).click();
  await expect(page.getByText(/^Horário marcado:/)).toBeVisible();

  await page.getByRole("button", { name: "Marcar horário" }).click();
  await booking.getByRole("searchbox").fill(patient);
  await booking.locator("li").getByRole("button", { name: new RegExp(patient) }).click();
  await booking.getByLabel("Serviço").selectOption({ index: 1 });
  await booking.getByLabel("A partir de").fill(monday(1));
  await booking.locator(".slot-chip").filter({ hasText: "09:00" }).first().click();
  await booking.getByLabel("Repetir").selectOption({ label: "Toda semana" });
  await booking.getByLabel("Quantidade de datas").fill("4");
  await booking.getByRole("button", { name: "Marcar 4 horários" }).click();
  await expect(page.getByText(/^4 horários marcados:/)).toBeVisible();
  await page.getByRole("button", { name: "Hoje", exact: true }).click();
  const booked = page.locator(".appointment-block").filter({ hasText: patient });
  await booked.first().click();
  const detail = page.getByRole("dialog", { name: patient });
  await detail.getByRole("button", { name: "Registrar chegada" }).click();
  await expect(detail.getByText("Chegou", { exact: true })).toBeVisible();
  expect(await status(page, "/records")).toBe(403);
  expect(await status(page, "/patients")).toBe(403);

  // Psicologia: atende, escreve, assina, acrescenta, anexa e revisa.
  await enterPractice(page);
  await page.goto("/schedule");
  await booked.first().click();
  await detail.getByRole("button", { name: "Iniciar atendimento" }).click();
  await detail.getByRole("link", { name: "Registrar atendimento" }).click();
  await page.getByLabel("Modelo").selectOption({ label: "Prontuário psicológico" });
  await page.getByRole("button", { name: "Começar registro" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Prontuário psicológico" })).toBeVisible();
  await page.getByRole("group", { name: /Modalidade/ }).getByLabel("Presencial").check();
  for (const box of await page.locator("form textarea").all()) await box.fill("Texto fictício da jornada.");
  await shot(page, "registro");
  await page.getByRole("button", { name: "Assinar registro" }).click();
  await expect(page.getByText("Assinado", { exact: true })).toBeVisible();
  await page.getByText("Acrescentar ou corrigir").click();
  await page.getByLabel("Texto", { exact: true }).fill("Adendo fictício da jornada.");
  await page.getByRole("button", { name: "Registrar", exact: true }).click();
  await expect(page.getByText("Adendo fictício da jornada.")).toBeVisible();

  allowConsoleMessage(page, /status of 404/);
  await page.goto("/patients");
  await page.locator("a[href^='/patients/']").first().click();
  const documents = page.getByRole("region", { name: "Documentos clínicos" });
  await documents.getByLabel("Texto", { exact: true }).check();
  await documents.getByRole("textbox", { name: /Texto do/ }).fill("Refere ansiedade. Nega\nuso de álcool. Mãe com depressão.");
  await documents.getByLabel("Título do documento").fill("Encaminhamento fictício");
  await documents.getByRole("button", { name: "Anexar documento" }).click();
  await documents.getByRole("button", { name: "Extrair itens" }).click();
  await documents.getByRole("checkbox", { name: /^ansiedade/i }).check();
  await expect(documents.getByRole("checkbox")).toHaveCount(1);
  await documents.getByRole("button", { name: /^Registrar 1 aceitos/ }).click();
  await expect(documents.getByRole("heading", { name: "Aceitos (1)" })).toBeVisible();

  await page.goto("/schedule");
  await booked.first().click();
  await detail.getByLabel(/Retorno em quantos dias/).fill("7");
  // Sem esta escolha, a ficha só voltaria a abrir na próxima sessão.
  await detail.getByLabel(/Continuar acompanhando/).selectOption({ label: "Sim, por 90 dias" });
  await detail.getByRole("button", { name: "Encerrar atendimento" }).click();
  await expect(detail.getByText("Atendido", { exact: true })).toBeVisible();

  await page.goto("/patients");
  await page.locator("a[href^='/patients/']").first().click();
  await expect(page.getByText(/^Você acompanha esta pessoa até/)).toBeVisible();
  const timeline = page.getByRole("list", { name: /do mais recente ao mais antigo/ });
  await expect(timeline.getByText("Prontuário psicológico")).toBeVisible();
  await expect(timeline.getByText("Encaminhamento fictício")).toBeVisible();
  await expectAccessible(page);
  await shot(page, "paciente");

  // Nada de medicamento: nem no menu, nem na ficha, nem pela API.
  await expect(page.getByRole("link", { name: /Medicamentos|Checagem|Prescri/ })).toHaveCount(0);
  for (const path of ["/medications", "/prescriptions", "/pharmacy/interventions"]) {
    expect([403, 404], path).toContain(await status(page, path));
  }
});

test("clínica com duas profissões divide a sala e o acesso de cada uma segue o próprio atendimento", async ({ page }) => {
  test.setTimeout(120_000);
  page.setDefaultTimeout(10_000);
  page.on("dialog", (dialog) => void dialog.accept());
  test.skip(local(90).day !== local(0).day, "a jornada precisa caber no mesmo dia local");
  const patient = `Pessoa Clínica ${Date.now()}`;
  const booking = page.getByRole("dialog", { name: "Marcar horário" });
  const book = async (who: () => Promise<void>, practitioner: string, minutes: number) => {
    await page.getByRole("button", { name: "Marcar horário" }).click();
    await who();
    await booking.getByLabel("Serviço").selectOption({ index: 1 });
    await booking.getByLabel(/Encaixe fora/).check();
    await booking.getByLabel("Dia", { exact: true }).fill(local(minutes).day);
    await booking.getByLabel("Hora", { exact: true }).fill(local(minutes).time);
    await booking.getByLabel("Profissional").last().selectOption({ label: practitioner });
    await booking.getByLabel("Sala").selectOption({ label: "Sala 1" });
    await booking.getByRole("button", { name: "Marcar horário" }).click();
  };
  const choose = (name: string) => async () => {
    await booking.getByRole("searchbox").fill(name);
    await booking.locator("li").getByRole("button").first().click();
  };

  await login(page, "recepcao");
  await book(async () => {
    await booking.getByRole("searchbox").fill(patient);
    await booking.getByText("Cadastrar paciente").click();
    await booking.getByLabel("Data de nascimento").fill("1968-09-20");
    await booking.getByRole("button", { name: "Cadastrar e escolher" }).click();
  }, "Fisioterapia demonstração", 3);
  await expect(page.getByText(/^Horário marcado:/)).toBeVisible();

  // Outra pessoa, outra profissão, mesma sala e mesma hora: o servidor recusa.
  allowConsoleMessage(page, /status of 409/);
  await book(choose("Carlos"), "Psicologia demonstração", 3);
  await expect(booking.getByText(/sala já está/i)).toBeVisible();
  await page.keyboard.press("Escape");
  await book(choose(patient), "Psicologia demonstração", 80);
  await expect(page.getByText(/^Horário marcado:/)).toBeVisible();

  const booked = page.locator(".appointment-block").filter({ hasText: patient });
  const detail = page.getByRole("dialog", { name: patient });
  await expect(booked).toHaveCount(2);
  for (const block of await booked.all()) {
    await block.click();
    await detail.getByRole("button", { name: "Registrar chegada" }).click();
    await expect(detail.getByText("Chegou", { exact: true })).toBeVisible();
    await page.keyboard.press("Escape");
  }

  const attend = async (role: "fisioterapia" | "psicologo") => {
    await page.context().clearCookies();
    await login(page, role);
    await page.goto("/schedule");
    await booked.first().click();
    await detail.getByRole("button", { name: "Iniciar atendimento" }).click();
  };
  const finish = async (keep: string) => {
    await page.goto("/schedule");
    await booked.first().click();
    await detail.getByLabel(/Continuar acompanhando/).selectOption({ label: keep });
    await detail.getByRole("button", { name: "Encerrar atendimento" }).click();
    await expect(detail.getByText("Atendido", { exact: true })).toBeVisible();
  };

  await attend("fisioterapia");
  await detail.getByRole("link", { name: "Registrar atendimento" }).click();
  await page.getByLabel("Modelo").selectOption({ label: "Evolução de fisioterapia" });
  await page.getByRole("button", { name: "Começar registro" }).click();
  await page.getByRole("group", { name: /dor/i }).getByLabel("Não", { exact: true }).check();
  for (const box of await page.locator("form textarea").all()) await box.fill("Texto fictício da clínica.");
  await page.getByRole("button", { name: "Assinar registro" }).click();
  await expect(page.getByText("Assinado", { exact: true })).toBeVisible();
  await finish("Sim, por 30 dias");

  // Quem ainda não tem contexto psicológico gravado recebe 404 dele.
  allowConsoleMessage(page, /status of 404/);
  await attend("psicologo");
  await detail.getByRole("link", { name: "Abrir prontuário" }).click();
  const chart = new URL(page.url()).pathname;
  await expect(page.getByRole("list", { name: /do mais recente ao mais antigo/ }).getByText("Evolução de fisioterapia")).toBeVisible();
  await finish("Não, encerrar meu acesso agora");
  expect(await status(page, chart)).toBe(404);

  await page.context().clearCookies();
  await login(page, "fisioterapia");
  expect(await status(page, chart)).toBe(200);
  await page.goto(chart);
  await page.getByRole("button", { name: "Encerrar acompanhamento" }).click();
  await expect(page).toHaveURL(/\/patients$/);
  expect(await status(page, chart)).toBe(404);
});
