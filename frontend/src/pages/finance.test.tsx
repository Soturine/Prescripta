import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { listed, refuse, sent, server, startServer } from "../test/httpServer";
import type { Charge, Entry } from "../types/finance";
import type { Capability } from "../types/user";
import Finance from "./Finance";

vi.mock("axios", async (original) => (await import("../test/httpServer")).fakeTransport(original));
const auth = vi.hoisted(() => ({ capabilities: [] as string[] }));
vi.mock("../context/AuthContext", async () => {
  const { testOrganization: organization } = await import("../test/organization");
  return { useAuth: () => ({ user: { id: 7, organization }, can: (...wanted: string[]) => wanted.every((item) => auth.capabilities.includes(item)) }) };
});

const DESK: Capability[] = ["finance.receive", "schedule.manage"];
const MANAGER: Capability[] = [...DESK, "finance.manage"];
function show(capabilities: Capability[], tab = "") {
  auth.capabilities = capabilities;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[`/finance?tab=${tab}`]}><Finance /></MemoryRouter></QueryClientProvider>);
}

const entry = (id: number, kind: Entry["kind"], effect: number, more: Partial<Entry> = {}): Entry => ({
  id, kind, effect, method: null, reference: null, reason: null, occurred_on: "2026-12-30", receipt_number: null, reverses_id: null,
  refundable: 0, undoable: false, author_name: "Recepção Demo", created_at: "2026-12-30T12:00:00Z", ...more,
});
const charge: Charge = {
  id: 5, number: 12, patient_id: 9, payer_name: "Ana Fictícia", total: 15000, left: 15000, state: "open", issued_on: "2026-12-30", due_on: "2027-01-10",
  lines: [{ id: 1, service_id: 2, appointment_id: 30, description: "Sessão", quantity: 1, unit_amount: 15000, discount: 0, total: 15000 }],
  entries: [entry(1, "charge", 15000)], package_id: null, credit: 0,
};
const visit = (id: number, patient: number, name: string, more = {}) => ({
  appointment_id: id, patient_id: patient, patient_name: name, service_id: 2, service_name: "Sessão", practitioner_name: "Psi Demo",
  starts_at: "2026-12-30T13:00:00Z", timezone: "America/Sao_Paulo", price: 15000, package_id: null, ...more,
});
const setup = { locations: [], services: [{ id: 2, name: "Sessão" }], resources: [], practitioners: [{ id: 4, name: "Psi Demo" }], availabilities: [], blocks: [], public_booking_enabled: false };
const pack = {
  id: 7, patient_id: 9, patient_name: "Ana Fictícia", service_id: 2, service_name: "Sessão", charge_id: 5, charge_state: "open", sessions: 4, used: 1, expires_on: "2027-06-30", closed: false,
  uses: [{ id: 3, appointment_id: 30, starts_at: "2026-12-30T13:00:00Z", practitioner_name: "Psi Demo" }],
};
/** Procura a pessoa pelo nome e escolhe. */
async function pick() {
  fireEvent.change(await screen.findByLabelText("Paciente"), { target: { value: "Ana" } });
  fireEvent.click(await screen.findByRole("button", { name: /^Ana Fictícia/ }));
}
const change = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

beforeEach(() => {
  vi.stubGlobal("confirm", () => true);
  startServer({
    "GET /finance/settings": { currency: "BRL", closed_through: null, currency_locked: true },
    "GET /finance/billable": [],
    "GET /finance/charges": [charge],
    "GET /finance/charges/5": charge,
    "GET /finance/packages": [], "GET /finance/prices": [], "GET /finance/bills": [], "GET /finance/payout-rules": [],
    "GET /finance/statement": [], "GET /finance/closings": [], "GET /finance/problems": [],
    "GET /finance/practitioners": [{ id: 4, name: "Psi Demo", active: true }, { id: 6, name: "Ex Demo", active: false }],
    "GET /clinic/setup": setup,
    "GET /clinic/patients": [{ id: 9, name: "Ana Fictícia", birth_date: "1990-02-03" }],
  });
});

describe("financeiro", () => {
  it("mostra ao balcão só o que é do balcão", async () => {
    const tabs = () => screen.getAllByRole("tab").map((tab) => tab.textContent);
    const desk = show(DESK, "reports");
    expect(tabs()).toEqual(["A cobrar", "Cobranças", "Crédito", "Pacotes"]);
    expect(await screen.findByText("Nenhum atendimento por cobrar neste período")).toBeVisible();
    desk.unmount();
    show(MANAGER);
    expect(tabs()).toEqual(["A cobrar", "Cobranças", "Crédito", "Pacotes", "A pagar", "Conciliação", "Preços", "Relatório e fechamento"]);
  });

  it("não mostra valor nenhum sem saber a moeda", async () => {
    server.routes["GET /finance/settings"] = refuse(403, "organization_read_only");
    show(DESK, "charges");
    expect((await screen.findByRole("alert")).textContent).toContain("leitura");
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("junta em uma cobrança só atendimentos da mesma pessoa, sem mandar preço", async () => {
    server.routes["GET /finance/billable"] = [
      visit(30, 9, "Ana Fictícia"), visit(31, 9, "Ana Fictícia"), visit(32, 8, "Bia Fictícia"), visit(33, 9, "Ana Fictícia", { price: null }),
    ];
    server.routes["POST /finance/charges"] = charge;
    show(DESK);
    const boxes = await screen.findAllByRole("checkbox");
    expect(boxes[3]).toBeDisabled();
    fireEvent.click(boxes[0]);
    expect(boxes[2]).toBeDisabled();
    fireEvent.click(boxes[1]);
    expect(screen.getByRole("status")).toHaveTextContent("2 atendimentos de Ana FictíciaR$ 300,00");
    fireEvent.click(screen.getByRole("button", { name: "Criar cobrança" }));
    expect(await screen.findByRole("dialog", { name: "Cobrança 12" })).toBeVisible();
    expect(sent("POST /finance/charges")[0].body).toMatchObject({ patient_id: 9, payer_name: null, lines: [{ appointment_id: 30 }, { appointment_id: 31 }] });
  });

  it("usa a sessão do pacote em vez de cobrar", async () => {
    server.routes["GET /finance/billable"] = [visit(30, 9, "Ana Fictícia", { package_id: 7 })];
    server.routes["POST /finance/packages/7/uses"] = refuse(409, "package_finished");
    show(DESK);
    fireEvent.click(await screen.findByRole("button", { name: /Usar pacote de Ana Fictícia/ }));
    expect((await screen.findByRole("alert")).textContent).toBe("Todas as sessões já foram usadas.");
    expect(sent("POST /finance/packages/7/uses")[0].body).toEqual({ appointment_id: 30 });
  });

  it("recebe em parte, repete com a mesma chave quando falha e troca de chave depois que dá certo", async () => {
    let tries = 0;
    server.routes["POST /finance/charges/5/receipts"] = () => (++tries === 1 ? refuse(503, "x") : charge);
    show(DESK, "charges");
    fireEvent.click(await screen.findByRole("button", { name: "Abrir cobrança 12, de Ana Fictícia" }));
    const send = await screen.findByRole("button", { name: "Registrar recebimento" });
    // O valor sugerido é o que falta.
    expect(screen.getByLabelText("Valor (BRL)")).toHaveValue("150,00");
    change("Valor (BRL)", "50.00");
    fireEvent.click(send);
    expect(await screen.findByText("Escreva o valor assim: 1234,56")).toBeVisible();
    expect(sent("POST /finance/charges/5/receipts")).toHaveLength(0);
    change("Valor (BRL)", "50,00");
    fireEvent.click(send);
    expect(await screen.findByText("Não deu certo agora. Tente de novo.")).toBeVisible();
    for (const total of [2, 3]) {
      fireEvent.click(send);
      await waitFor(() => expect(sent("POST /finance/charges/5/receipts")).toHaveLength(total));
      await waitFor(() => expect(send).toBeEnabled());
    }
    const calls = sent("POST /finance/charges/5/receipts");
    const keys = calls.map((call) => call.headers["Idempotency-Key"]);
    expect(calls[0].body).toMatchObject({ amount: 5000, method: "pix", reference: null });
    expect(keys[1]).toBe(keys[0]);
    expect(keys[2]).not.toBe(keys[1]);
  });

  it("só oferece Pix quando o livro é em reais", async () => {
    server.routes["GET /finance/settings"] = { ...(server.routes["GET /finance/settings"] as object), currency: "EUR" };
    show(DESK, "charges");
    fireEvent.click(await screen.findByRole("button", { name: "Abrir cobrança 12, de Ana Fictícia" }));
    const method = await screen.findByLabelText("Forma de pagamento");
    expect(method).toHaveValue("cash");
    expect(screen.queryByRole("option", { name: "Pix" })).toBeNull();
  });

  it("deixa correções só para quem administra e pede o motivo", async () => {
    const paid = { ...charge, left: 0, state: "paid" as const, entries: [charge.entries[0], entry(2, "receipt", 15000, { method: "pix", receipt_number: 3, refundable: 15000 })] };
    server.routes["GET /finance/charges/5"] = paid;
    server.routes["POST /finance/entries/2/refunds"] = paid;
    const open = async () => fireEvent.click(await screen.findByRole("button", { name: "Abrir cobrança 12, de Ana Fictícia" }));
    const desk = show(DESK, "charges");
    await open();
    expect(await screen.findByRole("button", { name: "Ver recibo 3" })).toBeVisible();
    expect(screen.queryByRole("button", { name: /Estornar/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Cancelar cobrança" })).toBeNull();
    desk.unmount();
    show(MANAGER, "charges");
    await open();
    fireEvent.click(await screen.findByRole("button", { name: /^Estornar: Recebimento de/ }));
    const form = screen.getByRole("form", { name: /^Estornar/ });
    fireEvent.change(within(form).getByLabelText("Valor (BRL)"), { target: { value: "40,00" } });
    fireEvent.change(within(form).getByLabelText("Motivo"), { target: { value: "Faltou à sessão" } });
    fireEvent.click(within(form).getByRole("button", { name: "Estornar" }));
    await waitFor(() => expect(sent("POST /finance/entries/2/refunds")[0].body).toEqual({ amount: 4000, reason: "Faltou à sessão" }));
  });

  it("cobra uma empresa por algo fora da tabela, com desconto", async () => {
    server.routes["POST /finance/charges"] = charge;
    show(MANAGER, "charges");
    fireEvent.click(await screen.findByRole("button", { name: "Nova cobrança" }));
    const dialog = await screen.findByRole("dialog", { name: "Nova cobrança" });
    const type = (label: string, value: string) => fireEvent.change(within(dialog).getByLabelText(label), { target: { value } });
    const create = within(dialog).getByRole("button", { name: "Criar cobrança" });
    // Sem saber quem paga, não há cobrança.
    expect(create).toBeDisabled();
    type("Quem paga", "Escola Fictícia"); type("Serviço", "other"); type("Descrição do item", "Palestra"); type("Quantidade", "2");
    type("Preço (BRL)", "300,00"); type("Desconto (opcional) (BRL)", "50.00");
    fireEvent.click(create);
    expect(await within(dialog).findByText("Escreva o valor assim: 1234,56")).toBeVisible();
    expect(sent("POST /finance/charges")).toHaveLength(0);
    type("Desconto (opcional) (BRL)", "50,00");
    fireEvent.click(create);
    expect(await screen.findByRole("dialog", { name: "Cobrança 12" })).toBeVisible();
    expect(sent("POST /finance/charges")[0].body).toMatchObject({
      patient_id: null, payer_name: "Escola Fictícia", lines: [{ quantity: 2, description: "Palestra", unit_amount: 30000, discount: 5000 }],
    });
  });

  it("no balcão, a cobrança nova usa só serviço e preço da tabela", async () => {
    server.routes["POST /finance/charges"] = refuse(409, "price_missing");
    show(DESK, "charges");
    fireEvent.click(await screen.findByRole("button", { name: "Nova cobrança" }));
    await screen.findByRole("option", { name: "Sessão" });
    expect(screen.queryByRole("option", { name: "Outro item" })).toBeNull();
    expect(screen.queryByLabelText(/Desconto/)).toBeNull();
    await pick();
    change("Serviço", "2");
    fireEvent.click(screen.getByRole("button", { name: "Criar cobrança" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/não tem preço nesta data/);
    expect(sent("POST /finance/charges")[0].body).toMatchObject({ patient_id: 9, payer_name: null, lines: [{ quantity: 1, service_id: 2 }] });
  });

  it("recebe adiantado e devolve só o que sobrou, com quem administra", async () => {
    const held = { patient_id: 9, patient_name: "Ana Fictícia", credit: 8000, open: 15000, entries: [entry(4, "credit_deposit", 8000, { method: "pix" })] };
    Object.assign(server.routes, { "GET /finance/patients/9": held, "POST /finance/patients/9/credit": held, "POST /finance/patients/9/credit/returns": refuse(409, "no_credit") });
    const desk = show(DESK, "credit");
    await pick();
    expect(await screen.findByText("Crédito recebido")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Devolver crédito" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Receber adiantado" }));
    change("Valor (BRL)", "80,00"); change("Forma de pagamento", "cash"); change("Referência (opcional)", " caixa 1 ");
    fireEvent.click(screen.getByRole("button", { name: "Registrar crédito" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Registrar crédito" })).toBeNull());
    expect(sent("POST /finance/patients/9/credit")[0].body).toMatchObject({ amount: 8000, method: "cash", reference: "caixa 1" });
    desk.unmount();
    show(MANAGER, "credit");
    await pick();
    fireEvent.click(await screen.findByRole("button", { name: "Devolver crédito" }));
    // Sugere tudo o que há.
    expect(screen.getByLabelText("Valor (BRL)")).toHaveValue("80,00");
    fireEvent.click(screen.getByRole("button", { name: "Registrar devolução" }));
    expect((await screen.findByRole("alert")).textContent).toBe("O paciente não tinha esse crédito nesta data.");
  });

  it("vende pacote pelo preço da tabela ou por outro combinado", async () => {
    server.routes["GET /finance/prices"] = [{ id: 1, service_id: 2, service_name: "Sessão", amount: 15000, valid_from: "2026-01-01" }, { id: 2, service_id: 2, service_name: "Sessão", amount: 99900, valid_from: "2999-01-01" }];
    server.routes["POST /finance/packages"] = pack;
    show(MANAGER, "packages");
    fireEvent.click(await screen.findByRole("button", { name: "Vender pacote" }));
    await pick();
    await screen.findByRole("option", { name: "Sessão" });
    change("Serviço", "2");
    // O preço que ainda vai valer não aparece.
    expect(await screen.findByText(/150,00 por sessão na tabela/)).toBeVisible();
    change("Número de sessões", "4"); change("Preço por sessão (BRL)", "120,00"); change("Validade (opcional)", "2999-12-31");
    fireEvent.click(screen.getByRole("button", { name: "Vender e gerar cobrança" }));
    expect(await screen.findByRole("dialog", { name: "Cobrança 12" })).toBeVisible();
    expect(sent("POST /finance/packages")[0].body).toMatchObject({ patient_id: 9, service_id: 2, sessions: 4, unit_amount: 12000, expires_on: "2999-12-31" });
  });

  it("devolve sessão e encerra pacote só com quem administra", async () => {
    server.routes["GET /finance/packages"] = [pack];
    server.routes["DELETE /finance/packages/7/uses/3"] = pack;
    server.routes["POST /finance/packages/7/close"] = refuse(409, "cancelled");
    const desk = show(DESK, "packages");
    expect(await screen.findByText("1 de 4 sessões usadas")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Devolver sessão" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Ver cobrança do pacote de Ana Fictícia" }));
    expect(await screen.findByRole("dialog", { name: "Cobrança 12" })).toBeVisible();
    desk.unmount();
    show(MANAGER, "packages");
    fireEvent.click(await screen.findByRole("button", { name: "Devolver sessão" }));
    await waitFor(() => expect(sent("DELETE /finance/packages/7/uses/3")).toHaveLength(1));
    fireEvent.click(screen.getByRole("button", { name: "Encerrar o pacote de Ana Fictícia" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Isto já foi cancelado.");
  });

  it("lança uma despesa, paga e cancela com motivo", async () => {
    const bill = { id: 6, kind: "expense", payee_name: "Imobiliária", category: "rent", description: "Sala 2", total: 200000, left: 200000, state: "open", issued_on: "2026-12-30", due_on: "2027-01-05", entries: [entry(8, "bill", 200000)], items: [] };
    Object.assign(server.routes, { "GET /finance/bills": [bill], "GET /finance/bills/6": bill, "POST /finance/bills": bill, "POST /finance/bills/6/payments": refuse(409, "above_balance"), "POST /finance/bills/6/cancel": bill });
    show(MANAGER, "bills");
    fireEvent.change(await screen.findByLabelText("Mostrar"), { target: { value: "expense" } });
    await waitFor(() => expect(sent("GET /finance/bills").at(-1)!.params).toMatchObject({ kind: "expense", offset: 0 }));
    fireEvent.click(screen.getByRole("button", { name: "Nova despesa" }));
    const dialog = screen.getByRole("dialog", { name: "Nova despesa" });
    const type = (label: string, value: string) => fireEvent.change(within(dialog).getByLabelText(label), { target: { value } });
    type("Para quem", "Imobiliária"); type("Tipo", "rent"); type("Descrição (opcional)", "Sala 2"); type("Valor (BRL)", "0,00");
    fireEvent.click(within(dialog).getByRole("button", { name: "Lançar despesa" }));
    expect(await within(dialog).findByText("Escreva o valor assim: 1234,56")).toBeVisible();
    type("Valor (BRL)", "2000,00");
    fireEvent.click(within(dialog).getByRole("button", { name: "Lançar despesa" }));
    const opened = await screen.findByRole("dialog", { name: "Conta de Imobiliária" });
    expect(sent("POST /finance/bills")[0].body).toMatchObject({ payee_name: "Imobiliária", category: "rent", amount: 200000 });
    fireEvent.click(within(opened).getByRole("button", { name: "Registrar pagamento" }));
    expect((await within(opened).findByRole("alert")).textContent).toMatch(/passa do que falta/);
    fireEvent.click(within(opened).getByRole("button", { name: "Cancelar conta" }));
    fireEvent.change(within(opened).getByLabelText("Motivo"), { target: { value: "Lançada duas vezes" } });
    fireEvent.click(within(opened).getByRole("button", { name: "Cancelar conta" }));
    await waitFor(() => expect(sent("POST /finance/bills/6/cancel")[0].body).toEqual({ reason: "Lançada duas vezes" }));
  });

  it("salva percentual e preço com a data em que passam a valer", async () => {
    server.routes["POST /finance/payout-rules"] = {};
    server.routes["POST /finance/prices"] = {};
    const bills = show(MANAGER, "bills");
    const section = (await screen.findByText(/^Percentuais de repasse/)).closest("details")!;
    await within(section).findByRole("option", { name: "Psi Demo" });
    const type = (label: string, value: string) => fireEvent.change(within(section).getByLabelText(label), { target: { value } });
    type("Profissional", "4"); type("Percentual para o profissional", "55.5"); type("Vale a partir de", "2027-01-01");
    fireEvent.click(within(section).getByRole("button", { name: "Salvar percentual" }));
    await waitFor(() => expect(sent("POST /finance/payout-rules")[0].body).toEqual({ practitioner_id: 4, service_id: null, percent: "55.5", valid_from: "2027-01-01" }));
    bills.unmount();
    show(MANAGER, "prices");
    await screen.findByRole("option", { name: "Sessão" });
    change("Serviço", "2"); change("Preço (BRL)", "abc");
    fireEvent.click(screen.getByRole("button", { name: "Salvar preço" }));
    expect(await screen.findByText("Escreva o valor assim: 1234,56")).toBeVisible();
    change("Preço (BRL)", "180,00"); change("Vale a partir de", "2027-01-01");
    fireEvent.click(screen.getByRole("button", { name: "Salvar preço" }));
    await waitFor(() => expect(sent("POST /finance/prices")[0].body).toEqual({ service_id: 2, amount: 18000, valid_from: "2027-01-01" }));
  });

  it("fecha o mês depois da pergunta e reabre com motivo", async () => {
    server.routes["GET /finance/settings"] = { currency: "BRL", closed_through: "2026-11-30", currency_locked: true };
    server.routes["GET /finance/closings"] = [{ id: 1, through: "2026-11-30", entries: 12, ledger_sha256: "abc123", closed_by_name: "Admin Demo", created_at: "2026-12-01T12:00:00Z", reopened_at: null, reopen_reason: null }];
    server.routes["POST /finance/closings"] = refuse(409, "ledger_differs");
    server.routes["POST /finance/closings/reopen"] = {};
    show(MANAGER, "reports");
    expect(await screen.findByText(/^Fechado até/)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Fechar período" }));
    expect(await screen.findByText("O livro tem diferenças. Resolva antes de fechar.")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Reabrir último período" }));
    change("Motivo", "Faltou um recibo");
    fireEvent.click(screen.getByRole("button", { name: "Reabrir último período" }));
    await waitFor(() => expect(sent("POST /finance/closings/reopen")[0].body).toEqual({ reason: "Faltou um recibo" }));
  });

  it("diz no recibo que não é nota fiscal", async () => {
    server.routes["GET /finance/charges/5"] = { ...charge, entries: [entry(2, "receipt", 15000, { method: "pix", receipt_number: 3, refundable: 15000 })] };
    server.routes["GET /finance/entries/2/receipt"] = {
      number: 3, institution_name: "Clínica Demo", currency: "BRL", payer_name: "Ana Fictícia", amount: 15000, refunded: 4000, method: "pix",
      occurred_on: "2026-12-30", charge_number: 12, lines: charge.lines, issued_by: "Recepção Demo",
    };
    show(DESK, "charges");
    fireEvent.click(await screen.findByRole("button", { name: "Abrir cobrança 12, de Ana Fictícia" }));
    fireEvent.click(await screen.findByRole("button", { name: "Ver recibo 3" }));
    expect(await screen.findByText(/Não é nota fiscal/)).toBeVisible();
    expect(screen.getByText(/40,00 já foram devolvidos/)).toBeVisible();
  });

  it("mostra a conta do repasse antes e manda de volta o total que a pessoa viu", async () => {
    server.routes["GET /finance/payouts/preview"] = {
      practitioner_id: 4, practitioner_name: "Psi Demo", through: "2026-12-30", total: 4500, without_rule: 2,
      items: [
        { line_id: 1, use_id: null, starts_at: "2026-12-29T13:00:00Z", service_name: "Sessão", patient_name: "Ana Fictícia", base_amount: 15000, percent: "60.00", amount: 9000 },
        { line_id: 2, use_id: null, starts_at: "2026-12-20T13:00:00Z", service_name: "Sessão", patient_name: "Bia Fictícia", base_amount: 0, percent: "60.00", amount: -4500 },
      ],
    };
    server.routes["POST /finance/payouts"] = refuse(409, "payout_changed");
    show(MANAGER, "bills");
    const section = (await screen.findByRole("heading", { name: "Repasse de quem atendeu" })).closest("section")!;
    await within(section).findAllByRole("option", { name: "Psi Demo" });
    expect(within(section).getAllByRole("option", { name: "Ex Demo (não atende mais)" })).toHaveLength(1);
    fireEvent.change(within(section).getAllByLabelText("Profissional")[0], { target: { value: "4" } });
    fireEvent.click(within(section).getByRole("button", { name: "Calcular" }));
    expect(await screen.findByText("O dinheiro deste atendimento voltou ao paciente.")).toBeVisible();
    expect(screen.getByText(/2 atendimentos pagos ficaram de fora/)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Gerar repasse" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/mudou desde o cálculo/);
    expect(sent("POST /finance/payouts")[0].body).toMatchObject({ practitioner_id: 4, expected_total: 4500 });
  });

  it("aponta a linha do extrato que não entrou e só liga o que alguém escolhe", async () => {
    server.routes["GET /finance/statement"] = [{
      id: 8, occurred_on: "2026-12-30", amount: 15000, description: "PIX RECEBIDO", account: "Banco A", status: "waiting", ignored_reason: null, entry_id: null,
      candidates: [{ entry_id: 2, occurred_on: "2026-12-30", kind: "receipt", method: "pix", party: "Ana Fictícia", days_apart: 0 }],
    }];
    server.routes["POST /finance/statement"] = refuse(422, "statement_date");
    server.routes["POST /finance/statement/8/match"] = {};
    show(MANAGER, "statement");
    expect(await screen.findByText(/Banco A/)).toBeVisible();
    change("Conta do banco (opcional)", "Banco B");
    // Banco brasileiro costuma exportar em Windows-1252: "descrição" chega como um byte por letra.
    const bytes = Uint8Array.from("data;valor;descrição", (letter) => letter.charCodeAt(0));
    const file = Object.assign(new File([bytes], "extrato.csv"), { arrayBuffer: () => Promise.resolve(bytes.buffer) });
    fireEvent.change(await screen.findByLabelText("Extrato do banco"), { target: { files: [file] } });
    expect((await screen.findByRole("alert")).textContent).toMatch(/data não reconhecida. Nada foi importado/);
    expect(sent("POST /finance/statement")[0].body).toEqual({ content: "data;valor;descrição", account: "Banco B" });
    expect(sent("POST /finance/statement/8/match")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Ligar PIX RECEBIDO ao lançamento de Ana Fictícia" }));
    await waitFor(() => expect(sent("POST /finance/statement/8/match")[0].body).toEqual({ entry_id: 2 }));
  });

  it("avisa quando o livro não confere e mostra o relatório do período", async () => {
    server.routes["GET /finance/problems"] = [{ kind: "charge_differs", id: 5 }];
    server.routes["GET /finance/report"] = (call: { params: Record<string, unknown> }) => ({
      currency: "BRL", ...call.params, charged: 15000, adjusted: 0, received: 11000, refunded: 4000, spent: 0, paid_out: 0, credit_held: 0, open: 4000, overdue: 4000, owed: 0,
      by_method: [{ key: "pix", label: null, amount: 11000 }], by_service: [{ key: "none", label: null, amount: 15000 }], by_month: [{ key: "2026-12", label: null, amount: 11000 }],
    });
    show(MANAGER, "reports");
    expect(await screen.findByText("Cobrança 5 com saldo diferente do histórico")).toBeVisible();
    expect(await screen.findByText("dezembro de 2026")).toBeVisible();
    expect(screen.getByText("Itens fora da tabela")).toBeVisible();
  });

  it("volta para a última página que existe quando a lista encolhe", async () => {
    const line = (id: number) => ({ id, occurred_on: "2026-12-30", amount: -id, description: `TARIFA ${id}`, account: "", status: "waiting", ignored_reason: null, entry_id: null, candidates: [] });
    let lines = Array.from({ length: 51 }, (_, index) => line(index + 1));
    server.routes["GET /finance/statement"] = (call: { params: { offset?: number; limit?: number } }) => listed(lines.slice(call.params.offset ?? 0, (call.params.offset ?? 0) + (call.params.limit ?? 50)), lines.length);
    server.routes["POST /finance/statement/51/ignore"] = () => { lines = lines.slice(0, 50); return {}; };
    show(MANAGER, "statement");
    fireEvent.click(await screen.findByRole("button", { name: "Próxima" }));
    fireEvent.click(await screen.findByRole("button", { name: "Deixar de lado: TARIFA 51" }));
    const form = screen.getByRole("form", { name: /TARIFA 51/ });
    fireEvent.change(within(form).getByLabelText("Motivo"), { target: { value: "Tarifa do banco" } });
    fireEvent.click(within(form).getByRole("button", { name: "Deixar de lado" }));
    expect(await screen.findByText("TARIFA 50")).toBeVisible();
  });

  it("avisa que trocar a moeda apaga os preços e só troca depois do sim", async () => {
    server.routes["GET /finance/settings"] = { currency: "BRL", closed_through: null, currency_locked: false };
    server.routes["PUT /finance/settings"] = { currency: "EUR", closed_through: null, currency_locked: false };
    show(MANAGER, "prices");
    change(await screen.findByLabelText("Moeda").then(() => "Moeda"), "EUR");
    expect(sent("PUT /finance/settings")).toHaveLength(0);
    expect(screen.getByText(/apaga os preços e o extrato já trazido/)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Trocar a moeda" }));
    await waitFor(() => expect(sent("PUT /finance/settings")[0].body).toEqual({ currency: "EUR" }));
  });

  it("não deixa trocar a moeda depois do primeiro lançamento", async () => {
    show(MANAGER, "prices");
    expect(await screen.findByLabelText("Moeda")).toBeDisabled();
  });
});
