import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import PortalApp from "./PortalApp";
import { photosToPdf } from "./photoPdf";
import { refuse, sent, server, startServer, type Call } from "../test/httpServer";
import type { Me, PortalAppointment } from "./types";

vi.mock("axios", async (original) => (await import("../test/httpServer")).fakeTransport(original));

const me: Me = {
  account_id: 70, name: "Ana Fictícia", email: "ana@portal.test", locale: "pt-BR", institution_id: "clinica", institution_name: "Clínica Teste",
  timezone: "America/Sao_Paulo", contact: "Ramal 10", cancel_notice_hours: 24, password_changed_at: null, password_reset_by_clinic_at: null,
  read_only: false, pending_notices: 0,
  people: [
    { patient_id: 1, name: "Ana Fictícia", relation: "self", scopes: ["appointments", "documents", "requests"], valid_until: null },
    // Fim do dia 31/03 em São Paulo é 03:00 do dia 1º em UTC.
    { patient_id: 2, name: "Beto Fictício", relation: "authorized", scopes: ["appointments", "requests"], valid_until: "2027-04-01T03:00:00Z" },
  ],
};
const visit: PortalAppointment = {
  id: 8, status: "scheduled", version: 2, starts_at: "2027-01-05T00:00:00Z", ends_at: "2027-01-05T00:30:00Z", timezone: "Asia/Tokyo",
  location_name: "Unidade Norte", service_name: "Consulta", practitioner_name: "Dra. Lia", can_confirm: true, can_cancel: true, is_over: false, return_suggested_on: null,
};

function open(path: string) {
  window.history.replaceState(null, "", path);
  return render(<PortalApp />);
}

beforeEach(() => {
  vi.stubGlobal("scrollTo", vi.fn());
  startServer({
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
  });
});

describe("entrada no portal", () => {
  it("entra, lê o aviso e só então chega aos dados", async () => {
    let inside: Me | null = null;
    server.routes["GET /me"] = () => inside ?? refuse(401, "portal_session_ended");
    server.routes["POST /login"] = ({ body }: Call) => {
      if (body?.password !== "senha-certa") return refuse(401, "portal_login_failed");
      inside = { ...me, pending_notices: 1 };
    };
    const notice = { id: 3, kind: "notice", title: "Como cuidamos dos dados", purpose: "Explicar", body: "Texto do aviso", version: 1, published_at: "2026-12-01T00:00:00Z", accepted: null, decided_at: null };
    server.routes["GET /account/terms"] = [notice];
    server.routes["POST /account/terms/3"] = () => { inside = me; return [{ ...notice, accepted: true }]; };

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

  it("oferece outra tentativa se a conta não recarrega depois do aviso", async () => {
    let state: unknown = { ...me, pending_notices: 1 };
    server.routes["GET /me"] = () => state;
    server.routes["GET /account/terms"] = [{ id: 3, kind: "notice", title: "Aviso", purpose: "Explicar", body: "Texto", version: 1, published_at: "2026-12-01T00:00:00Z", accepted: true, decided_at: "2026-12-02T00:00:00Z" }];
    open("/portal/clinica");
    const again = await screen.findByRole("button", { name: "Tentar de novo" });
    state = me;
    fireEvent.click(again);
    expect(await screen.findByRole("heading", { name: "Horários" })).toBeTruthy();
  });

  it("não aproveita a entrada de outra clínica", async () => {
    open("/portal/outra");
    expect(await screen.findByRole("heading", { name: "Entrar no portal" })).toBeTruthy();
    expect(screen.queryByText("Clínica Teste")).toBeNull();
  });

  it("aceita o convite com o código que só existe no fragmento do endereço", async () => {
    const token = "t".repeat(43);
    server.routes["POST /invitations/preview"] = { institution_id: "clinica", institution_name: "Clínica Teste", name: "Caio", email: "caio@portal.test", relation: "legal_representative", has_account: false };
    server.routes["POST /invitations/accept"] = ({ body }: Call) => (body?.birth_date === "2019-05-06" ? undefined : refuse(403, "birth_date_mismatch"));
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
    server.routes["GET /patients/1/requests"] = refuse(401, "portal_session_ended");
    fireEvent.click(screen.getByRole("link", { name: "Pedidos" }));
    expect(await screen.findByText(/Sua entrada terminou/)).toBeTruthy();
    expect(screen.queryByText("Ana Fictícia")).toBeNull();
  });
});

describe("de quem são os dados", () => {
  it("não age pela conta que entrou depois em outra aba", async () => {
    open("/portal/clinica");
    await screen.findByText("Terça-feira, 5 de janeiro");
    expect(sent("GET /me")[0].headers["X-Portal-Account"]).toBeUndefined();
    expect(sent("GET /patients/1/appointments")[0].headers["X-Portal-Account"]).toBe("70");
    const other: Me = { ...me, account_id: 71, name: "Davi Fictício", people: [{ ...me.people[0], patient_id: 5, name: "Davi Fictício" }] };
    server.routes["GET /me"] = other;
    server.routes["GET /patients/5/appointments"] = [];
    server.routes["POST /appointments/8/confirm"] = refuse(409, "account_changed");
    fireEvent.click(screen.getByRole("button", { name: "Confirmar presença" }));
    expect(await screen.findByText("Nenhum horário marcado.")).toBeTruthy();
    expect(screen.queryByText("Terça-feira, 5 de janeiro")).toBeNull();
    expect(sent("GET /patients/5/appointments")[0].headers["X-Portal-Account"]).toBe("71");
  });

  it("abre um documento já na pessoa a quem ele pertence", async () => {
    server.routes["GET /me"] = { ...me, people: [me.people[0], { ...me.people[1], scopes: ["documents"] }] };
    server.routes["GET /shares/9"] = {
      id: 9, patient_id: 2, kind: "guidance", title: "Preparo", shared_by_name: "Dra. Lia", created_at: "2026-12-30T12:00:00Z",
      valid_until: null, opened: true, text: "Jejum de oito horas", record: null, outdated: false, download_code: null,
    };
    open("/portal/clinica/documentos/9");
    expect(await screen.findByRole("heading", { name: "Preparo: Beto Fictício" })).toBeTruthy();
    expect((screen.getByLabelText("De quem são os dados") as HTMLSelectElement).value).toBe("2");
    fireEvent.change(screen.getByLabelText("De quem são os dados"), { target: { value: "1" } });
    expect(await screen.findByRole("heading", { name: "Documentos liberados" })).toBeTruthy();
    expect(screen.queryByText("Jejum de oito horas")).toBeNull();
  });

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
    server.routes["POST /patients/2/requests"] = {};
    open("/portal/clinica/pedidos");
    fireEvent.change(await screen.findByLabelText("Explique o pedido"), { target: { value: "Só sobre mim" } });
    fireEvent.change(screen.getByLabelText("De quem são os dados"), { target: { value: "2" } });
    expect((screen.getByLabelText("Explique o pedido") as HTMLTextAreaElement).value).toBe("");
  });
});

describe("horários", () => {
  it("separa o que já passou, com o nome certo, e só sugere o retorno da última consulta", async () => {
    const done = { ...visit, is_over: true, can_confirm: false, can_cancel: false };
    server.routes["GET /patients/1/appointments"] = [
      { ...done, id: 7, status: "requested" },
      { ...done, id: 6, status: "scheduled" },
      { ...done, id: 5, status: "completed" },
      { ...done, id: 4, status: "completed", return_suggested_on: "2026-06-10" },
    ];
    open("/portal/clinica");
    expect(await screen.findByText("Nenhum horário marcado.")).toBeTruthy();
    expect(screen.queryByRole("article")).toBeNull();
    expect(screen.getByText("Passou sem resposta da clínica")).toBeTruthy();
    expect(screen.getByText("Já passou")).toBeTruthy();
    expect(screen.queryByText(/sugeriu um retorno/)).toBeNull();
  });

  it("continua as datas de onde a lista parou e volta pelo mesmo caminho", async () => {
    server.routes["GET /patients/1/booking-options"] = { services: [{ id: 4, name: "Consulta", duration_minutes: 30 }], locations: [{ id: 5, name: "Unidade Norte" }] };
    server.routes["GET /patients/1/slots"] = { timezone: "Asia/Tokyo", slots: [], next_from: "2027-02-03" };
    open("/portal/clinica/marcar");
    fireEvent.click(await screen.findByRole("button", { name: "Datas seguintes" }));
    fireEvent.click(await screen.findByRole("button", { name: "Datas anteriores" }));
    const asked = () => sent("GET /patients/1/slots").map((call) => call.params.date_from);
    await waitFor(() => expect(asked()).toHaveLength(3));
    expect(asked()[1]).toBe("2027-02-03");
    expect(asked()[2]).toBe(asked()[0]);
  });

  it("mostra a hora do lugar e pergunta antes de liberar o horário", async () => {
    server.routes["POST /appointments/8/cancel"] = { ...visit, status: "cancelled" };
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
    server.routes["GET /patients/1/booking-options"] = { services: [{ id: 4, name: "Consulta", duration_minutes: 30 }], locations: [{ id: 5, name: "Unidade Norte" }] };
    server.routes["GET /patients/1/slots"] = { timezone: "Asia/Tokyo", slots, next_from: "2027-01-05" };
    server.routes["POST /patients/1/appointments"] = refuse(409, "slot_taken");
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
    server.routes["GET /shares/6"] = () => ({
      id: 6, patient_id: 1, kind: "document", title: "Laudo", shared_by_name: "Dra. Lia", created_at: "2026-12-30T12:00:00Z", valid_until: null,
      opened: true, text: null, record: null, outdated: true, download_code: `codigo-${(opened += 1)}`,
    });
    server.routes["GET /shares/6/file"] = ({ params }: Call) => (params.code === "codigo-2" ? "ok" : refuse(410, "download_expired"));
    open("/portal/clinica/documentos/6");
    fireEvent.click(await screen.findByRole("button", { name: "Baixar o arquivo" }));
    await waitFor(() => expect(createObjectURL).toHaveBeenCalledOnce());
    expect(screen.getByText(/recebeu um complemento/)).toBeTruthy();
    // Na segunda vez o servidor recusa: o motivo vem dentro de um arquivo e ainda assim é lido.
    fireEvent.click(screen.getByRole("button", { name: "Baixar o arquivo" }));
    expect((await screen.findByRole("alert")).textContent).toContain("O tempo para baixar passou");
  });

  it("recusa PDF junto com foto e manda um PDF com o nome dado", async () => {
    server.routes["POST /patients/1/uploads"] = {};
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
  beforeEach(() => {
    server.routes["GET /account/sessions"] = [];
    server.routes["GET /account/terms"] = [];
  });

  it("não deixa um telefone escondido impedir de desligar os avisos", async () => {
    const current = { by_email: false, by_sms: true, by_whatsapp: false, phone: "+5511900000000", timezone: "America/Sao_Paulo", quiet_start: 21, quiet_end: 8, email_failed_at: null, phone_failed_at: null };
    server.routes["GET /account/preferences"] = current;
    server.routes["PUT /account/preferences"] = ({ body }: Call) => ({ ...current, ...body });
    open("/portal/clinica/conta");
    fireEvent.change(await screen.findByLabelText("Telefone com código do país"), { target: { value: "+55 11 9" } });
    fireEvent.click(screen.getByLabelText("SMS"));
    fireEvent.click(screen.getByRole("button", { name: "Salvar escolhas" }));
    await screen.findByText("Escolhas salvas.");
    expect(sent("PUT /account/preferences")[0].body).toMatchObject({ by_sms: false, phone: "+5511900000000" });
  });

  it("conta que a clínica trocou a senha mesmo depois de outra troca", async () => {
    server.routes["GET /me"] = { ...me, password_changed_at: "2026-12-20T12:00:00Z", password_reset_by_clinic_at: "2026-12-10T12:00:00Z" };
    open("/portal/clinica/conta");
    expect(await screen.findByText("Trocada em 20 de dezembro de 2026.")).toBeTruthy();
    expect(screen.getByText(/10 de dezembro de 2026.*link criado pela clínica/)).toBeTruthy();
  });

  it("só oferece a cópia a quem o vínculo deixa", async () => {
    server.routes["GET /me"] = { ...me, people: [me.people[0], { ...me.people[1], scopes: ["appointments"] }] };
    open("/portal/clinica/conta");
    await screen.findByRole("heading", { name: "Baixar uma cópia" });
    fireEvent.change(screen.getByLabelText("De quem são os dados"), { target: { value: "2" } });
    await waitFor(() => expect(screen.queryByRole("heading", { name: "Baixar uma cópia" })).toBeNull());
  });

  it("manda o telefone sem enfeites e só liga o canal escolhido", async () => {
    const current = { by_email: false, by_sms: false, by_whatsapp: false, phone: null, timezone: "America/Sao_Paulo", quiet_start: 21, quiet_end: 8, email_failed_at: null, phone_failed_at: null };
    server.routes["GET /account/preferences"] = current;
    server.routes["GET /account/sessions"] = [{ id: 1, device: "Chrome, Android", created_at: "2026-12-31T12:00:00Z", expires_at: "2026-12-31T16:00:00Z", current: true }];
    server.routes["GET /account/terms"] = [];
    server.routes["PUT /account/preferences"] = ({ body }: Call) => ({ ...current, ...body });
    open("/portal/clinica/conta");
    fireEvent.click(await screen.findByLabelText("SMS"));
    fireEvent.change(screen.getByLabelText("Telefone com código do país"), { target: { value: "+55 (11) 90000-0000" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar escolhas" }));
    expect(await screen.findByText("Escolhas salvas.")).toBeTruthy();
    expect(sent("PUT /account/preferences")[0].body).toMatchObject({ by_email: false, by_sms: true, by_whatsapp: false, phone: "+5511900000000", locale: "pt-BR" });
  });
});
