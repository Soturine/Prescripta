import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import * as account from "../services/account";
import AccountSecurity from "./AccountSecurity";

vi.mock("../services/account", async (original) => ({
  ...(await original<typeof account>()),
  confirmMfaEnrollment: vi.fn(),
  disableMfa: vi.fn(),
  endOtherSessions: vi.fn(),
  fetchMfaStatus: vi.fn(),
  startMfaEnrollment: vi.fn(),
}));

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
