import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";

import { fakeTransport, refuse, sent, server, startServer } from "../test/httpServer";
import { testOrganization } from "../test/organization";
import Today from "./Today";

const auth = vi.hoisted(() => ({ held: [] as string[], modules: null as string[] | null }));
vi.mock("axios", (original) => fakeTransport(original));
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({
  can: (...names: string[]) => names.every((name) => auth.held.includes(name)),
  canAny: (...names: string[]) => names.some((name) => auth.held.includes(name)),
  user: { id: 4, organization: { ...testOrganization, modules: auth.modules ?? testOrganization.modules } },
}) }));

const person = (id: number, name: string) => ({ id, name });
const visit = (id: number, status: string, starts_at: string, name: string) => ({
  id, status, starts_at, ends_at: starts_at, patient: person(id, name), practitioner: person(4, "Eu"),
  location: { id: 1, name: "Sede", timezone: "America/Sao_Paulo" }, service: { id: 1, name: "Consulta" }, resource: null, encounter: null, series: null,
});
const show = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><Today /></MemoryRouter></QueryClientProvider>);

beforeEach(() => {
  vi.setSystemTime("2027-01-05T01:30:00Z");
  auth.held = ["schedule.read_own", "record.read", "record.write"];
  auth.modules = null;
  startServer({
    "GET /clinic/appointments": [
      visit(1, "completed", "2027-01-04T12:00:00Z", "Já Atendido"), visit(2, "checked_in", "2027-01-04T13:00:00Z", "Na Espera"),
      visit(3, "cancelled", "2027-01-04T14:00:00Z", "Desistiu"), visit(4, "scheduled", "2027-01-04T15:00:00Z", "Por Vir"),
    ],
    "GET /records": [{ id: 9 }, { id: 10 }],
  });
});

it("mostra quem falta atender hoje, no dia da clínica, e os rascunhos por assinar", async () => {
  show();
  const list = await screen.findByRole("list", { name: "Ainda hoje" });
  expect(within(list).getAllByRole("listitem")).toHaveLength(2);
  expect(list).toHaveTextContent(/10:00.*Na Espera.*12:00.*Por Vir/);
  // Em São Paulo ainda é dia 4, embora o relógio UTC já esteja no dia 5.
  expect(sent("GET /clinic/appointments")[0].params).toEqual({ starts_from: "2027-01-04T03:00:00.000Z", starts_until: "2027-01-05T03:00:00.000Z", practitioner_id: 4 });
  expect(await screen.findByRole("link", { name: "2 registros esperam sua assinatura" })).toHaveAttribute("href", "/records");
});

it("dia livre é dito; falha não parece dia livre", async () => {
  server.routes["GET /clinic/appointments"] = [];
  show();
  expect(await screen.findByText("Nenhum atendimento até o fim do dia.")).toBeInTheDocument();
});

it("falha ao ler a agenda não parece dia livre", async () => {
  server.routes["GET /clinic/appointments"] = refuse(500, "x");
  show();
  expect(await screen.findByText("Não foi possível ler a agenda de hoje.")).toBeInTheDocument();
  expect(screen.queryByText(/Nenhum atendimento/)).toBeNull();
});

it("quem não atende, ou sem o módulo, não vê nem pergunta", async () => {
  auth.held = ["audit.read"];
  const { container } = show();
  await waitFor(() => expect(container).toBeEmptyDOMElement());
  expect(server.calls).toHaveLength(0);
});

it("quem não atende por horário só vê o cartão quando há registro por assinar", async () => {
  auth.held = ["record.read", "record.write"];
  const { unmount } = show();
  expect(await screen.findByRole("link", { name: "2 registros esperam sua assinatura" })).toBeInTheDocument();
  unmount();
  server.routes["GET /records"] = [];
  show();
  await waitFor(() => expect(sent("GET /records")).toHaveLength(2));
  expect(screen.queryByRole("heading", { name: "Ainda hoje" })).toBeNull();
});
