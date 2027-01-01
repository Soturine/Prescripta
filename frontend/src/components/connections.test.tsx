import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { selectLocale } from "../i18n";
import type { Connection } from "../services/connections";
import Connections from "./Connections";

const calls = vi.hoisted(() => ({ list: vi.fn(), request: vi.fn(), approve: vi.fn(), revoke: vi.fn(), held: [] as string[] }));
vi.mock("../services/connections", async (original) => ({
  ...(await original<object>()), fetchConnections: calls.list, requestConnection: calls.request, approveConnection: calls.approve, revokeConnection: calls.revoke,
  fetchWebhooks: () => Promise.resolve({ hosts: [], webhooks: [] }),
}));
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ can: (name: string) => calls.held.includes(name) }) }));

const base: Connection = {
  id: 1, name: "Prontuário Simulado", purpose: "Teste", scopes: ["user/Patient.rs"], status: "waiting", owner: "Ana Fictícia", mine: true,
  created_at: "2027-01-04T12:00:00Z", expires_at: "2027-02-04T12:00:00Z", last_used_at: null,
};
const show = (everyone = false) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Connections everyone={everyone} /></QueryClientProvider>);

describe("Connections", () => {
  beforeEach(async () => {
    await selectLocale("pt-BR");
    vi.clearAllMocks();
    calls.held = ["patient.read"];
    calls.list.mockResolvedValue([base, { ...base, id: 2, name: "De outra pessoa", mine: false, status: "active" }, { ...base, id: 3, name: "Antiga", status: "revoked" }]);
  });

  it("offers only what the person can do and shows the code once", async () => {
    calls.request.mockResolvedValue({ connection: base, token: "pcx_exemplo" });
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Pedir conexão" }));
    expect(screen.getAllByRole("checkbox")).toHaveLength(4);
    expect(screen.getByRole("button", { name: "Enviar pedido" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Nome do outro sistema"), { target: { value: "Laboratório" } });
    fireEvent.change(screen.getByLabelText("Para que serve"), { target: { value: "Teste fictício" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "Ler alergias" }));
    fireEvent.click(screen.getByRole("button", { name: "Enviar pedido" }));
    expect(await screen.findByLabelText("Código de acesso")).toHaveValue("pcx_exemplo");
    expect(calls.request.mock.calls[0][0]).toEqual({ name: "Laboratório", purpose: "Teste fictício", scopes: ["user/AllergyIntolerance.rs"], days: 90 });
  });

  it("shows only the own connections, without approval, outside the administration", async () => {
    show();
    const mine = (await screen.findByText("Prontuário Simulado")).closest("li")!;
    expect(screen.queryByText("De outra pessoa")).toBeNull();
    expect(screen.queryByRole("button", { name: /^Aprovar/ })).toBeNull();
    expect(within(mine).getByText("Aguardando aprovação")).toBeVisible();
    expect(within(screen.getByText("Antiga").closest("li")!).queryByRole("button")).toBeNull();
  });

  it("lets the administration approve and end, asking before ending", async () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    calls.approve.mockResolvedValue(base);
    calls.revoke.mockRejectedValue(new Error("x"));
    show(true);
    fireEvent.click(await screen.findByRole("button", { name: "Aprovar Prontuário Simulado" }));
    await waitFor(() => expect(calls.approve.mock.calls[0][0]).toBe(1));
    expect(screen.queryByRole("button", { name: "Pedir conexão" })).toBeNull();
    const end = screen.getByRole("button", { name: "Encerrar De outra pessoa" });
    fireEvent.click(end);
    expect(calls.revoke).not.toHaveBeenCalled();
    fireEvent.click(end);
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível concluir");
    expect(ask).toHaveBeenCalledTimes(2);
  });

  it("has nothing to ask for when the person has no clinical access", async () => {
    calls.held = [];
    show();
    await screen.findByText("Prontuário Simulado");
    expect(screen.queryByRole("button", { name: "Pedir conexão" })).toBeNull();
  });
});
