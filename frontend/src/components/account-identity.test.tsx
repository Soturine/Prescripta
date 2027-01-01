import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";

import { useAuth } from "../context/AuthContext";
import Login from "../pages/Login";
import * as account from "../services/account";
import { EmailStatus, ExternalAccount } from "./AccountIdentity";

vi.mock("../context/AuthContext", () => ({ useAuth: vi.fn() }));
vi.mock("../services/account", async (original) => ({
  ...(await original<typeof account>()),
  askToConfirmEmail: vi.fn(),
  fetchDemoAccounts: vi.fn(),
  fetchProviderLink: vi.fn(),
  fetchSignInOptions: vi.fn(),
  removeProviderLink: vi.fn(),
  startProvider: vi.fn(),
  startProviderLink: vi.fn(),
}));

const show = (page: ReactNode) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter>{page}</MemoryRouter></QueryClientProvider>);
const person = (extra: object) => vi.mocked(useAuth).mockReturnValue({ isAuthenticated: false, login: vi.fn().mockResolvedValue(undefined), user: { email: "ana@clinica.test", email_confirmed: false }, ...extra } as never);

beforeEach(() => {
  vi.clearAllMocks();
  person({});
  vi.mocked(account.fetchDemoAccounts).mockResolvedValue([]);
  vi.mocked(account.fetchSignInOptions).mockResolvedValue({ mail: "real", password_recovery: true, provider: "Conta da rede" });
});

it("liga a conta externa com a senha e leva ao provedor", async () => {
  const leave = vi.fn();
  vi.mocked(account.fetchProviderLink).mockResolvedValue({ provider: "Conta da rede", linked: false, linked_at: null, last_used_at: null });
  vi.mocked(account.startProviderLink).mockResolvedValue("https://entrada.test/authorize");
  show(<ExternalAccount leave={leave} />);
  fireEvent.change(await screen.findByLabelText("Senha atual"), { target: { value: "segredo" } });
  fireEvent.click(screen.getByRole("button", { name: "Ligar Conta da rede" }));
  await vi.waitFor(() => expect(leave.mock.calls[0][0]).toBe("https://entrada.test/authorize"));
  expect(account.startProviderLink).toHaveBeenCalledWith("segredo");
});

it("sem conta externa na instalação, a seção não aparece", async () => {
  vi.mocked(account.fetchProviderLink).mockResolvedValue({ provider: null, linked: false, linked_at: null, last_used_at: null });
  show(<ExternalAccount />);
  await vi.waitFor(() => expect(account.fetchProviderLink).toHaveBeenCalled());
  expect(screen.queryByRole("heading")).toBeNull();
});

it("pede a confirmação do e-mail e diz para onde foi", async () => {
  vi.mocked(account.askToConfirmEmail).mockResolvedValue(undefined);
  show(<EmailStatus />);
  fireEvent.click(await screen.findByRole("button", { name: "Enviar confirmação" }));
  expect(await screen.findByText(/enviada a ana@clinica.test/)).toBeVisible();
});

it("a entrada oferece a conta externa e a senha esquecida", async () => {
  const leave = vi.fn();
  vi.mocked(account.startProvider).mockResolvedValue("https://entrada.test/authorize");
  show(<Login leave={leave} />);
  fireEvent.click(await screen.findByRole("button", { name: "Entrar com Conta da rede" }));
  await vi.waitFor(() => expect(leave.mock.calls[0][0]).toBe("https://entrada.test/authorize"));
  expect(screen.getByRole("link", { name: "Esqueci a senha" })).toHaveAttribute("href", "/forgot-password");
});

it("um clique no perfil de demonstração já entra", async () => {
  const login = vi.fn().mockResolvedValue(undefined);
  person({ login });
  vi.mocked(account.fetchDemoAccounts).mockResolvedValue([{ email: "medico@prescripta.local", password: "Medico@12345", role: "medico" }]);
  show(<Login />);
  fireEvent.click(await screen.findByRole("button", { name: /medico@prescripta.local/ }));
  await vi.waitFor(() => expect(login).toHaveBeenCalledWith("medico@prescripta.local", "Medico@12345", ""));
});
