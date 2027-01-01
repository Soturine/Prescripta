import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { fakeTransport, refuse, sent, server, startServer } from "../test/httpServer";
import Connections from "./Connections";

vi.mock("axios", (original) => fakeTransport(original));
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ can: () => true }) }));

const connection = {
  id: 1, name: "Prontuário Simulado", purpose: "Teste", scopes: ["user/Patient.rs", "import/Bundle.c"], status: "active", owner: "Ana Fictícia",
  mine: false, created_at: "2027-01-04T12:00:00Z", expires_at: "2027-02-04T12:00:00Z", last_used_at: null,
};
const webhook = { connection_id: 1, url: "https://ehr.example.org/avisos", events: ["patient.changed"], created_at: "2027-01-04T12:00:00Z", paused_at: null };
const delivery = { message_id: "msg_1", event: "patient.changed", status: "pending", attempts: 2, response_code: 500, problem: "refused", created_at: "2027-01-04T12:00:00Z", finished_at: null, next_attempt_at: "2027-01-04T12:05:00Z" };

const show = (everyone = true) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Connections everyone={everyone} /></QueryClientProvider>);

beforeEach(() => startServer({
  "GET /connections": [connection, { ...connection, id: 2, name: "Encerrada", status: "revoked" }],
  "GET /connections/webhooks": { hosts: ["ehr.example.org"], webhooks: [] },
}));

it("sem endereço liberado por quem opera, não oferece avisos", async () => {
  server.routes["GET /connections/webhooks"] = { hosts: [], webhooks: [] };
  show();
  await screen.findByText("Prontuário Simulado");
  await waitFor(() => expect(sent("GET /connections/webhooks")).toHaveLength(1));
  expect(screen.queryByRole("button", { name: /avisos/i })).toBeNull();
});

it("fora da administração nem pergunta ao servidor", async () => {
  server.routes["GET /connections"] = [{ ...connection, mine: true }];
  show(false);
  await screen.findByText("Prontuário Simulado");
  expect(sent("GET /connections/webhooks")).toHaveLength(0);
});

it("liga os avisos, mostra o segredo uma vez e explica a recusa do endereço", async () => {
  server.routes["PUT /connections/1/webhook"] = refuse(422, "address_not_allowed");
  show();
  const start = await screen.findByRole("button", { name: "Enviar avisos a Prontuário Simulado" });
  // Conexão encerrada não recebe aviso.
  expect(screen.getAllByRole("button", { name: /^Enviar avisos a/ })).toHaveLength(1);
  fireEvent.click(start);
  expect(screen.getByText(/ehr\.example\.org/)).toBeInTheDocument();
  const address = screen.getByLabelText("Endereço que recebe os avisos");
  fireEvent.change(address, { target: { value: "https://outro.example/avisos" } });
  fireEvent.click(screen.getByRole("checkbox", { name: /Um envio desta conexão foi revisado/ }));
  fireEvent.click(screen.getByRole("button", { name: "Salvar avisos" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("não foi liberado");

  server.routes["PUT /connections/1/webhook"] = { webhook, secret: "whsec_exemplo" };
  server.routes["GET /connections/webhooks"] = { hosts: ["ehr.example.org"], webhooks: [webhook] };
  fireEvent.change(address, { target: { value: webhook.url } });
  fireEvent.click(screen.getByRole("button", { name: "Salvar avisos" }));
  expect(await screen.findByLabelText("Segredo da assinatura")).toHaveValue("whsec_exemplo");
  expect(sent("PUT /connections/1/webhook").at(-1)!.body).toEqual({ url: webhook.url, events: ["patient.changed"] });
});

it("mostra a pausa, o motivo da última falha e como retomar", async () => {
  server.routes["GET /connections/webhooks"] = { hosts: ["ehr.example.org"], webhooks: [{ ...webhook, paused_at: "2027-01-04T12:00:00Z" }] };
  server.routes["GET /connections/1/webhook/deliveries"] = [delivery];
  server.routes["POST /connections/1/webhook/resume"] = webhook;
  show();
  expect(await screen.findByText("Pausados")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Ver envios para Prontuário Simulado" }));
  const row = (await screen.findByText("Um paciente mudou")).closest("li")!;
  expect(within(row).getByText(/Esperando nova tentativa/)).toBeInTheDocument();
  expect(row).toHaveTextContent("O outro sistema respondeu 500");
  fireEvent.click(screen.getByRole("button", { name: "Retomar avisos para Prontuário Simulado" }));
  await waitFor(() => expect(sent("POST /connections/1/webhook/resume")).toHaveLength(1));
});

it("pede confirmação antes de retirar", async () => {
  const ask = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  server.routes["GET /connections/webhooks"] = { hosts: [], webhooks: [webhook] };
  server.routes["DELETE /connections/1/webhook"] = null;
  show();
  const remove = await screen.findByRole("button", { name: "Retirar avisos para Prontuário Simulado" });
  fireEvent.click(remove);
  expect(sent("DELETE /connections/1/webhook")).toHaveLength(0);
  fireEvent.click(remove);
  await waitFor(() => expect(sent("DELETE /connections/1/webhook")).toHaveLength(1));
  expect(ask).toHaveBeenCalledTimes(2);
});
