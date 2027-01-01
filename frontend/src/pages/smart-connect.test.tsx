import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";

import { selectLocale } from "../i18n";
import SmartConnect from "./SmartConnect";

const calls = vi.hoisted(() => ({ issuers: vi.fn(), start: vi.fn(), finish: vi.fn() }));
vi.mock("../services/connections", () => ({ fetchSmartIssuers: calls.issuers, startSmart: calls.start, finishSmart: calls.finish }));

const SERVER = "https://prontuario.example/fhir";
const leave = vi.fn();
const Where = () => <p>{`em ${useLocation().pathname}${useLocation().search}`}</p>;

function open(query: string) {
  render(
    <StrictMode>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={[`/connect/smart${query}`]}>
          <Where />
          <Routes><Route element={<SmartConnect leave={leave} />} path="/connect/smart" /><Route element={<p>Importações</p>} path="/clinical-imports" /></Routes>
        </MemoryRouter>
      </QueryClientProvider>
    </StrictMode>,
  );
}

beforeEach(async () => {
  await selectLocale("pt-BR");
  vi.clearAllMocks();
  calls.issuers.mockResolvedValue([SERVER]);
});

it("leaves only after consent, to the address the server built", async () => {
  calls.start.mockResolvedValue(`${SERVER}/authorize?x=1`);
  open(`?iss=${encodeURIComponent(`${SERVER}/`)}&launch=abc`);
  const consent = await screen.findByRole("checkbox");
  expect(consent).toBeRequired();
  fireEvent.click(consent);
  fireEvent.change(screen.getByLabelText("Finalidade"), { target: { value: "Teste fictício" } });
  fireEvent.change(screen.getByLabelText("Autorizado por"), { target: { value: "Eva Fictícia" } });
  fireEvent.click(screen.getByRole("button", { name: "Ir ao outro prontuário" }));
  await waitFor(() => expect(leave.mock.calls[0][0]).toBe(`${SERVER}/authorize?x=1`));
  expect(calls.start).toHaveBeenCalledWith({ issuer: SERVER, launch: "abc", purpose: "Teste fictício", authorized_by: "Eva Fictícia", consent_confirmed: true });
});

it("uses the returned code once and takes it out of the address", async () => {
  calls.finish.mockResolvedValue({ id: 1 });
  open("?code=segredo&state=estado");
  expect(await screen.findByText("Importações")).toBeVisible();
  expect(calls.finish).toHaveBeenCalledTimes(1);
  expect(calls.finish).toHaveBeenCalledWith("segredo", "estado");
  expect(screen.getByText("em /clinical-imports")).toBeVisible();
});

it("explains a refused return without showing the code", async () => {
  calls.finish.mockRejectedValue(new Error("x"));
  open("?code=segredo&state=estado");
  expect(await screen.findByText("Não foi possível concluir. Comece de novo.")).toBeVisible();
  expect(screen.getByText("em /connect/smart")).toBeVisible();
});

it.each([["?iss=https%3A%2F%2Foutro.example", "não está na lista"], ["?error=access_denied", "não autorizou"]])("says what happened with %s", async (query, text) => {
  open(query);
  expect(await screen.findByText(new RegExp(text))).toBeVisible();
});
