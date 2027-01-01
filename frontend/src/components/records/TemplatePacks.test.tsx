import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { fakeTransport, refuse, sent, server, startServer } from "../../test/httpServer";
import type { RecordTemplate } from "../../types/record";
import TemplatePacks from "./TemplatePacks";

vi.mock("axios", (original) => fakeTransport(original));

const version = { id: 1, number: 1, status: "published", form: { sections: [] }, form_sha256: "", published_at: null };
const template = { id: 5, title: "Triagem", active: true, profession: null, record_class: "chart", retention_years: null, retention_basis: null, published: version, draft: null } as unknown as RecordTemplate;
const pack = { format: "prescripta.pack/1", id: "org.example.a", version: "1.2.0", name: "Pacote Fictício", publisher: "Exemplo", license: "CC0-1.0", locale: "pt-BR", description: "Sem revisão.", templates: [{ title: "Primeira consulta", form: {} }, { title: "Retorno", form: {} }] };

const show = () => render(<QueryClientProvider client={new QueryClient()}><TemplatePacks templates={[template, { ...template, id: 6, title: "Só rascunho", published: null }]} /></QueryClientProvider>);
const choose = (content: string) => fireEvent.change(screen.getByLabelText("Arquivo do pacote"), { target: { files: [new File([content], "pacote.json")] } });

beforeEach(() => startServer({ "POST /record-templates/packs": [] }));

it("mostra o que o arquivo traz antes de qualquer envio", async () => {
  show();
  choose(JSON.stringify(pack));
  expect(await screen.findByText("Pacote Fictício")).toBeInTheDocument();
  expect(screen.getByText(/1\.2\.0.*Exemplo.*CC0-1\.0/)).toBeInTheDocument();
  expect(screen.getByText("Primeira consulta")).toBeInTheDocument();
  expect(server.calls).toHaveLength(0);
  fireEvent.click(screen.getByRole("button", { name: "Adicionar como rascunho" }));
  expect(await screen.findByText(/Confira e publique/)).toBeInTheDocument();
  expect(sent("POST /record-templates/packs")[0].body).toEqual(pack);
  expect(screen.queryByText("Primeira consulta")).toBeNull();
});

it.each(["não é json", "[]", JSON.stringify({ ...pack, format: "outro/9" }), JSON.stringify({ ...pack, templates: "x" }), JSON.stringify({ ...pack, templates: [null] }), JSON.stringify({ ...pack, name: { pt: "x" } })])("arquivo que não é pacote não chega ao servidor: %s", async (content) => {
  show();
  choose(content);
  expect(await screen.findByRole("alert")).toHaveTextContent("não é um pacote");
  expect(screen.queryByRole("button", { name: "Adicionar como rascunho" })).toBeNull();
});

it("a recusa do servidor aparece com o motivo", async () => {
  server.routes["POST /record-templates/packs"] = refuse(409, "duplicate_title");
  show();
  choose(JSON.stringify(pack));
  fireEvent.click(await screen.findByRole("button", { name: "Adicionar como rascunho" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Já existe um modelo com este nome.");
});

it("exporta só o que está publicado", async () => {
  const link = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
  server.routes["POST /record-templates/packs/export"] = pack;
  show();
  fireEvent.click(screen.getByRole("button", { name: "Exportar modelos" }));
  expect(screen.queryByRole("checkbox", { name: "Só rascunho" })).toBeNull();
  expect(screen.getByRole("button", { name: "Baixar pacote" })).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox", { name: "Triagem" }));
  for (const [label, value] of [["Nome do pacote", "Meu pacote"], ["Identificador", "org.example.meu"], ["Quem publica", "Clínica Fictícia"]]) fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fireEvent.click(screen.getByRole("button", { name: "Baixar pacote" }));
  await waitFor(() => expect(link).toHaveBeenCalledOnce());
  expect(sent("POST /record-templates/packs/export")[0].body).toMatchObject({ id: "org.example.meu", name: "Meu pacote", publisher: "Clínica Fictícia", version: "1.0.0", locale: "pt-BR", template_ids: [5] });
});
