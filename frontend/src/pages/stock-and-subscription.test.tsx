import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import PlatformBilling from "../components/billing/PlatformBilling";
import SubscriptionPanel from "../components/billing/SubscriptionPanel";
import { refuse, sent, server, startServer } from "../test/httpServer";
import type { Subscription } from "../types/billing";
import SimulatedCheckout from "./SimulatedCheckout";
import Stock from "./Stock";

vi.mock("axios", async (original) => (await import("../test/httpServer")).fakeTransport(original));
const auth = vi.hoisted(() => ({ capabilities: [] as string[], refresh: vi.fn() }));
vi.mock("../context/AuthContext", async () => {
  const { testOrganization: organization } = await import("../test/organization");
  return { useAuth: () => ({ user: { id: 7, organization }, refresh: auth.refresh, can: (...wanted: string[]) => wanted.every((item) => auth.capabilities.includes(item)) }) };
});

function show(screenElement: ReactElement, path = "/", pattern = "*") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}><Routes><Route element={<p>Organização aberta</p>} path="/organization" /><Route element={<p>Página do fornecedor</p>} path="/simulated-checkout/:ref/aberta" /><Route element={screenElement} path={pattern} /></Routes></MemoryRouter>
    </QueryClientProvider>,
  );
}

const gloves = {
  id: 3, sku: "LUVA-M", name: "Luva M", unit: "caixa", minimum: 5, archived: false, available: 2, expired: 4, low: true,
  lots: [
    { id: 1, code: "A1", expires_on: "2026-12-01", quantity: 4, expired: true },
    { id: 2, code: "B2", expires_on: "2027-12-01", quantity: 2, expired: false },
    { id: 3, code: "C3", expires_on: null, quantity: 0, expired: false },
  ],
};
const option = (id: number, plan: string, amount: number, more = {}) => ({ id, plan, interval: "month" as const, currency: "BRL", amount, trial_days: 14, retired: false, current: false, loses: [], over: [], ...more });
const none: Subscription = {
  provider: "simulated", subscription: null, waiting_checkout: null, trial_available: true, invoices: [],
  options: [option(1, "practice", 5000, { loses: ["pharmacy", "stock"], over: ["users"] }), option(2, "clinic", 15000), option(3, "clinic", 150000, { interval: "year" })],
};
const running: Subscription = {
  ...none, trial_available: false, options: [option(1, "practice", 5000), option(2, "clinic", 15000, { current: true })],
  subscription: { price: option(2, "clinic", 15000), pending_price: null, status: "active", period_end: "2027-01-30", cancelling: false, late_since: null, writes_until: null, synced_at: "2026-12-31T12:00:00Z" },
};

beforeEach(() => {
  vi.stubGlobal("confirm", () => true);
  auth.refresh.mockReset().mockResolvedValue(undefined);
  startServer({
    "GET /stock/items": [gloves],
    "GET /stock/movements": [{ id: 9, kind: "entry", quantity: 2, lot: "B2", reason: null, reverses_id: null, undone: false, author_name: "Farmácia Demo", created_at: "2026-12-30T12:00:00Z" }],
    "GET /subscription": none,
  });
});

describe("estoque de insumos", () => {
  it("deixa quem usa só retirar e avisa do que venceu", async () => {
    auth.capabilities = ["stock.use"];
    server.routes["POST /stock/items/3/exits"] = refuse(409, "not_enough");
    show(<Stock />);
    expect(await screen.findByText("4 vencido(s)")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Novo item" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Luva M" }));
    const dialog = screen.getByRole("dialog", { name: "Luva M" });
    expect(within(dialog).queryByRole("tab")).toBeNull();
    expect(within(dialog).getByText(/Venceu em/)).toBeVisible();
    expect(within(dialog).queryByText("C3")).toBeNull();
    expect(await within(dialog).findByText("Entrada, lote B2")).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: /Desfazer/ })).toBeNull();
    fireEvent.change(within(dialog).getByLabelText("Quantidade"), { target: { value: "3" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Registrar retirada" }));
    expect((await within(dialog).findByRole("alert")).textContent).toBe("Não há essa quantidade disponível.");
    expect(sent("POST /stock/items/3/exits")[0].body).toEqual({ quantity: 3, reason: null });
  });

  it("registra entrada, contagem e correção com motivo", async () => {
    auth.capabilities = ["stock.use", "stock.manage"];
    server.routes["POST /stock/items/3/entries"] = { ...gloves, available: 12, low: false };
    server.routes["POST /stock/items/3/counts"] = { ...gloves, available: 1 };
    server.routes["POST /stock/movements/9/undo"] = { ...gloves, available: 0 };
    show(<Stock />);
    fireEvent.click(await screen.findByRole("button", { name: "Luva M" }));
    const dialog = screen.getByRole("dialog", { name: "Luva M" });
    const type = (label: string, value: string) => fireEvent.change(within(dialog).getByLabelText(label), { target: { value } });
    fireEvent.click(within(dialog).getByRole("tab", { name: "Entrada" }));
    type("Lote", "D4"); type("Quantidade", "10");
    fireEvent.click(within(dialog).getByRole("button", { name: "Registrar entrada" }));
    expect(await within(dialog).findByText("12 caixa")).toBeVisible();
    expect(sent("POST /stock/items/3/entries")[0].body).toEqual({ lot: "D4", expires_on: null, quantity: 10 });
    expect(sent("POST /stock/items/3/entries")[0].headers["Idempotency-Key"]).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("tab", { name: "Contagem" }));
    // Lote zerado pode ser contado: pode haver algo na prateleira.
    type("Lote", "3"); type("Quantidade contada", "0"); type("Motivo", "Inventário");
    fireEvent.click(within(dialog).getByRole("button", { name: "Registrar contagem" }));
    await waitFor(() => expect(sent("POST /stock/items/3/counts")[0].body).toEqual({ lot_id: 3, counted: 0, reason: "Inventário" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Desfazer: Entrada, lote B2, +2" }));
    const form = within(dialog).getByRole("form", { name: /^Desfazer/ });
    fireEvent.change(within(form).getByLabelText("Motivo"), { target: { value: "Lote errado" } });
    fireEvent.click(within(form).getByRole("button", { name: "Desfazer" }));
    expect(await within(dialog).findByText("0 caixa")).toBeVisible();
    expect(sent("POST /stock/movements/9/undo")[0].body).toEqual({ reason: "Lote errado" });
  });
});

describe("assinatura do Prescripta", () => {
  it("diz o que muda antes de assinar e leva à página de pagamento", async () => {
    server.routes["POST /subscription/checkouts"] = { url: "/simulated-checkout/x/aberta" };
    show(<SubscriptionPanel />);
    expect(await screen.findByText("Pagamento simulado")).toBeVisible();
    expect(screen.getByText("Deixa de mostrar: Farmácia clínica e Estoque de insumos")).toBeVisible();
    expect(screen.getByText(/passa do limite deste plano: Pessoas/)).toBeVisible();
    fireEvent.click(screen.getByLabelText("Anual"));
    fireEvent.click(screen.getByRole("button", { name: /1\.500,00 por ano/ }));
    expect(await screen.findByText("Página do fornecedor")).toBeVisible();
    expect(sent("POST /subscription/checkouts")[0].body).toEqual({ price_id: 3 });
  });

  it("troca, cancela e volta atrás sem perder o menu", async () => {
    let state = running;
    const becomes = (next: Partial<Subscription["subscription"]>) => () => (state = { ...running, subscription: { ...running.subscription!, ...next } });
    server.routes["GET /subscription"] = () => state;
    server.routes["POST /subscription/change"] = becomes({ pending_price: option(1, "practice", 5000) });
    server.routes["POST /subscription/cancel"] = becomes({ cancelling: true });
    server.routes["POST /subscription/resume"] = becomes({});
    show(<SubscriptionPanel />);
    fireEvent.click(await screen.findByRole("button", { name: /^Trocar: Consultório/ }));
    expect(await screen.findByText(/^Muda para Consultório em/)).toBeVisible();
    expect(auth.refresh).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByRole("button", { name: "Cancelar assinatura" }));
    expect(await screen.findByText("Termina em 30 de janeiro de 2027 e não renova")).toBeVisible();
    expect(screen.getByRole("button", { name: /^Trocar: Consultório/ })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Manter a assinatura" }));
    expect(await screen.findByText("Renova em 30 de janeiro de 2027")).toBeVisible();
  });

  it("explica até quando dá para trabalhar com pagamento atrasado", async () => {
    server.routes["GET /subscription"] = { ...running, subscription: { ...running.subscription!, status: "past_due", late_since: "2026-12-30", writes_until: "2027-01-09" } };
    show(<SubscriptionPanel />);
    expect(await screen.findByText(/normalmente até 9 de janeiro de 2027/)).toBeVisible();
  });

  it("não oferece contratação quando ela está desligada", async () => {
    server.routes["GET /subscription"] = { ...none, provider: "off" };
    show(<SubscriptionPanel />);
    expect(await screen.findByText(/não está ligada nesta instalação/)).toBeVisible();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("simula recusa e aprovação sem pedir dado nenhum", async () => {
    server.routes["GET /subscription/simulator/cs_1"] = { status: "open", plan: "clinic", interval: "month", currency: "BRL", amount: 15000, trial_days: 0 };
    server.routes["POST /subscription/simulator/cs_1"] = (call: { body: { outcome: string } }) => (call.body.outcome === "paid" ? { received: true } : refuse(402, "payment_declined"));
    show(<SimulatedCheckout />, "/simulated-checkout/cs_1", "/simulated-checkout/:reference");
    expect(await screen.findByText("Isto é uma simulação")).toBeVisible();
    expect(screen.queryByRole("textbox")).toBeNull();
    fireEvent.click(await screen.findByRole("button", { name: "Simular pagamento recusado" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/Nada foi cobrado/);
    fireEvent.click(screen.getByRole("button", { name: "Simular pagamento aprovado" }));
    expect(await screen.findByText("Organização aberta")).toBeVisible();
    expect(auth.refresh).toHaveBeenCalled();
  });
});

describe("console de assinaturas", () => {
  it("cria preço, confere com o fornecedor e mostra o aviso que não valeu", async () => {
    startServer({
      "GET /platform/billing/prices": [option(2, "clinic", 15000), { ...option(9, "practice", 100), retired: true }],
      "GET /platform/billing/subscriptions": [{ institution_id: "clinica-b", institution_name: "Clínica B", price: option(2, "clinic", 15000), status: "past_due", period_end: "2027-01-30", cancelling: false }],
      "GET /platform/billing/events": [{ id: 1, provider: "simulated", kind: "subscription.updated", attempts: 1, repeats: 2, problem: "unknown_price", received_at: "2026-12-31T12:00:00Z", handled_at: "2026-12-31T12:00:01Z" }],
      "POST /platform/billing/prices": option(4, "clinic", 9990),
      "POST /platform/billing/reconcile": { checked: 1, changed: 1, unavailable: 0 },
      "POST /platform/billing/simulator/clinica-b/advance": { received: true },
    });
    show(<PlatformBilling plans={[{ code: "clinic", modules: [], limits: {} }]} />);
    expect(await screen.findByText("Preço desconhecido")).toBeVisible();
    expect(screen.getByText("Repetido 2 vezes")).toBeVisible();
    expect(screen.queryByText(/1,00 por mês/)).toBeNull();
    fireEvent.change(screen.getByLabelText("Valor"), { target: { value: "99,90" } });
    fireEvent.click(screen.getByRole("button", { name: "Criar preço" }));
    await waitFor(() => expect(sent("POST /platform/billing/prices")[0].body).toEqual({ plan: "clinic", interval: "month", currency: "BRL", amount: 9990, trial_days: 0 }));
    fireEvent.click(screen.getByRole("button", { name: "Conferir com o fornecedor" }));
    expect(await screen.findByText("Conferidas: 1. Mudaram: 1. Sem resposta: 0.")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Virar período, recusado: Clínica B" }));
    await waitFor(() => expect(sent("POST /platform/billing/simulator/clinica-b/advance")[0].body).toEqual({ outcome: "declined" }));
  });
});
