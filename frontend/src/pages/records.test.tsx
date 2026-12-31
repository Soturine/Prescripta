import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { AxiosError, type AxiosResponse } from "axios";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as service from "../services/records";
import type { ClinicalRecord, FormFieldDefinition, RecordTemplate } from "../types/record";
import type { Capability } from "../types/user";
import { emptyField } from "../utils/recordForm";
import PatientRecords from "./PatientRecords";
import RecordPage from "./RecordPage";
import Records from "./Records";
import RecordTemplates from "./RecordTemplates";

const auth = vi.hoisted(() => ({ capabilities: [] as string[] }));
vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({ user: { id: 7 }, can: (...wanted: string[]) => wanted.every((item) => auth.capabilities.includes(item)) }),
}));
vi.mock("../services/api", () => ({ api: {}, fetchPatient: vi.fn().mockResolvedValue({ id: 9, name: "Ana Fictícia" }), fetchUsers: vi.fn().mockResolvedValue([]) }));
vi.mock("../services/records", async (original) => {
  const actual = await original<typeof service>();
  return Object.fromEntries(Object.entries(actual).map(([key, value]) => [key, /^record(Error|Field)/.test(key) ? value : vi.fn()]));
});

const field = (key: string, label: string, change: Partial<FormFieldDefinition> = {}) => ({ ...emptyField(key, label), ...change });
const form = {
  sections: [{
    key: "avaliacao", title: "Avaliação", fields: [
      field("dor", "Sente dor?", { type: "yes_no", required: true }),
      field("local", "Onde dói?", { type: "text", required: true, show_if: { field: "dor", is_any_of: [true] } }),
      field("escala", "Intensidade", { type: "number", minimum: 0, maximum: 10 }),
    ],
  }],
};
const draft: ClinicalRecord = {
  id: 4, patient_id: 9, patient_name: "Ana Fictícia", template_id: 2, title: "Evolução de fisioterapia", record_class: "chart", status: "draft",
  author_name: "Fernanda Fictícia", author_profession: "physiotherapy", author_is_me: true, created_at: "2027-01-05T12:00:00Z",
  signed_at: null, addenda: 0, version: 1, template_version: 3, form, answers: {}, absences: {}, hidden_fields: [],
  document_ids: [], addenda_list: [], content_sha256: null, integrity: "draft", retention_years: null, retention_basis: null,
} as unknown as ClinicalRecord;
const signed: ClinicalRecord = { ...draft, status: "signed", version: 3, answers: { dor: true, local: "Joelho" }, absences: { escala: "declined" }, signed_at: "2027-01-05T12:30:00Z", integrity: "intact" };
const template: RecordTemplate = {
  id: 2, title: "Evolução de fisioterapia", profession: "physiotherapy", record_class: "chart", retention_years: null, retention_basis: null,
  active: true, published: { number: 3, status: "published", form, published_at: "2026-12-01T00:00:00Z" }, draft: null,
} as unknown as RecordTemplate;

const refused = (code: string, fields?: Record<string, string>) =>
  new AxiosError("x", undefined, undefined, undefined, { status: 422, data: { detail: { code, fields } } } as AxiosResponse);

function show(path: string, capabilities: Capability[] = ["record.read", "record.write"]) {
  auth.capabilities = capabilities;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route element={<Records />} path="/records" />
          <Route element={<RecordPage />} path="/records/:recordId" />
          <Route element={<PatientRecords />} path="/patients/:patientId/records" />
          <Route element={<RecordTemplates />} path="/record-templates" />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("confirm", vi.fn(() => true));
  vi.mocked(service.fetchTemplates).mockResolvedValue([template]);
  vi.mocked(service.fetchPatientRecords).mockResolvedValue([]);
  vi.mocked(service.fetchOwnRecords).mockResolvedValue([]);
  vi.mocked(service.fetchStarters).mockResolvedValue([]);
  vi.mocked(service.fetchCustody).mockResolvedValue([]);
  vi.mocked(service.fetchRecord).mockResolvedValue(draft);
});

describe("escrever um registro", () => {
  it("começa pelo paciente e leva o atendimento da agenda", async () => {
    vi.mocked(service.createRecord).mockResolvedValue(draft);
    show("/patients/9/records?encounter=12");
    fireEvent.click(await screen.findByRole("button", { name: "Começar registro" }));
    await waitFor(() => expect(service.createRecord).toHaveBeenCalledWith(9, 2, 12));
    expect(await screen.findByRole("heading", { name: "Evolução de fisioterapia" })).toBeVisible();
    expect(screen.getByText("Paciente: Ana Fictícia")).toBeVisible();
    expect(screen.getByText(/^Começado por Fernanda Fictícia \(Fisioterapia\)/)).toBeVisible();
  });

  it("mostra o campo dependente só quando a resposta pede e não envia o que saiu da tela", async () => {
    vi.mocked(service.saveRecord).mockResolvedValue({ ...draft, version: 2 });
    show("/records/4");
    const pain = await screen.findByRole("group", { name: /Sente dor/ });
    expect(screen.queryByLabelText(/^Onde dói/)).toBeNull();
    fireEvent.click(within(pain).getByLabelText("Sim"));
    fireEvent.change(screen.getByLabelText(/^Onde dói/), { target: { value: "Joelho" } });
    fireEvent.click(within(pain).getByLabelText("Não"));
    expect(screen.queryByLabelText(/^Onde dói/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Salvar rascunho" }));
    expect(await screen.findByText("Rascunho salvo")).toBeVisible();
    expect(vi.mocked(service.saveRecord).mock.calls[0][1]).toEqual({ answers: { dor: false }, absences: {}, document_ids: [] });
  });

  it("mantém o que foi escrito quando a assinatura é recusada e aponta o campo", async () => {
    vi.mocked(service.saveRecord).mockResolvedValue({ ...draft, version: 2 });
    vi.mocked(service.signRecord).mockRejectedValueOnce(refused("form_incomplete", { local: "required" })).mockResolvedValue(signed);
    show("/records/4");
    fireEvent.click(within(await screen.findByRole("group", { name: /Sente dor/ })).getByLabelText("Sim"));
    fireEvent.click(screen.getByRole("button", { name: "Assinar registro" }));
    expect(await screen.findByText("Responda ou diga por que ficou sem resposta.")).toBeVisible();
    expect(screen.getByText(/Falta responder alguns campos/)).toBeVisible();
    fireEvent.change(screen.getByLabelText(/^Onde dói/), { target: { value: "Joelho" } });
    fireEvent.click(screen.getByRole("button", { name: "Assinar registro" }));
    expect(await screen.findByText("Assinado")).toBeVisible();
    // O segundo envio parte da versão que o primeiro gravou.
    expect(vi.mocked(service.saveRecord).mock.calls[1][0].version).toBe(2);
    expect(screen.queryByRole("button", { name: "Salvar rascunho" })).toBeNull();
  });
});

describe("ler um registro assinado", () => {
  it("distingue recusa de resposta vazia e aceita correção de quem assinou", async () => {
    vi.mocked(service.fetchRecord).mockResolvedValue(signed);
    vi.mocked(service.addToRecord).mockResolvedValue({ ...signed, addenda_list: [{ id: 1, kind: "correction", field_key: "local", text: "Joelho esquerdo", reason: "Lado trocado", author_name: "Fernanda Fictícia", created_at: "2027-01-05T13:00:00Z" }] } as unknown as ClinicalRecord);
    show("/records/4");
    expect(await screen.findByText("Preferiu não responder")).toBeVisible();
    fireEvent.click(screen.getByText("Acrescentar ou corrigir"));
    fireEvent.change(screen.getByLabelText("Tipo"), { target: { value: "correction" } });
    fireEvent.change(screen.getByLabelText("Sobre"), { target: { value: "local" } });
    fireEvent.change(screen.getByLabelText("Texto"), { target: { value: "Joelho esquerdo" } });
    fireEvent.change(screen.getByLabelText("Motivo"), { target: { value: "Lado trocado" } });
    fireEvent.click(screen.getByRole("button", { name: "Registrar" }));
    expect(await screen.findByText("Motivo: Lado trocado")).toBeVisible();
    expect(service.addToRecord).toHaveBeenCalledWith(4, { kind: "correction", field_key: "local", text: "Joelho esquerdo", reason: "Lado trocado" });
    expect(screen.getByText("Joelho")).toBeVisible();
  });

  it("não oferece correção a outra pessoa, avisa campo reservado e assinatura quebrada", async () => {
    vi.mocked(service.fetchRecord).mockResolvedValue({ ...signed, author_is_me: false, integrity: "broken", hidden_fields: ["escala"] });
    show("/records/4");
    expect(await screen.findByText("O conteúdo não confere com a assinatura")).toBeVisible();
    expect(screen.getByText("1 campo deste registro é reservado a outra profissão")).toBeVisible();
    fireEvent.click(screen.getByText("Acrescentar ou corrigir"));
    expect(screen.queryByRole("option", { name: "Correção" })).toBeNull();
  });

  it("explica quando o acesso não cobre o paciente", async () => {
    vi.mocked(service.fetchPatientRecords).mockRejectedValue(refused("patient_not_found"));
    show("/patients/9/records", ["record.read"]);
    expect(await screen.findByText("Você não tem acesso aos registros deste paciente")).toBeVisible();
    expect(screen.queryByText("Novo registro")).toBeNull();
  });
});

describe("modelos", () => {
  it("monta um formulário com condição sem código e a solta ao remover a pergunta de origem", async () => {
    vi.mocked(service.createTemplate).mockResolvedValue(template);
    show("/record-templates", ["record_template.manage"]);
    fireEvent.click(await screen.findByRole("button", { name: "Criar modelo" }));
    fireEvent.change(screen.getByLabelText("Nome do modelo"), { target: { value: "Triagem" } });
    fireEvent.change(screen.getByLabelText("Tipo de resposta"), { target: { value: "yes_no" } });
    fireEvent.change(screen.getByLabelText("Pergunta do novo campo"), { target: { value: "Desde quando?" } });
    fireEvent.click(screen.getByRole("button", { name: "Adicionar campo" }));
    fireEvent.change(screen.getByLabelText("Mostrar conforme a resposta de"), { target: { value: "novo_campo" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar rascunho" }));
    await waitFor(() => expect(service.createTemplate).toHaveBeenCalled());
    const sent = vi.mocked(service.createTemplate).mock.calls[0][0];
    expect(sent.form.sections[0].fields[1]).toMatchObject({ key: "desde_quando", show_if: { field: "novo_campo", is_any_of: [true] } });

    fireEvent.click(await screen.findByRole("button", { name: "Editar" }));
    fireEvent.click(screen.getByRole("button", { name: "Remover Sente dor?" }));
    fireEvent.click(screen.getByRole("button", { name: "Salvar rascunho" }));
    await waitFor(() => expect(service.saveTemplateDraft).toHaveBeenCalled());
    expect(vi.mocked(service.saveTemplateDraft).mock.calls[0][1].sections[0].fields[0]).toMatchObject({ key: "local", show_if: null });
  });

  it("publica o rascunho e mostra a recusa do servidor", async () => {
    vi.mocked(service.fetchTemplates).mockResolvedValue([{ ...template, draft: { number: 4, status: "draft", form, published_at: null } } as unknown as RecordTemplate]);
    vi.mocked(service.changeTemplate).mockRejectedValue(refused("nothing_to_publish"));
    show("/record-templates", ["record_template.manage"]);
    fireEvent.click(await screen.findByRole("button", { name: "Publicar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Não há rascunho para publicar.");
  });
});

it("lista primeiro os rascunhos esquecidos", async () => {
  vi.mocked(service.fetchOwnRecords).mockImplementation((status) => Promise.resolve(status === "draft" ? [draft] : []) as never);
  show("/records");
  expect(await screen.findByRole("link", { name: /Evolução de fisioterapia/ })).toHaveAttribute("href", "/records/4");
  expect(await screen.findByText("Nenhum registro assinado")).toBeVisible();
});
