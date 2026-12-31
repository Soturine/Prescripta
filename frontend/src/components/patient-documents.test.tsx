import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { AxiosError, type AxiosResponse } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "../i18n";
import PatientDocuments from "./PatientDocuments";

const api = vi.hoisted(() => ({
  createPatientDocument: vi.fn(), downloadPatientDocument: vi.fn(), extractPatientDocument: vi.fn(),
  fetchPatientDocumentExtraction: vi.fn(), fetchPatientDocuments: vi.fn(),
  readPatientDocumentScans: vi.fn(), reviewPatientDocumentExtraction: vi.fn(),
  uploadPatientDocument: vi.fn(),
}));
vi.mock("../services/api", () => api);
// Sem portal neste arquivo: liberar conteúdo tem teste próprio.
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ user: null, can: () => false }) }));

const document = {
  id: 2, title: "Laudo fictício", uploaded_at: "2026-12-01T12:00:00Z", review_status: "pending_review",
  extracted_entities: { allergies: ["Dipirona"] }, file: { pages_total: 3 },
};
const extraction = {
  id: 9, provider: "fallback", review_status: "pending_review",
  extracted_entities: {
    allergies: ["Dipirona"], medications: ["Losartana", "Metformina"], past_medications: ["Varfarina"],
    observations: ["Linha solta"], lab_results: [], pregnancy_or_lactation: null,
  },
  accepted_entities: null, rejected_entities: {}, review_justification: null,
  candidates: [
    { category: "allergies", value: "Dipirona", assertion: "affirmed", page: 2, excerpt: "alergia a dipirona" },
    { category: "conditions", value: "Diabetes", assertion: "negated", page: 1, excerpt: "nega diabetes" },
    { category: "medications", value: "Varfarina", assertion: "historical", page: 1, excerpt: "usou varfarina" },
  ],
  coverage: {
    omitted_over_limit: { observations: 4 },
    pages: { pages_total: 3, pages_needing_ocr: [3], pages_failed: [], pages_truncated: [], pages_not_read: 0, complete: false },
  },
};

function renderDocuments(canManage = true) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <PatientDocuments canManage={canManage} patientId={7} />
    </QueryClientProvider>,
  );
}

async function openReview(name = "Revisar itens") {
  fireEvent.click(await screen.findByRole("button", { name }));
}

function httpError(status: number) {
  return new AxiosError("falha", undefined, undefined, undefined, { status } as AxiosResponse);
}

beforeEach(() => {
  vi.resetAllMocks();
  api.fetchPatientDocuments.mockResolvedValue([document]);
  api.fetchPatientDocumentExtraction.mockResolvedValue(extraction);
  api.reviewPatientDocumentExtraction.mockResolvedValue({ ...extraction, review_status: "reviewed" });
  api.uploadPatientDocument.mockResolvedValue({ ...document, id: 3 });
});

describe("PatientDocuments", () => {
  it("envia somente os itens marcados, por categoria", async () => {
    renderDocuments();
    await openReview();
    fireEvent.click(await screen.findByRole("checkbox", { name: /Dipirona/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Marcar todos em medicamentos em uso" }));
    fireEvent.click(screen.getByRole("checkbox", { name: /Metformina/ }));
    fireEvent.click(screen.getByRole("button", { name: "Registrar 2 aceitos e 3 rejeitados" }));
    await waitFor(() => expect(api.reviewPatientDocumentExtraction).toHaveBeenCalledWith(7, 9, {
      decision: "accept",
      accepted_entities: { allergies: ["Dipirona"], medications: ["Losartana"] },
      justification: null,
    }));
  });

  it("mostra trecho, página, itens negados e lacunas de leitura", async () => {
    renderDocuments();
    await openReview();
    expect(await screen.findByText("alergia a dipirona")).toBeVisible();
    expect(screen.getByText("Página 2")).toBeVisible();
    expect(screen.getByText(/Páginas digitalizadas sem texto: 3/)).toBeVisible();
    expect(screen.getByText(/4 itens passaram do limite/)).toBeVisible();
    const mentions = screen.getByText("Citados, mas não propostos (1)").closest("details")!;
    expect(within(mentions).getByText("Diabetes")).toBeInTheDocument();
    expect(within(mentions).getByText("Negado no texto")).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: /Diabetes/ })).not.toBeInTheDocument();
  });

  it("rejeita sem enviar seleção", async () => {
    renderDocuments();
    await openReview();
    fireEvent.click(await screen.findByRole("button", { name: "Rejeitar a extração" }));
    await waitFor(() => expect(api.reviewPatientDocumentExtraction).toHaveBeenCalledWith(7, 9, { decision: "reject", justification: null }));
  });

  it("explica conflito de revisão concorrente", async () => {
    api.reviewPatientDocumentExtraction.mockRejectedValue(httpError(409));
    renderDocuments();
    await openReview();
    fireEvent.click(await screen.findByRole("checkbox", { name: /Dipirona/ }));
    fireEvent.click(screen.getByRole("button", { name: /Registrar 1 aceitos/ }));
    expect(await screen.findByText(/já foi revisada ou substituída/)).toBeVisible();
  });

  it("recusa arquivo grande ou de outro tipo antes de enviar e anexa PDF válido", async () => {
    renderDocuments();
    const input = await screen.findByLabelText(/Arquivo PDF, até 10 MB/);
    const big = new File(["x"], "grande.pdf", { type: "application/pdf" });
    Object.defineProperty(big, "size", { value: 10 * 1024 * 1024 + 1 });
    fireEvent.change(input, { target: { files: [big] } });
    expect(screen.getByRole("alert")).toHaveTextContent("passa de 10 MB");
    fireEvent.change(input, { target: { files: [new File(["x"], "nota.txt", { type: "text/plain" })] } });
    expect(screen.getByRole("alert")).toHaveTextContent("Envie um arquivo PDF");
    expect(screen.getByRole("button", { name: "Anexar documento" })).toBeDisabled();
    fireEvent.change(input, { target: { files: [new File(["%PDF"], "laudo.pdf", { type: "application/pdf" })] } });
    fireEvent.click(screen.getByRole("button", { name: "Anexar documento" }));
    await waitFor(() => expect(api.uploadPatientDocument).toHaveBeenCalledWith(7, { title: "laudo", content_base64: "JVBERg==" }));
  });

  it("lê as páginas digitalizadas e extrai de novo em seguida", async () => {
    api.fetchPatientDocuments.mockResolvedValue([{ ...document, scans: { pending: [2, 3], available: true } }]);
    api.readPatientDocumentScans.mockResolvedValue(document);
    api.extractPatientDocument.mockResolvedValue(extraction);
    renderDocuments();
    fireEvent.click(await screen.findByRole("button", { name: "Ler 2 páginas digitalizadas" }));
    await waitFor(() => expect(api.extractPatientDocument).toHaveBeenCalledWith(7, 2));
    expect(api.readPatientDocumentScans).toHaveBeenCalledWith(7, 2);
    expect(await screen.findByRole("heading", { name: "Itens encontrados" })).toBeVisible();
  });

  it("explica quando este servidor não lê imagem e quando a leitura está ocupada", async () => {
    api.fetchPatientDocuments.mockResolvedValue([{ ...document, scans: { pending: [2], available: false } }]);
    const first = renderDocuments();
    expect(await screen.findByText(/1 página digitalizada não foi lida/)).toBeVisible();
    expect(screen.queryByRole("button", { name: /Ler 1 página/ })).not.toBeInTheDocument();
    first.unmount();

    api.fetchPatientDocuments.mockResolvedValue([{ ...document, scans: { pending: [2], available: true } }]);
    api.readPatientDocumentScans.mockRejectedValue(httpError(429));
    renderDocuments();
    fireEvent.click(await screen.findByRole("button", { name: "Ler 1 página digitalizada" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Outras páginas estão sendo lidas agora");
    expect(api.extractPatientDocument).not.toHaveBeenCalled();
  });

  it("número ou palavra incerta lida de imagem fica fora do marcar todos", async () => {
    api.fetchPatientDocumentExtraction.mockResolvedValue({
      ...extraction,
      extracted_entities: { lab_results: ["Creatinina 14 mg/dL", "Cultura negativa", "Urina clara", "TSH normal"] },
      candidates: [
        { category: "lab_results", value: "Creatinina 14 mg/dL", assertion: "affirmed", page: 1, excerpt: "Creatinina 14 mg/dL", from_image: true, uncertain: false },
        { category: "lab_results", value: "Cultura negativa", assertion: "affirmed", page: 1, excerpt: "Cultura negativa", from_image: true, uncertain: true },
        { category: "lab_results", value: "Urina clara", assertion: "affirmed", page: 1, excerpt: "Urina clara", from_image: true, uncertain: false },
      ],
    });
    renderDocuments();
    await openReview();
    fireEvent.click(await screen.findByRole("checkbox", { name: "Marcar os demais em exames laboratoriais" }));
    expect(screen.getByRole("checkbox", { name: /Urina clara/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /TSH normal/ })).toBeChecked();
    const number = screen.getByRole("checkbox", { name: /Creatinina 14/ });
    expect(number).not.toBeChecked();
    expect(number).toHaveAccessibleName(/Compare o número com o original/);
    expect(screen.getByRole("checkbox", { name: /Cultura negativa/ })).not.toBeChecked();
    fireEvent.click(number);
    expect(screen.getByRole("button", { name: "Registrar 3 aceitos e 1 rejeitados" })).toBeEnabled();
  });

  it("avisa nome diferente, contradição, texto repetido e páginas lidas de imagem", async () => {
    api.fetchPatientDocuments.mockResolvedValue([document, { ...document, id: 5, title: "Laudo antigo" }]);
    api.fetchPatientDocumentExtraction.mockResolvedValue({
      ...extraction,
      coverage: {
        omitted_over_limit: {}, same_text_as: [5],
        identity: { status: "mismatch", stated: "Fulana de Teste" },
        conflicts: [
          { category: "allergies", value: "penicilina", with: "chart" },
          { category: "conditions", value: "asma", with: "document" },
        ],
        pages: { pages_total: 3, pages_needing_ocr: [], pages_failed: [], pages_truncated: [], pages_not_read: 0,
          pages_from_image: [1, 2], pages_unreadable: [3], pages_in_columns: [2], complete: false },
      },
    });
    renderDocuments();
    fireEvent.click((await screen.findAllByRole("button", { name: "Revisar itens" }))[0]);
    expect(await screen.findByRole("alert")).toHaveTextContent("Fulana de Teste");
    expect(screen.getByText(/penicilina: consta no prontuário, mas o documento nega/)).toBeVisible();
    expect(screen.getByText(/asma: o documento afirma e nega/)).toBeVisible();
    expect(screen.getByText(/mesmo texto de: Laudo antigo/)).toBeVisible();
    expect(screen.getByText(/Páginas lidas de imagem: 1, 2/)).toBeVisible();
    expect(screen.getByText(/Páginas digitalizadas ilegíveis: 3/)).toBeVisible();
    expect(screen.getByText(/lidas como colunas: 2/)).toBeVisible();
  });

  it("sem capacidade de escrita, mostra a decisão registrada e nenhum controle", async () => {
    api.fetchPatientDocuments.mockResolvedValue([{ ...document, review_status: "reviewed" }]);
    api.fetchPatientDocumentExtraction.mockResolvedValue({
      ...extraction, review_status: "reviewed",
      accepted_entities: { allergies: ["Dipirona"] }, rejected_entities: { medications: ["Losartana"] },
    });
    await i18n.changeLanguage("en-US");
    renderDocuments(false);
    await openReview("See review");
    expect(await screen.findByText("Accepted (1)")).toBeVisible();
    expect(screen.getByText("Rejected (1)")).toBeVisible();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Attach|Extract/ })).not.toBeInTheDocument();
  });
});
