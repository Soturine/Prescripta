import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";

import { useAuth } from "../context/AuthContext";
import * as account from "../services/account";
import { ConfirmEmail, ForgotPassword, ResetPassword } from "./AccountMail";
import ProviderReturn from "./ProviderReturn";

vi.mock("../context/AuthContext", () => ({ useAuth: vi.fn() }));
vi.mock("../services/account", async (original) => ({
  ...(await original<typeof account>()),
  askForPassword: vi.fn(),
  confirmEmail: vi.fn(),
  fetchSignInOptions: vi.fn(),
  finishProviderLink: vi.fn(),
  resetPassword: vi.fn(),
}));

const TOKEN = "t".repeat(43);
const refusal = (code: string) => Object.assign(new Error(code), { isAxiosError: true, response: { status: 409, data: { detail: { code } } } });
const session = (extra: object = {}) => vi.mocked(useAuth).mockReturnValue({ isAuthenticated: false, isLoading: false, refresh: vi.fn(), ...extra } as never);

function show(page: ReactNode, address: string) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[address]}>
        <Routes>
          <Route element={page} path="/aqui" />
          <Route element={<p>início</p>} path="/" />
          <Route element={<p>tela de entrada</p>} path="/login" />
          <Route element={<p>minha conta</p>} path="/account/security" />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => { vi.clearAllMocks(); session(); });

it("pede a senha nova sem dizer se a conta existe", async () => {
  vi.mocked(account.fetchSignInOptions).mockResolvedValue({ mail: "real", password_recovery: true, provider: null });
  show(<ForgotPassword />, "/aqui");
  fireEvent.change(await screen.findByLabelText("E-mail"), { target: { value: " ana@clinica.test " } });
  fireEvent.click(screen.getByRole("button", { name: "Receber o endereço por e-mail" }));
  expect(await screen.findByText(/Se houver uma conta com este e-mail/)).toBeVisible();
  expect(account.askForPassword).toHaveBeenCalledWith("ana@clinica.test");
});

it("sem e-mail na instalação, diz a quem pedir em vez de prometer uma mensagem", async () => {
  vi.mocked(account.fetchSignInOptions).mockResolvedValue({ mail: "off", password_recovery: false, provider: null });
  show(<ForgotPassword />, "/aqui");
  expect(await screen.findByText(/não envia e-mail/)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Receber o endereço por e-mail" })).toBeNull();
});

it("troca a senha com o código do endereço e explica o endereço vencido", async () => {
  vi.mocked(account.resetPassword).mockRejectedValueOnce(refusal("reset_invalid")).mockResolvedValue(undefined);
  show(<ResetPassword />, `/aqui#${TOKEN}`);
  fireEvent.change(screen.getByLabelText(/Senha nova/), { target: { value: "uma-senha-longa" } });
  fireEvent.change(screen.getByLabelText(/Repita/), { target: { value: "outra" } });
  expect(screen.getByRole("button", { name: "Salvar senha nova" })).toBeDisabled();
  fireEvent.change(screen.getByLabelText(/Repita/), { target: { value: "uma-senha-longa" } });
  fireEvent.click(screen.getByRole("button", { name: "Salvar senha nova" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/vencido/);
  fireEvent.click(screen.getByRole("button", { name: "Salvar senha nova" }));
  expect(await screen.findByText(/Senha trocada/)).toBeVisible();
  expect(account.resetPassword).toHaveBeenCalledWith(TOKEN, "uma-senha-longa");
});

it("um endereço cortado não mostra o formulário", () => {
  show(<ResetPassword />, "/aqui#curto");
  expect(screen.getByRole("alert")).toHaveTextContent(/vencido/);
  expect(screen.queryByLabelText(/Senha nova/)).toBeNull();
});

it("confirma o e-mail só quando a pessoa pede: um robô que abre o endereço não o gasta", async () => {
  vi.mocked(account.confirmEmail).mockResolvedValue(undefined);
  show(<ConfirmEmail />, `/aqui#${TOKEN}`);
  expect(account.confirmEmail).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Confirmar este e-mail" }));
  expect(await screen.findByText("E-mail confirmado.")).toBeVisible();
  expect(account.confirmEmail).toHaveBeenCalledTimes(1);
});

it("volta da conta externa direto para o início", async () => {
  const enterWithProvider = vi.fn().mockResolvedValue({ mfaRequired: false });
  session({ enterWithProvider });
  show(<ProviderReturn />, "/aqui?state=enter.abc&code=codigo");
  expect(await screen.findByText("início")).toBeVisible();
  expect(enterWithProvider).toHaveBeenCalledWith("enter.abc", "codigo");
  expect(enterWithProvider).toHaveBeenCalledTimes(1);
});

it("pede o segundo fator desta conta mesmo depois da conta externa", async () => {
  const confirmProvider = vi.fn().mockRejectedValueOnce(refusal("mfa_invalid")).mockResolvedValue(undefined);
  session({ enterWithProvider: vi.fn().mockResolvedValue({ mfaRequired: true }), confirmProvider });
  show(<ProviderReturn />, "/aqui?state=enter.abc&code=codigo");
  fireEvent.change(await screen.findByLabelText(/Código de verificação/), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/Código incorreto/);
  fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
  expect(await screen.findByText("início")).toBeVisible();
});

it("conta externa sem ligação explica o que fazer", async () => {
  session({ enterWithProvider: vi.fn().mockRejectedValue(refusal("login_not_linked")) });
  show(<ProviderReturn />, "/aqui?state=enter.abc&code=codigo");
  expect(await screen.findByText(/ainda não está ligada/)).toBeVisible();
  expect(screen.getByRole("link", { name: "Voltar para a entrada" })).toBeVisible();
});

it("a ligação espera a sessão carregar e volta para Segurança da conta", async () => {
  vi.mocked(account.finishProviderLink).mockResolvedValue(undefined);
  session({ isAuthenticated: true });
  show(<ProviderReturn />, "/aqui?state=link.abc&code=codigo");
  expect(await screen.findByText("minha conta")).toBeVisible();
  await waitFor(() => expect(account.finishProviderLink).toHaveBeenCalledTimes(1));
});

it("desistir no provedor não é tratado como defeito", async () => {
  show(<ProviderReturn />, "/aqui?error=access_denied&state=enter.abc");
  expect(await screen.findByText("A entrada foi cancelada")).toBeVisible();
});
