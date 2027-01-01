import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import type { DecisionOverrideItem } from "../types/prescription";
import OverrideReviews from "./OverrideReviews";

const api = vi.hoisted(() => ({ fetchDecisionOverrides: vi.fn(), reviewDecisionOverride: vi.fn() }));
vi.mock("../services/api", () => api);

const item: DecisionOverrideItem = {
  id: 7, status: "pending_second_review", mine: false, requested_by: "Médica Exemplo", requested_at: "2027-01-02T12:00:00Z",
  reason: "Sem alternativa registrada para este caso fictício.", patient_id: 3, patient_name: "Ana Exemplo",
  medication_name: "Dipirona", risk_level: "moderado", findings: ["Função renal a confirmar"], review_note: null,
};

function open() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><OverrideReviews /></QueryClientProvider>);
}

beforeEach(() => { vi.resetAllMocks(); });

it("só libera a resposta depois da nota, e envia a decisão escolhida", async () => {
  api.fetchDecisionOverrides.mockResolvedValue([item]);
  api.reviewDecisionOverride.mockResolvedValue({});
  open();
  const card = within(await screen.findByRole("article", { name: "Ana Exemplo, Dipirona" }));
  expect(card.getByText("Função renal a confirmar")).toBeVisible();
  expect(card.getByText(item.reason)).toBeVisible();
  const reject = card.getByRole("button", { name: "Recusar exceção" });
  expect(reject).toBeDisabled();
  fireEvent.change(card.getByRole("textbox"), { target: { value: "curta" } });
  expect(reject).toBeDisabled();
  fireEvent.change(card.getByRole("textbox"), { target: { value: "avaliação completa" } });
  fireEvent.click(reject);
  await waitFor(() => expect(api.reviewDecisionOverride).toHaveBeenCalledWith(7, "rejected", "avaliação completa"));
});

it("quem pediu vê a resposta e não recebe botão para aprovar o próprio pedido", async () => {
  api.fetchDecisionOverrides.mockResolvedValue([{ ...item, mine: true, status: "rejected", review_note: "Ajustar a dose antes." }]);
  open();
  expect(await screen.findByText("Ajustar a dose antes.")).toBeVisible();
  expect(screen.getByText(/Rejeitado/)).toBeVisible();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

it("diz quando não carregou, em vez de parecer que não há pedido", async () => {
  api.fetchDecisionOverrides.mockRejectedValue(new Error("falhou"));
  open();
  expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar as exceções");
});

it("quando outra pessoa respondeu antes, diz isso mesmo depois de o pedido sair da lista", async () => {
  api.fetchDecisionOverrides.mockResolvedValueOnce([item]).mockResolvedValue([]);
  api.reviewDecisionOverride.mockRejectedValue(new Error("409"));
  open();
  const card = within(await screen.findByRole("article"));
  fireEvent.change(card.getByRole("textbox"), { target: { value: "avaliação completa" } });
  fireEvent.click(card.getByRole("button", { name: "Aprovar exceção" }));
  await waitFor(() => expect(screen.queryByRole("article")).not.toBeInTheDocument());
  expect(screen.getByRole("alert")).toHaveTextContent("Ana Exemplo");
});
