import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { AxiosError, type AxiosResponse } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "../i18n";
import PatientDocuments from "./PatientDocuments";

const api = vi.hoisted(() => ({
  createPatientDocument: vi.fn(), downloadPatientDocument: vi.fn(), extractPatientDocument: vi.fn(),
  fetchPatientDocumentExtraction: vi.fn(), fetchPatientDocuments: vi.fn(),
  reviewPatientDocumentExtraction: vi.fn(), uploadPatientDocument: vi.fn(),
}));
vi.mock("../services/api", () => api);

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
