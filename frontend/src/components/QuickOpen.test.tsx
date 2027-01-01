import { QueryClientProvider, QueryClient } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";

import { useUnsavedWork } from "../hooks/useUnsavedWork";
import { testOrganization } from "../test/organization";
import QuickOpen from "./QuickOpen";
import { listed } from "../test/listed";

const mocks = vi.hoisted(() => ({ useAuth: vi.fn(), fetchPatients: vi.fn() }));
vi.mock("../context/AuthContext", () => ({ useAuth: mocks.useAuth }));
vi.mock("../services/api", () => ({ fetchPatients: mocks.fetchPatients }));

const Here = () => <output>{useLocation().pathname}</output>;

function show(capabilities: string[], organization = testOrganization, extra: ReactNode = null) {
  mocks.useAuth.mockReturnValue({
    user: { organization },
    can: (...wanted: string[]) => wanted.every((item) => capabilities.includes(item)),
    canAny: (...wanted: string[]) => wanted.some((item) => capabilities.includes(item)),
  });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter><QuickOpen /><Here />{extra}</MemoryRouter>
    </QueryClientProvider>,
  );
}

const open = () => fireEvent.keyDown(window, { key: "k", ctrlKey: true });
const names = () => screen.queryAllByRole("option").map((item) => item.textContent);

beforeEach(() => {
  mocks.fetchPatients.mockReset().mockResolvedValue(listed({ id: 7, name: "Élida Ficticia" }, { id: 8, name: "Bruno Ficticio" }));
});

it("só oferece o que a pessoa pode abrir, e não pede pacientes por quem não pode lê-los", async () => {
  show(["medication.read", "report.read"]);
  open();
  expect(names()).toContain("Medicamentos");
  expect(names()).not.toContain("Pacientes");
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "elida" } });
  expect(await screen.findByText("Nada encontrado.")).toBeInTheDocument();
  expect(mocks.fetchPatients).not.toHaveBeenCalled();
});

it("módulo desligado some também daqui", () => {
  show(["medication.read", "patient.read"], { ...testOrganization, modules: ["medication_safety"] });
  open();
  expect(names()).toContain("Medicamentos");
  expect(names()).not.toContain("Pacientes");
});

it("acha paciente sem acento e abre com o teclado", async () => {
  show(["patient.read", "medication.read"]);
  open();
  const field = screen.getByRole("combobox", { name: "Ir para" });
  // Sem nada escrito, nenhum nome de paciente é pedido nem aparece na tela.
  expect(mocks.fetchPatients).not.toHaveBeenCalled();
  expect(names().join()).not.toContain("Ficticia");
  fireEvent.change(field, { target: { value: "elida" } });
  const found = await screen.findByRole("option", { name: /Élida Ficticia/ });
  expect(mocks.fetchPatients).toHaveBeenCalledWith(expect.objectContaining({ q: "elida" }));
  expect(found).toHaveAttribute("aria-selected", "true");
  expect(field).toHaveAttribute("aria-activedescendant", found.id);
  fireEvent.keyDown(field, { key: "Enter" });
  expect(screen.getByRole("status")).toHaveTextContent("/patients/7");
  expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
});

it("as setas dão a volta e o texto não fica para a próxima vez", () => {
  show(["medication.read"]);
  open();
  const field = screen.getByRole("combobox");
  const options = screen.getAllByRole("option");
  fireEvent.keyDown(field, { key: "ArrowUp" });
  expect(options.at(-1)).toHaveAttribute("aria-selected", "true");
  fireEvent.keyDown(field, { key: "ArrowDown" });
  expect(options[0]).toHaveAttribute("aria-selected", "true");
  fireEvent.change(field, { target: { value: "medic" } });
  fireEvent.click(screen.getByRole("button", { name: "Fechar" }));
  open();
  expect(screen.getByRole("combobox")).toHaveValue("");
});

it.each([
  ["salva antes de sair", () => Promise.resolve(), "/medications"],
  ["fica se não conseguir salvar", () => Promise.reject(new Error("sem rede")), "/"],
  ["fica se a pessoa não quiser perder o texto", undefined, "/"],
])("com texto por salvar: %s", async (_, store, ends) => {
  vi.spyOn(window, "confirm").mockReturnValue(false);
  const save = store && vi.fn(store);
  const Writing = () => { useUnsavedWork(true, save); return null; };
  show(["medication.read"], testOrganization, <Writing />);
  open();
  fireEvent.click(screen.getByRole("option", { name: "Medicamentos" }));
  if (save) await waitFor(() => expect(save).toHaveBeenCalledOnce());
  else expect(window.confirm).toHaveBeenCalledOnce();
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(ends));
});

it("na demonstração, um link que só muda o que vem depois do # também pergunta", () => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  const Writing = () => { useUnsavedWork(true); return <a href="#/medications">sair</a>; };
  show(["medication.read"], testOrganization, <Writing />);
  expect(fireEvent.click(screen.getByText("sair"))).toBe(false);
  expect(confirm).toHaveBeenCalledOnce();
});
