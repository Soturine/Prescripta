import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { refuse, sent, server, startServer } from "../test/httpServer";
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
      id: 8, occurred_on: "2026-12-30", amount: 15000, description: "PIX RECEBIDO", status: "waiting", ignored_reason: null, entry_id: null,
      candidates: [{ entry_id: 2, occurred_on: "2026-12-30", kind: "receipt", method: "pix", party: "Ana Fictícia", days_apart: 0 }],
    }];
    server.routes["POST /finance/statement"] = refuse(422, "statement_date");
    server.routes["POST /finance/statement/8/match"] = {};
    show(MANAGER, "statement");
    const file = Object.assign(new File(["data;valor"], "extrato.csv"), { text: () => Promise.resolve("data;valor") });
    fireEvent.change(await screen.findByLabelText("Extrato do banco"), { target: { files: [file] } });
    expect((await screen.findByRole("alert")).textContent).toMatch(/data não reconhecida. Nada foi importado/);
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

  it("não deixa trocar a moeda depois do primeiro lançamento", async () => {
    show(MANAGER, "prices");
    expect(await screen.findByLabelText("Moeda")).toBeDisabled();
  });
});
