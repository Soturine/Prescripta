import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";

import PortalApp from "./PortalApp";
import { photosToPdf } from "./photoPdf";
import type { Me, PortalAppointment } from "./types";

type Call = { method: string; path: string; body: Record<string, unknown> | null; params: Record<string, unknown> };
type Reply = unknown | ((call: Call) => unknown);
class Refusal {
  constructor(readonly status: number, readonly code: string) {}
}

const server = vi.hoisted(() => ({ answer: null as unknown }));
// O cliente do portal é o de verdade; só o transporte é trocado.
vi.mock("axios", async (original) => {
  const actual = await original<typeof import("axios")>();
  actual.default.defaults.adapter = (config) => (server.answer as (config: InternalAxiosRequestConfig) => Promise<AxiosResponse>)(config);
  return actual;
});

let routes: Record<string, Reply>;
let calls: Call[];

const refuse = (status: number, code: string) => new Refusal(status, code);
const sent = (path: string) => calls.filter((call) => `${call.method} ${call.path}` === path);

const me: Me = {
  name: "Ana Fictícia", email: "ana@portal.test", locale: "pt-BR", institution_id: "clinica", institution_name: "Clínica Teste",
  timezone: "America/Sao_Paulo", contact: "Ramal 10", cancel_notice_hours: 24, password_changed_at: null, password_changed_by_clinic: false,
  read_only: false, pending_notices: 0,
  people: [
    { patient_id: 1, name: "Ana Fictícia", relation: "self", scopes: ["appointments", "documents", "requests"], valid_until: null },
    // Fim do dia 31/03 em São Paulo é 03:00 do dia 1º em UTC.
    { patient_id: 2, name: "Beto Fictício", relation: "authorized", scopes: ["appointments", "requests"], valid_until: "2027-04-01T03:00:00Z" },
  ],
};
const visit: PortalAppointment = {
  id: 8, status: "scheduled", version: 2, starts_at: "2027-01-05T00:00:00Z", ends_at: "2027-01-05T00:30:00Z", timezone: "Asia/Tokyo",
  location_name: "Unidade Norte", service_name: "Consulta", practitioner_name: "Dra. Lia", can_confirm: true, can_cancel: true, return_suggested_on: null,
};

function open(path: string) {
  window.history.replaceState(null, "", path);
  return render(<PortalApp />);
}

beforeEach(() => {
  calls = [];
  vi.stubGlobal("scrollTo", vi.fn());
  routes = {
    "GET /me": me,
    "GET /demo-accounts": [],
    "GET /patients/1/appointments": [visit],
    "GET /patients/2/appointments": [],
    "GET /patients/1/requests": [],
    "GET /patients/2/requests": [],
    "GET /patients/1/profile": { name: "Ana Fictícia", birth_date: "1990-02-03", phone: null, email: null },
    "GET /patients/2/profile": { name: "Beto Fictício", birth_date: null, phone: null, email: null },
    "GET /patients/1/shares": [],
    "GET /patients/1/uploads": [],
  };
  server.answer = async (config: InternalAxiosRequestConfig) => {
    const call: Call = {
      method: config.method!.toUpperCase(), path: config.url!, params: config.params ?? {},
      body: typeof config.data === "string" ? JSON.parse(config.data) : null,
    };
    calls.push(call);
    const route = routes[`${call.method} ${call.path}`];
    let data = route === undefined ? refuse(404, "not_found") : typeof route === "function" ? route(call) : route;
    const refused = data instanceof Refusal ? data : null;
    if (refused) data = { detail: { code: refused.code, message: "texto do servidor" } };
    if (config.responseType === "blob") data = new Blob([refused ? JSON.stringify(data) : "conteudo"]);
    const response = { data, status: refused?.status ?? 200, statusText: "", headers: {}, config } as AxiosResponse;
    if (refused) throw new AxiosError("recusado", undefined, config, undefined, response);
    return response;
  };
});

describe("entrada no portal", () => {
  it("entra, lê o aviso e só então chega aos dados", async () => {
    let inside: Me | null = null;
    routes["GET /me"] = () => inside ?? refuse(401, "portal_session_ended");
    routes["POST /login"] = ({ body }: Call) => {
      if (body?.password !== "senha-certa") return refuse(401, "portal_login_failed");
      inside = { ...me, pending_notices: 1 };
    };
    const notice = { id: 3, key: "aviso", kind: "notice", title: "Como cuidamos dos dados", purpose: "Explicar", body: "Texto do aviso", version: 1, published_at: "2026-12-01T00:00:00Z", accepted: null, decided_at: null };
    routes["GET /account/terms"] = [notice];
    routes["POST /account/terms/3"] = () => { inside = me; return [{ ...notice, accepted: true }]; };

    open("/portal/clinica");
    fireEvent.change(await screen.findByLabelText("E-mail"), { target: { value: "ana@portal.test" } });
    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "errada" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect((await screen.findByRole("alert")).textContent).toBe("E-mail ou senha não conferem.");

    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "senha-certa" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    fireEvent.click(await screen.findByRole("button", { name: "Li e quero continuar" }));
    expect(await screen.findByRole("heading", { name: "Horários" })).toBeTruthy();
    expect(sent("POST /login")[1].body).toEqual({ institution_id: "clinica", email: "ana@portal.test", password: "senha-certa" });
    expect(sent("GET /patients/1/appointments")).toHaveLength(1);
  });

  it("não aproveita a entrada de outra clínica", async () => {
    open("/portal/outra");
    expect(await screen.findByRole("heading", { name: "Entrar no portal" })).toBeTruthy();
    expect(screen.queryByText("Clínica Teste")).toBeNull();
  });

  it("aceita o convite com o código que só existe no fragmento do endereço", async () => {
    const token = "t".repeat(43);
    routes["POST /invitations/preview"] = { institution_id: "clinica", institution_name: "Clínica Teste", name: "Caio", email: "caio@portal.test", relation: "legal_representative", has_account: false };
    routes["POST /invitations/accept"] = ({ body }: Call) => (body?.birth_date === "2019-05-06" ? undefined : refuse(403, "birth_date_mismatch"));
    open(`/portal/clinica/convite#${token}`);
    const birth = await screen.findByLabelText("Data de nascimento do paciente");
    fireEvent.change(birth, { target: { value: "2019-05-07" } });
    fireEvent.change(screen.getByLabelText("Crie uma senha"), { target: { value: "frase curta" } });
    fireEvent.click(screen.getByRole("button", { name: "Criar acesso e entrar" }));
    expect((await screen.findByRole("alert")).textContent).toContain("não confere");
    fireEvent.change(birth, { target: { value: "2019-05-06" } });
    fireEvent.click(screen.getByRole("button", { name: "Criar acesso e entrar" }));
    expect(await screen.findByRole("heading", { name: "Horários" })).toBeTruthy();
    expect(window.location.hash).toBe("");
    expect(sent("POST /invitations/accept")[1].body).toEqual({ token, birth_date: "2019-05-06", password: "frase curta", locale: "pt-BR" });
  });

  it("some com os dados quando a entrada acaba no meio do uso", async () => {
    open("/portal/clinica");
    expect(await screen.findByText("Terça-feira, 5 de janeiro")).toBeTruthy();
    routes["GET /patients/1/requests"] = refuse(401, "portal_session_ended");
    fireEvent.click(screen.getByRole("link", { name: "Pedidos" }));
    expect(await screen.findByText(/Sua entrada terminou/)).toBeTruthy();
    expect(screen.queryByText("Ana Fictícia")).toBeNull();
  });
});

describe("de quem são os dados", () => {
  it("diz sempre de quem é a tela e só oferece o que o vínculo alcança", async () => {
    open("/portal/clinica");
    const picker = await screen.findByLabelText("De quem são os dados");
    expect(screen.getByRole("link", { name: "Documentos" })).toBeTruthy();
    fireEvent.change(picker, { target: { value: "2" } });
    expect(await screen.findByRole("heading", { name: "Horários: Beto Fictício" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Documentos" })).toBeNull();
    expect(screen.getByText(/O acesso vale até 31 de março de 2027/)).toBeTruthy();
    expect(screen.queryByText("Terça-feira, 5 de janeiro")).toBeNull();
  });

  it("não leva o que foi escrito para uma pessoa ao pedido de outra", async () => {
    routes["POST /patients/2/requests"] = {};
    open("/portal/clinica/pedidos");
    fireEvent.change(await screen.findByLabelText("Explique o pedido"), { target: { value: "Só sobre mim" } });
    fireEvent.change(screen.getByLabelText("De quem são os dados"), { target: { value: "2" } });
    expect((screen.getByLabelText("Explique o pedido") as HTMLTextAreaElement).value).toBe("");
  });
});

describe("horários", () => {
  it("mostra a hora do lugar e pergunta antes de liberar o horário", async () => {
    routes["POST /appointments/8/cancel"] = { ...visit, status: "cancelled" };
    open("/portal/clinica");
    const card = await screen.findByRole("article");
    // Meia-noite em UTC são nove da manhã em Tóquio.
    expect(within(card).getByText("09:00")).toBeTruthy();
    fireEvent.click(within(card).getByRole("button", { name: "Cancelar horário" }));
    expect(sent("POST /appointments/8/cancel")).toHaveLength(0);
    fireEvent.click(within(card).getByRole("button", { name: "Liberar o horário" }));
    await waitFor(() => expect(sent("POST /appointments/8/cancel")[0]?.body).toEqual({ expected_version: 2 }));
    await waitFor(() => expect(sent("GET /patients/1/appointments")).toHaveLength(2));
  });

  it("pede o horário escolhido e, se ele foi ocupado, explica e busca de novo", async () => {
    const slots = [
      { starts_at: "2027-01-05T00:00:00Z", practitioner_id: 7, practitioner_name: "Dra. Lia" },
      { starts_at: "2027-01-05T00:00:00Z", practitioner_id: 9, practitioner_name: "Dr. Noé" },
    ];
    routes["GET /patients/1/booking-options"] = { services: [{ id: 4, name: "Consulta", duration_minutes: 30 }], locations: [{ id: 5, name: "Unidade Norte" }] };
    routes["GET /patients/1/slots"] = { timezone: "Asia/Tokyo", slots };
    routes["POST /patients/1/appointments"] = refuse(409, "slot_taken");
    open("/portal/clinica/marcar");
    fireEvent.change(await screen.findByLabelText("Com quem?"), { target: { value: "9" } });
    expect(screen.queryByRole("button", { name: /Dra\. Lia/ })).toBeNull();
    const chosen = await screen.findByRole("button", { name: /09:00.*Dr\. Noé/ });
    fireEvent.click(chosen);
    fireEvent.click(screen.getByRole("button", { name: "Enviar pedido" }));
    expect((await screen.findByRole("alert")).textContent).toContain("acabou de ser ocupado");
    expect(sent("POST /patients/1/appointments")[0].body).toEqual({ service_id: 4, location_id: 5, practitioner_id: 9, starts_at: slots[1].starts_at });
    expect(sent("GET /patients/1/slots")).toHaveLength(2);
    expect((screen.getByRole("button", { name: "Enviar pedido" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("documentos", () => {
  it("pede um código novo a cada vez que o arquivo é baixado", async () => {
    const createObjectURL = vi.fn(() => "blob:teste");
    Object.defineProperty(URL, "createObjectURL", { configurable: true, value: createObjectURL });
    Object.defineProperty(URL, "revokeObjectURL", { configurable: true, value: vi.fn() });
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    let opened = 0;
    routes["GET /shares/6"] = () => ({
      id: 6, kind: "document", title: "Laudo", shared_by_name: "Dra. Lia", created_at: "2026-12-30T12:00:00Z", valid_until: null,
      opened: true, text: null, record: null, outdated: true, download_code: `codigo-${(opened += 1)}`,
    });
    routes["GET /shares/6/file"] = ({ params }: Call) => (params.code === "codigo-2" ? "ok" : refuse(410, "download_expired"));
    open("/portal/clinica/documentos/6");
    fireEvent.click(await screen.findByRole("button", { name: "Baixar o arquivo" }));
    await waitFor(() => expect(createObjectURL).toHaveBeenCalledOnce());
    expect(screen.getByText(/recebeu um complemento/)).toBeTruthy();
    // Na segunda vez o servidor recusa: o motivo vem dentro de um arquivo e ainda assim é lido.
    fireEvent.click(screen.getByRole("button", { name: "Baixar o arquivo" }));
    expect((await screen.findByRole("alert")).textContent).toContain("O tempo para baixar passou");
  });

  it("recusa PDF junto com foto e manda um PDF com o nome dado", async () => {
    routes["POST /patients/1/uploads"] = {};
    open("/portal/clinica/documentos");
    const pdf = new File(["%PDF-"], "exame.pdf", { type: "application/pdf" });
    const photo = new File(["x"], "foto.jpg", { type: "image/jpeg" });
    const picker = await screen.findByLabelText("PDF ou fotos");
    // O jsdom não vê o arquivo na validação do campo; o envio direto pula só essa parte.
    const send = () => fireEvent.submit(picker.closest("form")!);
    fireEvent.change(screen.getByLabelText("O que é"), { target: { value: " Exame de março " } });
    fireEvent.change(picker, { target: { files: [pdf, photo] } });
    send();
    expect((await screen.findByRole("alert")).textContent).toBe("Envie um PDF por vez, ou só fotos.");
    fireEvent.change(picker, { target: { files: [pdf] } });
    send();
    expect(await screen.findByText("Arquivo enviado. A clínica vai conferir.")).toBeTruthy();
    expect(sent("POST /patients/1/uploads").map((call) => call.body)).toEqual([{ title: "Exame de março", note: null, content_base64: btoa("%PDF-") }]);
  });

  it("monta um PDF cujos endereços internos apontam para o lugar certo", async () => {
    const jpeg = new Uint8Array([0xff, 0xd8, 0x00, 0x80, 0xff, 0xd9]);
    const bytes = new Uint8Array(await photosToPdf([{ jpeg, width: 100, height: 200 }, { jpeg, width: 300, height: 100 }]).arrayBuffer());
    const text = Array.from(bytes, (byte) => String.fromCharCode(byte)).join("");
    const table = Number(/startxref\n(\d+)/.exec(text)![1]);
    expect(text.slice(table, table + 4)).toBe("xref");
    const offsets = [...text.slice(table).matchAll(/^(\d{10}) 00000 n /gm)].map((match) => Number(match[1]));
    expect(offsets).toHaveLength(8);
    offsets.forEach((offset, index) => expect(text.slice(offset, offset + 8)).toBe(`${index + 1} 0 obj\n`));
    expect(text).toContain("/Count 2 /Kids [3 0 R 6 0 R]");
    expect(text).toContain("[0 0 595 1190]");
  });
});

describe("conta", () => {
  it("manda o telefone sem enfeites e só liga o canal escolhido", async () => {
    const current = { by_email: false, by_sms: false, by_whatsapp: false, phone: null, timezone: "America/Sao_Paulo", quiet_start: 21, quiet_end: 8, email_failed_at: null, phone_failed_at: null };
    routes["GET /account/preferences"] = current;
    routes["GET /account/sessions"] = [{ id: 1, device: "Chrome, Android", created_at: "2026-12-31T12:00:00Z", expires_at: "2026-12-31T16:00:00Z", current: true }];
    routes["GET /account/terms"] = [];
    routes["PUT /account/preferences"] = ({ body }: Call) => ({ ...current, ...body });
    open("/portal/clinica/conta");
    fireEvent.click(await screen.findByLabelText("SMS"));
    fireEvent.change(screen.getByLabelText("Telefone com código do país"), { target: { value: "+55 (11) 90000-0000" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar escolhas" }));
    expect(await screen.findByText("Escolhas salvas.")).toBeTruthy();
    expect(sent("PUT /account/preferences")[0].body).toMatchObject({ by_email: false, by_sms: true, by_whatsapp: false, phone: "+5511900000000", locale: "pt-BR" });
  });
});
