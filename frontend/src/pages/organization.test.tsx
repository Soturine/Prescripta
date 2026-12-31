import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import Invitations from "../components/Invitations";
import OrganizationSwitcher from "../components/OrganizationSwitcher";
import * as service from "../services/organization";
import { queryClient, startSessionEpoch } from "../services/session";
import { testOrganization } from "../test/organization";
import type { PlatformOrganization } from "../types/organization";
import InvitationPage from "./InvitationPage";
import Organization from "./Organization";
import Platform from "./Platform";

const auth = vi.hoisted(() => ({ value: {} as Record<string, unknown> }));
vi.mock("../context/AuthContext", () => ({ useAuth: () => auth.value }));
vi.mock("../services/organization", async (original) => ({
  ...(await original<typeof service>()),
  cancelDeletion: vi.fn(), createInvitation: vi.fn(), createPlatformOrganization: vi.fn(), exportOrganization: vi.fn(),
  fetchInvitations: vi.fn(), fetchMemberships: vi.fn(), fetchPlanUsage: vi.fn(), fetchPlans: vi.fn(),
  fetchPlatformOrganizations: vi.fn(), invitePlatformAdmin: vi.fn(), previewInvitation: vi.fn(), requestDeletion: vi.fn(),
  revokeInvitation: vi.fn(), updateOrganization: vi.fn(), updatePlatformPlan: vi.fn(), updatePlatformStatus: vi.fn(),
}));

const refusal = (code: string) =>
  Object.assign(new Error(code), { isAxiosError: true, response: { status: 403, data: { detail: { code } } } });
const token = "a".repeat(43);
const invitation = {
  id: "i1", name: "Pessoa Fictícia", email: "pessoa@test.local", role: "psicologo" as const,
  created_at: "2026-12-30T10:00:00Z", expires_at: "2099-01-05T10:00:00Z", accepted_at: null, revoked_at: null,
};
const usage = {
  plan: "practice", modules: ["scheduling" as const, "records" as const], limits: { users: 5, patients: 500, document_storage_mb: 500 },
  usage: { users: 5, patients: 12, document_storage_mb: 0 }, trial_ends_on: null, status: "active" as const,
  status_reason: null, purge_after: null,
};
const clinic: PlatformOrganization = {
  ...usage, id: "clinica-b", name: "Clínica B", kind: "psychology", access: "full", created_at: "2026-12-01T10:00:00Z",
  module_overrides: {}, limit_overrides: {},
};
const plans = [
  { code: "practice", modules: ["scheduling" as const, "records" as const], limits: usage.limits },
  { code: "clinic", modules: ["scheduling" as const, "records" as const, "medication_safety" as const], limits: { users: 40 } },
];

function show(children: ReactNode, path = "/") {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}><Routes><Route path="/" element={<p>Início</p>} /><Route path="*" element={children} /></Routes></MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  auth.value = {
    user: { institution_id: "demo", mfa_enabled: false, organization: testOrganization },
    can: () => true, refresh: vi.fn().mockResolvedValue(undefined),
    enterOrganization: vi.fn().mockResolvedValue(undefined), joinOrganization: vi.fn().mockResolvedValue(undefined),
  };
  vi.mocked(service.fetchPlanUsage).mockResolvedValue(usage);
  vi.mocked(service.fetchPlans).mockResolvedValue(plans);
  vi.mocked(service.fetchPlatformOrganizations).mockResolvedValue({ items: [clinic], total: 1 });
  vi.mocked(service.fetchInvitations).mockResolvedValue([invitation, { ...invitation, id: "i2", name: "Já aceitou", accepted_at: "2026-12-31T10:00:00Z" }]);
});

describe("troca de organização", () => {
  it("não aparece para quem tem um vínculo só", async () => {
    vi.mocked(service.fetchMemberships).mockResolvedValue([{ institution_id: "demo", institution_name: "Clínica Demo", role: "admin", current: true }]);
    show(<OrganizationSwitcher />, "/x");
    await waitFor(() => expect(service.fetchMemberships).toHaveBeenCalled());
    expect(screen.queryByText("Suas organizações")).toBeNull();
  });

  it("entra na outra organização e volta ao início", async () => {
    vi.mocked(service.fetchMemberships).mockResolvedValue([
      { institution_id: "demo", institution_name: "Clínica Demo", role: "admin", current: true },
      { institution_id: "clinica-b", institution_name: "Clínica B", role: "psicologo", current: false },
    ]);
    show(<OrganizationSwitcher />, "/x");
    expect(await screen.findByRole("button", { name: /Clínica Demo/ })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /Clínica B/ }));
    expect(await screen.findByText("Início")).toBeVisible();
    expect(auth.value.enterOrganization).toHaveBeenCalledWith("clinica-b", expect.anything());
  });
});

describe("convites", () => {
  it("mostra só os pendentes, cria um com endereço de uso único e cancela", async () => {
    vi.mocked(service.createInvitation).mockResolvedValue({ invitation, token });
    show(<Invitations />, "/x");
    expect(await screen.findByText("Pessoa Fictícia")).toBeVisible();
    expect(screen.queryByText("Já aceitou")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Cancelar convite de Pessoa Fictícia" }));
    await waitFor(() => expect(vi.mocked(service.revokeInvitation).mock.calls[0][0]).toBe("i1"));
    fireEvent.click(screen.getByRole("button", { name: "Convidar pessoa" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Nome"), { target: { value: "Pessoa Fictícia" } });
    fireEvent.change(within(dialog).getByLabelText(/e-mail/i), { target: { value: "pessoa@test.local" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Criar convite" }));
    expect(await within(dialog).findByDisplayValue(new RegExp(`/invite#${token}$`))).toBeVisible();
  });

  it("aceita, pede o segundo fator quando a conta tem e explica senha errada", async () => {
    vi.mocked(service.previewInvitation).mockResolvedValue({ institution_name: "Clínica B", name: "Pessoa", email: "pessoa@test.local", role: "psicologo", expires_at: invitation.expires_at });
    const join = vi.mocked(auth.value.joinOrganization as (payload: unknown) => Promise<void>);
    join.mockRejectedValueOnce(refusal("wrong_password")).mockRejectedValueOnce(refusal("mfa_required"));
    show(<InvitationPage />, `/invite#${token}`);
    expect(await screen.findByRole("heading", { name: "Entrar em Clínica B" })).toBeVisible();
    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "Segredo@123" } });
    const accept = screen.getByRole("button", { name: "Aceitar e entrar" });
    fireEvent.click(accept);
    expect(await screen.findByRole("alert")).toHaveTextContent("Já existe conta");
    fireEvent.click(accept);
    fireEvent.change(await screen.findByLabelText(/autenticador|segundo fator|código/i), { target: { value: "123456" } });
    fireEvent.click(accept);
    expect(await screen.findByText("Início")).toBeVisible();
    expect(join).toHaveBeenLastCalledWith({ token, password: "Segredo@123", mfa_code: "123456" });
  });

  it("pede uma senha nova quando a atual foi criada por outra pessoa", async () => {
    vi.mocked(service.previewInvitation).mockResolvedValue({ institution_name: "Clínica B", name: "Pessoa", email: "pessoa@test.local", role: "psicologo", expires_at: invitation.expires_at });
    const join = vi.mocked(auth.value.joinOrganization as (payload: unknown) => Promise<void>);
    join.mockRejectedValueOnce(refusal("new_password_required"));
    show(<InvitationPage />, `/invite#${token}`);
    fireEvent.change(await screen.findByLabelText("Senha"), { target: { value: "Recebida@123" } });
    expect(screen.queryByLabelText("Senha nova")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Aceitar e entrar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("criada por outra pessoa");
    fireEvent.change(screen.getByLabelText("Senha nova"), { target: { value: "Propria@123" } });
    fireEvent.click(screen.getByRole("button", { name: "Aceitar e entrar" }));
    expect(await screen.findByText("Início")).toBeVisible();
    expect(join).toHaveBeenLastCalledWith({ token, password: "Recebida@123", new_password: "Propria@123" });
  });

  it("não relê o convite depois de usado, mesmo com a memória limpa pela entrada", async () => {
    vi.mocked(service.previewInvitation).mockReset()
      .mockResolvedValueOnce({ institution_name: "Clínica B", name: "Pessoa", email: "pessoa@test.local", role: "psicologo", expires_at: invitation.expires_at })
      .mockRejectedValue(refusal("invitation_invalid"));
    let finish = () => {};
    vi.mocked(auth.value.joinOrganization as () => Promise<void>).mockImplementationOnce(async () => {
      startSessionEpoch();
      await new Promise<void>((resolve) => { finish = resolve; });
      startSessionEpoch();
    });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={[`/invite#${token}`]}>
          <Routes><Route element={<InvitationPage />} path="/invite" /><Route element={<p>Início</p>} path="/" /></Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    fireEvent.change(await screen.findByLabelText("Senha"), { target: { value: "Segredo@123" } });
    fireEvent.click(screen.getByRole("button", { name: "Aceitar e entrar" }));
    expect(await screen.findByRole("button", { name: "Entrando..." })).toBeVisible();
    finish();
    expect(await screen.findByText("Início")).toBeVisible();
    expect(service.previewInvitation).toHaveBeenCalledTimes(1);
  });

  it("não consulta o servidor com endereço incompleto e explica convite vencido", async () => {
    const { unmount } = show(<InvitationPage />, "/invite#curto");
    expect(screen.getByRole("alert")).toHaveTextContent("incompleto");
    expect(service.previewInvitation).not.toHaveBeenCalled();
    unmount();
    vi.mocked(service.previewInvitation).mockRejectedValue(refusal("invitation_invalid"));
    show(<InvitationPage />, `/invite#${token}`);
    expect(await screen.findByRole("alert")).toHaveTextContent("não vale mais");
  });
});

describe("cadastro da organização", () => {
  it("mostra o uso, avisa limite atingido e salva o cadastro", async () => {
    vi.mocked(service.updateOrganization).mockResolvedValue(testOrganization);
    show(<Organization />, "/x");
    expect(await screen.findByText("5 de 5")).toBeVisible();
    expect(screen.getByText("Limite atingido")).toBeVisible();
    expect(screen.getByText("Segurança de medicamentos: desligado")).toBeVisible();
    fireEvent.change(screen.getByLabelText("Nome da organização"), { target: { value: "Novo Nome" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar cadastro" }));
    expect(await screen.findByText("Cadastro salvo.")).toBeVisible();
    expect(service.updateOrganization).toHaveBeenCalledWith(expect.objectContaining({ name: "Novo Nome" }));
    expect(auth.value.refresh).toHaveBeenCalled();
  });

  it("exige senha para exportar e confirma o pedido de exclusão", async () => {
    vi.mocked(service.exportOrganization).mockRejectedValue(refusal("reauthentication_failed"));
    vi.mocked(service.requestDeletion).mockResolvedValue(testOrganization);
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    show(<Organization />, "/x");
    const button = screen.getByRole("button", { name: "Exportar tudo" });
    expect(button).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Senha atual"), { target: { value: "errada" } });
    fireEvent.click(button);
    expect(await screen.findByText("Senha ou código incorreto.")).toBeVisible();
    // A senha some da tela depois de cada tentativa.
    expect(screen.getByLabelText("Senha atual")).toHaveValue("");
    fireEvent.change(screen.getByLabelText("Senha atual"), { target: { value: "certa" } });
    fireEvent.change(screen.getByLabelText("Motivo"), { target: { value: "Encerramento" } });
    fireEvent.click(screen.getByRole("button", { name: "Pedir a exclusão" }));
    expect(service.requestDeletion).not.toHaveBeenCalled();
    confirm.mockReturnValue(true);
    fireEvent.click(screen.getByRole("button", { name: "Pedir a exclusão" }));
    await waitFor(() => expect(service.requestDeletion).toHaveBeenCalledWith({ password: "certa", reason: "Encerramento" }));
  });
});

describe("console da plataforma", () => {
  it("guarda só o que difere do plano e muda o estado com motivo", async () => {
    vi.mocked(service.updatePlatformPlan).mockResolvedValue(clinic);
    vi.mocked(service.updatePlatformStatus).mockResolvedValue(clinic);
    show(<Platform />, "/x");
    fireEvent.click(await screen.findByRole("button", { name: "Gerenciar Clínica B" }));
    const dialog = await screen.findByRole("dialog", { name: "Clínica B" });
    const medication = await within(dialog).findByLabelText("Segurança de medicamentos");
    expect(medication).not.toBeChecked();
    fireEvent.click(medication);
    fireEvent.click(within(dialog).getByLabelText("Agenda"));
    fireEvent.click(within(dialog).getByLabelText("Agenda"));
    fireEvent.change(within(dialog).getByLabelText("Pacientes"), { target: { value: "50" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Salvar plano" }));
    await waitFor(() => expect(service.updatePlatformPlan).toHaveBeenCalledWith("clinica-b", { plan: "practice", modules: { medication_safety: true }, limits: { patients: 50 }, trial_ends_on: null }));
    const suspend = within(dialog).getByRole("button", { name: "Suspender" });
    expect(suspend).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText("Motivo"), { target: { value: "Contrato encerrado" } });
    fireEvent.click(suspend);
    await waitFor(() => expect(service.updatePlatformStatus).toHaveBeenCalledWith("clinica-b", "suspended", "Contrato encerrado"));
  });

  it("cria a organização e entrega o convite da administração", async () => {
    vi.mocked(service.createPlatformOrganization).mockResolvedValue({ organization: clinic, admin_invitation: { invitation, token } });
    show(<Platform />, "/x");
    fireEvent.click(await screen.findByRole("button", { name: "Nova organização" }));
    const dialog = screen.getByRole("dialog", { name: "Nova organização" });
    for (const [label, value] of [["Nome da organização", "Clínica C"], ["Identificador", "clinica-c"], ["Nome de quem administra", "Pessoa"], ["E-mail de quem administra", "pessoa@test.local"]]) {
      fireEvent.change(within(dialog).getByLabelText(label), { target: { value } });
    }
    fireEvent.click(within(dialog).getByRole("button", { name: "Criar organização" }));
    expect(await within(dialog).findByDisplayValue(new RegExp(token))).toBeVisible();
    expect(service.createPlatformOrganization).toHaveBeenCalledWith(expect.objectContaining({ id: "clinica-c", plan: "clinic" }));
  });
});
