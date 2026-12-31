import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import ReleaseButton from "../components/portal/ReleaseButton";
import Releases from "../components/portal/Releases";
import { refuse, sent, server, startServer } from "../test/httpServer";
import { testOrganization } from "../test/organization";
import type { Capability } from "../types/user";
import PatientPortal from "./PatientPortal";

vi.mock("axios", async (original) => (await import("../test/httpServer")).fakeTransport(original));
const auth = vi.hoisted(() => ({ capabilities: [] as string[] }));
vi.mock("../context/AuthContext", async () => {
  const { testOrganization: organization } = await import("../test/organization");
  return { useAuth: () => ({ user: { id: 7, organization }, can: (...wanted: string[]) => wanted.every((item) => auth.capabilities.includes(item)) }) };
});

function show(capabilities: Capability[], screenElement: ReactElement = <PatientPortal />, path = "/patient-portal") {
  auth.capabilities = capabilities;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}>{screenElement}</MemoryRouter></QueryClientProvider>);
}

const share = {
  id: 5, kind: "record", title: "Evolução", document_id: null, record_id: 30, with_representatives: false, shared_by_name: "Fisio Demo",
  created_at: "2026-12-30T12:00:00Z", valid_until: "2027-04-01T03:00:00Z", first_opened_at: null, viewers: ["Ana Fictícia"],
  withheld_fields: ["Hipótese"], newer_addenda: 1,
};

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function open() { this.open = true; };
  HTMLDialogElement.prototype.close = function close() { this.open = false; };
  vi.stubGlobal("confirm", () => true);
  startServer({
    "GET /clinic/patients": [{ id: 9, name: "Ana Fictícia", birth_date: "1990-02-03" }],
    "GET /portal-admin/patients/9/access": [],
    "GET /portal-admin/requests": [],
    "GET /portal-admin/uploads": [],
    "GET /portal-admin/patients/9/shares": [share],
    "GET /portal-admin/patients/9/released": [],
    "GET /portal-admin/patients/9/audience": { patient: ["Ana Fictícia"], others: ["Caio Fictício"], withheld_fields: ["Hipótese"] },
  });
});

async function choosePatient() {
  fireEvent.change(await screen.findByRole("searchbox"), { target: { value: "ana" } });
  fireEvent.click(await screen.findByRole("button", { name: /Ana Fictícia/ }));
}

describe("portal, lado da clínica", () => {
  it("mostra a cada pessoa só as partes que são dela", async () => {
    const tabs = () => screen.getAllByRole("tab").map((tab) => tab.textContent);
    const reception = show(["portal.manage", "schedule.manage"]);
    expect(tabs()).toEqual(["Acessos", "Pedidos sobre dados", "Avisos enviados"]);
    reception.unmount();
    const clinician = show(["portal.share"]);
    expect(tabs()).toEqual(["Arquivos recebidos", "Pedidos sobre dados"]);
    clinician.unmount();
    show(["portal.manage", "organization.manage"]);
    expect(tabs()).toEqual(["Pedidos sobre dados", "Avisos enviados", "Regras e termos"]);
  });

  it("convida um responsável com base, prazo e recorte, e mostra o link uma vez", async () => {
    server.routes["POST /portal-admin/invitations"] = { token: "t".repeat(43), expires_at: "2027-01-07T12:00:00Z" };
    show(["portal.manage", "schedule.manage"]);
    await choosePatient();
    const name = await screen.findByLabelText("Nome de quem recebe");
    expect((name as HTMLInputElement).value).toBe("Ana Fictícia");
    fireEvent.click(screen.getByLabelText("Responsável legal"));
    // O nome do paciente não segue para o convite de outra pessoa.
    expect((name as HTMLInputElement).value).toBe("");
    fireEvent.change(name, { target: { value: "Caio Fictício" } });
    fireEvent.change(screen.getByLabelText("E-mail"), { target: { value: "caio@portal.test" } });
    fireEvent.change(screen.getByLabelText("Em que se baseia o acesso"), { target: { value: "Certidão conferida" } });
    const until = screen.getByLabelText("Vale até") as HTMLInputElement;
    fireEvent.change(until, { target: { value: until.max } });
    fireEvent.click(screen.getByLabelText("Documentos liberados"));
    fireEvent.click(screen.getByRole("button", { name: "Criar convite" }));
    const link = await screen.findByLabelText("Convite de Caio Fictício");
    expect((link as HTMLInputElement).value).toBe(`${window.location.origin}/portal/demo/convite#${"t".repeat(43)}`);
    expect(sent("POST /portal-admin/invitations")[0].body).toEqual({
      patient_id: 9, name: "Caio Fictício", email: "caio@portal.test", relation: "legal_representative",
      scopes: ["appointments", "requests"], basis: "Certidão conferida", valid_until: until.max,
    });
  });

  it("encerra um acesso e explica a recusa do servidor", async () => {
    server.routes["GET /portal-admin/patients/9/access"] = [{
      id: 3, kind: "link", name: "Caio Fictício", email: "caio@portal.test", relation: "authorized", scopes: ["appointments"], basis: "Autorização assinada",
      valid_until: "2027-04-01T03:00:00Z", created_at: "2026-12-01T12:00:00Z", expires_at: null, blocked: false,
    }];
    server.routes["DELETE /portal-admin/links/3"] = refuse(404, "access_not_found");
    show(["portal.manage", "schedule.manage"]);
    await choosePatient();
    // O prazo gravado é o começo do dia seguinte no fuso da clínica.
    expect(await screen.findByText("Vale até 31 de março de 2027.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Encerrar acesso" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Este acesso já tinha sido encerrado.");
    expect(sent("DELETE /portal-admin/links/3")).toHaveLength(1);
  });

  it("deixa a recepção retirar uma liberação sem mostrar o título", async () => {
    server.routes["GET /portal-admin/patients/9/released"] = [{ id: 5, kind: "record", shared_by_name: "Fisio Demo", created_at: "2026-12-30T12:00:00Z", viewers: ["Ana Fictícia"] }];
    server.routes["DELETE /portal-admin/shares/5"] = undefined;
    show(["portal.manage", "schedule.manage"]);
    await choosePatient();
    fireEvent.click(await screen.findByRole("button", { name: "Retirar" }));
    await waitFor(() => expect(sent("DELETE /portal-admin/shares/5")).toHaveLength(1));
    expect(sent("GET /portal-admin/patients/9/shares")).toHaveLength(0);
  });

  it("explica a quem só lê o prontuário que outra pessoa guarda o arquivo", async () => {
    server.routes["GET /portal-admin/uploads"] = [{
      id: 4, title: "exame", note: null, pages: 1, byte_size: 9, status: "waiting", created_at: "2026-12-30T12:00:00Z",
      reviewed_at: null, reason: null, patient_id: 9, patient_name: "Ana Fictícia", sent_by: "Ana Fictícia",
    }];
    show(["portal.share"]);
    expect(await screen.findByText(/quem pode alterar o prontuário/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Guardar no prontuário" })).toBeNull();
  });

  it("só deixa guardar um arquivo depois de aberto", async () => {
    Object.defineProperty(URL, "createObjectURL", { configurable: true, value: vi.fn(() => "blob:teste") });
    Object.defineProperty(URL, "revokeObjectURL", { configurable: true, value: vi.fn() });
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    server.routes["GET /portal-admin/uploads"] = [{
      id: 4, title: "exame", note: "Da semana passada", pages: 2, byte_size: 9, status: "waiting", created_at: "2026-12-30T12:00:00Z",
      reviewed_at: null, reason: null, patient_id: 9, patient_name: "Ana Fictícia", sent_by: "Ana Fictícia",
    }];
    server.routes["GET /portal-admin/uploads/4/file"] = "pdf";
    server.routes["POST /portal-admin/uploads/4/accept"] = {};
    show(["portal.share", "patient.write"]);
    const accept = (await screen.findByRole("button", { name: "Guardar no prontuário" })) as HTMLButtonElement;
    expect(accept.disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Abrir o PDF" }));
    await waitFor(() => expect(accept.disabled).toBe(false));
    fireEvent.change(screen.getByLabelText("Nome no prontuário"), { target: { value: "Hemograma" } });
    fireEvent.click(accept);
    await waitFor(() => expect(sent("POST /portal-admin/uploads/4/accept")[0]?.body).toEqual({ title: "Hemograma" }));
  });

  it("define responsável e responde um pedido", async () => {
    server.routes["GET /clinic/setup"] = { locations: [], services: [], resources: [], practitioners: [{ id: 8, name: "Dra. Lia" }], availabilities: [], blocks: [], public_booking_enabled: false };
    server.routes["GET /portal-admin/requests"] = [{
      id: 2, kind: "correction", text: "Meu telefone mudou", created_at: "2026-12-30T12:00:00Z", responsible: null, outcome: null, answer: null,
      answered_by: null, answered_at: null, patient_id: 9, patient_name: "Ana Fictícia", sent_by: "Ana Fictícia", assigned_user_id: null,
    }];
    server.routes["POST /portal-admin/requests/2/assign"] = {};
    server.routes["POST /portal-admin/requests/2/answer"] = {};
    show(["portal.manage"]);
    await screen.findByRole("option", { name: "Dra. Lia" });
    fireEvent.change(screen.getByLabelText("Responsável"), { target: { value: "8" } });
    await waitFor(() => expect(sent("POST /portal-admin/requests/2/assign")[0]?.body).toEqual({ user_id: 8 }));
    fireEvent.change(screen.getByLabelText("Resultado"), { target: { value: "partial" } });
    fireEvent.change(screen.getByLabelText("Resposta ao paciente"), { target: { value: "Telefone trocado." } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar resposta" }));
    await waitFor(() => expect(sent("POST /portal-admin/requests/2/answer")[0]?.body).toEqual({ outcome: "partial", answer: "Telefone trocado." }));
  });

  it("não oferece nova tentativa para endereço que não existe", async () => {
    const message = { id: 1, to: "Ana Fictícia", kind: "appointment_reminder", channel: "email", status: "dead", attempts: 5, problem: "channel_unavailable", due_at: "2026-12-30T12:00:00Z", created_at: "2026-12-30T12:00:00Z", sent_at: null, delivered_at: null };
    server.routes["GET /portal-admin/messages"] = [message, { ...message, id: 2, to: "Beto Fictício", problem: "invalid_address", channel: "sms" }];
    server.routes["POST /portal-admin/messages/1/retry"] = undefined;
    show(["portal.manage"], undefined, "/patient-portal?tab=messages");
    const [first, second] = await screen.findAllByRole("listitem");
    expect(within(second).queryByRole("button")).toBeNull();
    expect(within(second).getByText(/troca o telefone no portal/)).toBeTruthy();
    fireEvent.click(within(first).getByRole("button", { name: "Tentar de novo" }));
    await waitFor(() => expect(sent("POST /portal-admin/messages/1/retry")).toHaveLength(1));
  });

  it("publica outra versão no lugar da atual e mostra quem respondeu", async () => {
    server.routes["GET /portal-admin/settings"] = { cancel_notice_hours: 24, contact: null, sender_name: null };
    server.routes["GET /clinic/setup"] = { locations: [], services: [{ id: 2, name: "Consulta", duration_minutes: 30, buffer_minutes: 0, portal_bookable: false }], resources: [], practitioners: [], availabilities: [], blocks: [], public_booking_enabled: false };
    const term = { id: 1, kind: "notice", title: "Como cuidamos", purpose: "Explicar", body: "Um texto com mais de vinte letras.", version: 1, published_at: "2026-12-01T12:00:00Z", retired_at: null, accepted: 3, declined: 0 };
    server.routes["GET /portal-admin/terms"] = [term];
    server.routes["POST /portal-admin/terms"] = [{ ...term, id: 2, version: 2, title: "Como cuidamos agora" }, { ...term, retired_at: "2026-12-31T12:00:00Z" }];
    server.routes["PATCH /clinic/services/2"] = {};
    server.routes["GET /portal-admin/terms/1/decisions"] = [{ name: "Ana Fictícia", accepted: true, created_at: "2026-12-02T12:00:00Z" }];
    show(["portal.manage", "organization.manage"], undefined, "/patient-portal?tab=rules");
    fireEvent.click(await screen.findByText("Quem respondeu"));
    expect(await screen.findByText("Ana Fictícia")).toBeTruthy();
    fireEvent.click(await screen.findByRole("button", { name: "Publicar outra versão" }));
    fireEvent.change(screen.getByLabelText("Título"), { target: { value: "Como cuidamos agora" } });
    fireEvent.click(screen.getByRole("button", { name: "Publicar" }));
    expect(await screen.findByText(/Versão 2/)).toBeTruthy();
    expect(sent("POST /portal-admin/terms")[0].body).toEqual({ replaces: 1, kind: "notice", title: "Como cuidamos agora", purpose: "Explicar", body: "Um texto com mais de vinte letras." });
    fireEvent.click(screen.getByLabelText("Consulta"));
    await waitFor(() => expect(sent("PATCH /clinic/services/2")[0]?.body).toEqual({ portal_bookable: true }));
  });
});

describe("liberar conteúdo", () => {
  it("diz quem vê, o que ficou de fora e o que mudou depois", async () => {
    server.routes["DELETE /portal-admin/shares/5"] = undefined;
    show(["portal.share"], <Releases patientId={9} />);
    expect(await screen.findByText("Quem vê: Ana Fictícia")).toBeTruthy();
    expect(screen.getByText("Ficou de fora: Hipótese")).toBeTruthy();
    expect(screen.getByText(/1 complemento posterior/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Retirar" }));
    await waitFor(() => expect(sent("DELETE /portal-admin/shares/5")).toHaveLength(1));
  });

  it("pede confirmação e não inclui outras pessoas por conta própria", async () => {
    server.routes["POST /portal-admin/shares"] = share;
    show(["portal.share"], <ReleaseButton documentId={11} patientId={9} title="Laudo" />);
    fireEvent.click(await screen.findByRole("button", { name: "Liberar no portal" }));
    expect(sent("POST /portal-admin/shares")).toHaveLength(0);
    expect(await screen.findByText("Quem vai ler: Ana Fictícia")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Liberar agora" }));
    await waitFor(() => expect(sent("POST /portal-admin/shares")[0]?.body).toEqual({ patient_id: 9, document_id: 11, with_representatives: false, valid_until: null }));
  });

  it("troca a liberação antiga pela versão com o complemento, para as mesmas pessoas", async () => {
    server.routes["GET /portal-admin/patients/9/shares"] = [{ ...share, with_representatives: true }];
    server.routes["POST /portal-admin/shares"] = share;
    show(["portal.share"], <ReleaseButton patientId={9} recordId={30} title="Evolução" />);
    fireEvent.click(await screen.findByRole("button", { name: "Liberar a versão atual" }));
    expect(await screen.findByText("Quem vai ler: Ana Fictícia, Caio Fictício")).toBeTruthy();
    expect(screen.getByText("Ficou de fora: Hipótese")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Liberar agora" }));
    await waitFor(() => expect(sent("POST /portal-admin/shares")[0]?.body).toEqual({ patient_id: 9, record_id: 30, replaces: 5, with_representatives: true, valid_until: "2027-03-31" }));
  });

  it("mostra que já está liberado e some para quem não pode ou sem o módulo", async () => {
    server.routes["GET /portal-admin/patients/9/shares"] = [{ ...share, newer_addenda: 0 }];
    const released = show(["portal.share"], <ReleaseButton patientId={9} recordId={30} title="Evolução" />);
    expect(await screen.findByText("Liberado no portal")).toBeTruthy();
    released.unmount();
    startServer({});
    show(["portal.manage"], <ReleaseButton patientId={9} recordId={31} title="Outro" />).unmount();
    const modules = testOrganization.modules;
    testOrganization.modules = modules.filter((item) => item !== "portal");
    show(["portal.share"], <Releases patientId={9} />);
    testOrganization.modules = modules;
    expect(screen.queryByRole("button")).toBeNull();
    expect(server.calls).toEqual([]);
  });
});
