import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import * as account from "../services/account";
import AccountSecurity from "./AccountSecurity";

vi.mock("../services/account", async (original) => ({
  ...(await original<typeof account>()),
  changePassword: vi.fn(),
  confirmMfaEnrollment: vi.fn(),
  disableMfa: vi.fn(),
  endOtherSessions: vi.fn(),
  fetchMfaStatus: vi.fn(),
  startMfaEnrollment: vi.fn(),
}));

// As conexões têm teste próprio.
vi.mock("../components/Connections", () => ({ default: () => null }));
vi.mock("../components/CalendarFeed", () => ({ default: () => <p>calendário</p> }));
vi.mock("../components/AccountIdentity", () => ({ EmailStatus: () => null, ExternalAccount: () => null }));
const modules: string[] = [];
const granted: string[] = [];
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ can: (wanted: string) => granted.includes(wanted), canAny: () => true, user: { organization: { modules } } }) }));

function show() {
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AccountSecurity /></QueryClientProvider>);
}

beforeEach(() => vi.clearAllMocks());

it("ativa o segundo fator e mostra os códigos de recuperação uma vez", async () => {
  vi.mocked(account.fetchMfaStatus).mockResolvedValueOnce({ enabled: false, recovery_codes_remaining: 0 }).mockResolvedValueOnce({ enabled: false, recovery_codes_remaining: 0 }).mockResolvedValue({ enabled: true, recovery_codes_remaining: 10 });
  vi.mocked(account.startMfaEnrollment).mockResolvedValue({ secret: "ABCDEFGH", otpauth_uri: "otpauth://totp/x" });
  vi.mocked(account.confirmMfaEnrollment).mockResolvedValue(["AAAA-BBBB-CCCC-DDDD"]);
  show();
  fireEvent.change(await screen.findByLabelText("Senha atual"), { target: { value: "segredo" } });
  fireEvent.click(screen.getByRole("button", { name: "Ativar segundo fator" }));
  expect(await screen.findByText("ABCD EFGH")).toBeVisible();
  fireEvent.change(screen.getByLabelText("Código de seis dígitos"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirmar código" }));
  expect(await screen.findByText("AAAA-BBBB-CCCC-DDDD")).toBeVisible();
  expect(await screen.findByText(/Restam 10 códigos/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Já guardei os códigos" }));
  expect(screen.queryByText("AAAA-BBBB-CCCC-DDDD")).toBeNull();
});

it("explica a recusa ao desativar e encerra outras sessões", async () => {
  vi.mocked(account.fetchMfaStatus).mockResolvedValue({ enabled: true, recovery_codes_remaining: 1 });
  vi.mocked(account.disableMfa).mockRejectedValue(new Error("rede"));
  vi.mocked(account.endOtherSessions).mockResolvedValue();
  show();
  expect(await screen.findByText(/Resta 1 código/)).toBeVisible();
  const disable = screen.getByRole("button", { name: "Desativar segundo fator" });
  expect(disable).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Senha atual"), { target: { value: "segredo" } });
  fireEvent.change(screen.getByLabelText("Código do aplicativo ou de recuperação"), { target: { value: "123456" } });
  fireEvent.click(disable);
  expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível concluir");
  fireEvent.click(screen.getByRole("button", { name: "Encerrar outras sessões" }));
  await waitFor(() => expect(screen.getByText("Outras sessões encerradas.")).toBeVisible());
});

it("troca a senha, recusa repetição diferente e só pede código a quem tem segundo fator", async () => {
  vi.mocked(account.fetchMfaStatus).mockResolvedValue({ enabled: false, recovery_codes_remaining: 0 });
  vi.mocked(account.changePassword).mockResolvedValue();
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Trocar senha" }));
  const form = within(screen.getByRole("button", { name: "Salvar senha nova" }).closest("form")!);
  const type = (label: string, value: string) => fireEvent.change(form.getByLabelText(label), { target: { value } });
  type("Senha atual", "Recebida@123");
  type("Senha nova", "Propria@123");
  type("Repita a senha nova", "Outra@12345");
  expect(form.getByRole("alert")).toHaveTextContent("não são iguais");
  expect(form.getByRole("button", { name: "Salvar senha nova" })).toBeDisabled();
  expect(form.queryByLabelText("Código do aplicativo ou de recuperação")).toBeNull();
  type("Repita a senha nova", "Propria@123");
  fireEvent.click(form.getByRole("button", { name: "Salvar senha nova" }));
  expect(await screen.findByText(/Senha trocada/)).toBeVisible();
  expect(account.changePassword).toHaveBeenCalledWith("Recebida@123", "Propria@123", undefined);
});

it("oferece o calendário só a quem atende, porque só os próprios horários saem nele", async () => {
  vi.mocked(account.fetchMfaStatus).mockResolvedValue({ enabled: false, recovery_codes_remaining: 0 });
  modules.push("scheduling");
  granted.push("schedule.read_unit");
  show();
  expect(await screen.findByRole("button", { name: "Trocar senha" })).toBeVisible();
  expect(screen.queryByText("calendário")).toBeNull();
  cleanup();
  granted.push("schedule.read_own");
  show();
  expect(await screen.findByText("calendário")).toBeVisible();
});
