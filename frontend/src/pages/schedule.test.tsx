import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { AxiosError, type AxiosResponse } from "axios";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as clinic from "../services/clinic";
import type { Appointment, ClinicSetup } from "../types/clinic";
import type { Capability } from "../types/user";
import PublicBooking from "./PublicBooking";
import Schedule from "./Schedule";

const auth = vi.hoisted(() => ({ capabilities: [] as string[] }));
vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: { id: 7, organization: { timezone: "America/Manaus" } },
    can: (...wanted: string[]) => wanted.every((item) => auth.capabilities.includes(item)),
    canAny: (...wanted: string[]) => wanted.some((item) => auth.capabilities.includes(item)),
  }),
}));
vi.mock("../services/clinic", async (original) => {
  const actual = await original<typeof clinic>();
  const mocked = Object.fromEntries(
    Object.entries(actual).map(([key, value]) => [key, /^(clinicError|isConflict|problemText)/.test(key) ? value : vi.fn()]),
  );
  return mocked;
});

const setup: ClinicSetup = {
  locations: [{ id: 1, name: "Unidade Norte", timezone: "Asia/Tokyo" }],
  services: [{ id: 2, name: "Consulta", duration_minutes: 30, buffer_minutes: 10, portal_bookable: false }],
  resources: [],
  practitioners: [{ id: 7, name: "Dra. Lia" }],
  availabilities: [6].map((weekday) => ({
    id: weekday, practitioner_id: 7, location_id: 1, weekday, start_time: "08:00:00", end_time: "12:00:00",
    valid_from: "2026-01-01", valid_until: null,
  })),
  blocks: [],
  public_booking_enabled: false,
};
// 00:00Z é 09:00 em Tóquio: se a tela usasse o fuso do computador, o texto seria outro.
const appointment: Appointment = {
  id: 5, status: "checked_in", origin: "staff", version: 3, starts_at: "2027-01-05T00:00:00Z",
  ends_at: "2027-01-05T00:30:00Z", reminder_opt_in: false, patient: { id: 9, name: "Ana Fictícia" },
  practitioner: { id: 7, name: "Dra. Lia" }, location: setup.locations[0], service: setup.services[0],
  resource: null, encounter: null, series: null,
};

function show(capabilities: Capability[], path = "/schedule?date=2027-01-05") {
  auth.capabilities = capabilities;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>{path.startsWith("/booking") ? <PublicBooking /> : <Schedule />}</MemoryRouter>
    </QueryClientProvider>,
  );
}

function conflict(code: string) {
  return new AxiosError("409", undefined, undefined, undefined, {
    status: 409, data: { detail: { code } },
  } as AxiosResponse);
}

beforeEach(() => {
  window.localStorage.clear();
  vi.clearAllMocks();
  vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
  vi.mocked(clinic.fetchClinicSetup).mockResolvedValue(setup);
  vi.mocked(clinic.fetchAppointments).mockResolvedValue([appointment]);
  vi.mocked(clinic.fetchAppointmentEvents).mockResolvedValue([]);
});

describe("agenda", () => {
  it("lembra como a pessoa prefere ver a agenda, mas não o filtro que esconde gente", async () => {
    const first = show(["schedule.read_unit"]);
    fireEvent.click(await screen.findByRole("radio", { name: "Semana" }));
    fireEvent.change(screen.getByLabelText("Profissional"), { target: { value: "7" } });
    first.unmount();
    show(["schedule.read_unit"]);
    expect(await screen.findByRole("radio", { name: "Semana" })).toBeChecked();
    expect(screen.getByLabelText("Profissional")).toHaveValue("");
    // Abrir um dia da semana mostra o dia, sem mudar a preferência.
    fireEvent.click(within(await screen.findByRole("listitem", { name: /5 de janeiro/ })).getAllByRole("button")[0]);
    expect(screen.getByRole("radio", { name: "Dia" })).toBeChecked();
    expect(window.localStorage.getItem("prescripta:schedule-view")).toBe("week");
  });

  it("cadastra na recepção quem ainda não existe, só com dados administrativos", async () => {
    vi.mocked(clinic.searchDirectory).mockResolvedValue([]);
    vi.mocked(clinic.registerPatient)
      .mockRejectedValueOnce(conflict("duplicate_patient"))
      .mockResolvedValue({ id: 31, name: "Bia Fictícia", birth_date: "1990-02-03" });
    show(["schedule.read_unit", "schedule.manage"]);
    fireEvent.click(await screen.findByRole("button", { name: "Marcar horário" }));
    fireEvent.change(await screen.findByRole("searchbox"), { target: { value: "Bia Fictícia" } });
    fireEvent.click(await screen.findByText("Cadastrar paciente"));
    expect(screen.getByLabelText("Nome completo")).toHaveValue("Bia Fictícia");
    const submit = screen.getByRole("button", { name: "Cadastrar e escolher" });
    expect(submit).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Data de nascimento"), { target: { value: "1990-02-03" } });
    fireEvent.click(submit);
    expect(await screen.findByRole("alert")).toHaveTextContent("Já existe alguém com este nome");
    fireEvent.click(submit);
    expect(await screen.findByRole("button", { name: "Trocar paciente" })).toBeVisible();
    expect(clinic.registerPatient).toHaveBeenLastCalledWith({ name: "Bia Fictícia", birth_date: "1990-02-03", phone: null, email: null });
  });

  it("mostra a hora da unidade e pede o dia inteiro no fuso dela", async () => {
    show(["schedule.read_unit", "schedule.manage"]);
    const entry = await screen.findByRole("button", { name: /Ana Fictícia/ });
    expect(entry).toHaveTextContent("09:00");
    expect(entry).toHaveTextContent("Chegou");
    expect(clinic.fetchAppointments).toHaveBeenCalledWith(
      expect.objectContaining({ starts_from: "2027-01-04T15:00:00.000Z", starts_until: "2027-01-05T15:00:00.000Z" }),
    );
  });

  it("mostra o que impede cada data da série e só marca o que a pessoa decidiu", async () => {
    vi.mocked(clinic.searchDirectory).mockResolvedValue([{ id: 9, name: "Ana Fictícia", birth_date: null }]);
    vi.mocked(clinic.fetchSlots).mockResolvedValue([
      { starts_at: "2027-01-06T00:00:00Z", ends_at: "2027-01-06T00:30:00Z", practitioner: setup.practitioners[0] },
    ]);
    vi.mocked(clinic.previewSeries).mockResolvedValue([
      { date: "2027-01-06", starts_at: "2027-01-06T00:00:00Z", problem: null },
      { date: "2027-01-20", starts_at: "2027-01-20T00:00:00Z", problem: "blocked" },
      { date: "2027-02-03", starts_at: "2027-02-03T00:00:00Z", problem: null },
    ]);
    vi.mocked(clinic.bookSeries).mockResolvedValue([{ ...appointment, status: "scheduled" }, { ...appointment, id: 6, status: "scheduled" }]);
    show(["schedule.read_unit", "schedule.manage"]);
    fireEvent.click(await screen.findByRole("button", { name: "Marcar horário" }));
    fireEvent.change(await screen.findByRole("searchbox"), { target: { value: "Ana" } });
    fireEvent.click(await screen.findByRole("button", { name: /Ana Fictícia.*nascimento/ }));
    fireEvent.change(screen.getByLabelText("Serviço"), { target: { value: "2" } });
    const dialog = screen.getByRole("dialog");
    fireEvent.click(await within(dialog).findByRole("button", { name: /09:00/ }));
    fireEvent.change(screen.getByLabelText("Repetir"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Quantidade de datas"), { target: { value: "90" } });
    expect(screen.getByRole("alert")).toHaveTextContent("Escolha de 2 a 53 datas.");
    fireEvent.change(screen.getByLabelText("Quantidade de datas"), { target: { value: "3" } });
    expect(await screen.findByText("Há feriado, férias ou bloqueio neste horário.")).toBeVisible();
    expect(within(dialog).getByRole("button", { name: "Marcar horário" })).toBeDisabled();
    fireEvent.click(screen.getByLabelText(/^Pular .*20\/01\/2027/));
    fireEvent.click(await screen.findByRole("button", { name: "Marcar 2 horários" }));
    expect(await screen.findByText("2 horários marcados: Ana Fictícia.")).toBeVisible();
    expect(vi.mocked(clinic.bookSeries).mock.calls[0][0]).toMatchObject({ every_weeks: 2, count: 3, skip_dates: ["2027-01-20"], practitioner_id: 7 });
    expect(clinic.bookAppointment).not.toHaveBeenCalled();
  });

  it("aplica o cancelamento às próximas datas e conta o que ficou", async () => {
    const third = { ...appointment, status: "scheduled" as const, series: { id: 1, every_weeks: 1, count: 10, position: 3, detached: false } };
    vi.mocked(clinic.fetchAppointments).mockResolvedValue([third]);
    vi.mocked(clinic.changeSeries).mockResolvedValue({ changed: 7, kept: [12] });
    show(["schedule.read_unit", "schedule.manage"]);
    fireEvent.click(await screen.findByRole("button", { name: /Ana Fictícia/ }));
    expect(screen.getByText(/Data 3 de 10, toda semana/)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Cancelar horário" }));
    expect(screen.getByLabelText("Só esta data")).toBeChecked();
    fireEvent.click(screen.getByLabelText("Esta e as próximas"));
    fireEvent.change(screen.getByLabelText(/Motivo administrativo/), { target: { value: "patient_request" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancelar horário" }));
    expect(await screen.findByText(/^7 datas canceladas\. 1 ficou como estava/)).toBeVisible();
    expect(clinic.changeSeries).toHaveBeenCalledWith(third, "cancel", { reason_code: "patient_request" });
    expect(clinic.transitionAppointment).not.toHaveBeenCalled();
  });

  it("mantém a janela aberta e diz o que houve quando a rede cai no meio de uma ação", async () => {
    show(["schedule.read_unit", "schedule.manage"]);
    fireEvent.click(await screen.findByRole("button", { name: /Ana Fictícia/ }));
    fireEvent.click(screen.getByRole("button", { name: "Cancelar horário" }));
    const gone = new AxiosError("Network Error");
    vi.mocked(clinic.fetchClinicSetup).mockRejectedValue(gone);
    vi.mocked(clinic.fetchAppointments).mockRejectedValue(gone);
    vi.mocked(clinic.transitionAppointment).mockRejectedValue(gone);
    fireEvent.change(screen.getByLabelText(/Motivo administrativo/), { target: { value: "patient_request" } });
    const before = vi.mocked(clinic.fetchClinicSetup).mock.calls.length;
    fireEvent.click(screen.getByRole("button", { name: "Cancelar horário" }));
    await waitFor(() => expect(vi.mocked(clinic.fetchClinicSetup).mock.calls.length).toBeGreaterThan(before));
    const dialog = screen.getByRole("dialog");
    expect(await within(dialog).findByText(/Verifique a conexão/)).toBeVisible();
    expect(screen.getByLabelText(/Motivo administrativo/)).toHaveValue("patient_request");
  });

  it("relê a agenda quando as próximas datas não mudam e volta a valer só esta data", async () => {
    const third = { ...appointment, status: "scheduled" as const, series: { id: 1, every_weeks: 1, count: 10, position: 3, detached: false } };
    vi.mocked(clinic.fetchAppointments).mockResolvedValue([third]);
    vi.mocked(clinic.changeSeries).mockRejectedValue(new Error("recusado"));
    show(["schedule.read_unit", "schedule.manage"]);
    fireEvent.click(await screen.findByRole("button", { name: /Ana Fictícia/ }));
    fireEvent.click(screen.getByRole("button", { name: "Cancelar horário" }));
    fireEvent.click(screen.getByLabelText("Esta e as próximas"));
    fireEvent.change(screen.getByLabelText(/Motivo administrativo/), { target: { value: "patient_request" } });
    const before = vi.mocked(clinic.fetchAppointments).mock.calls.length;
    fireEvent.click(screen.getByRole("button", { name: "Cancelar horário" }));
    expect(await screen.findByRole("alert")).toBeVisible();
    await waitFor(() => expect(vi.mocked(clinic.fetchAppointments).mock.calls.length).toBeGreaterThan(before));
    fireEvent.click(screen.getByRole("button", { name: "Voltar" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancelar horário" }));
    expect(screen.getByLabelText("Só esta data")).toBeChecked();
    expect(screen.getByLabelText(/Motivo administrativo/)).toHaveValue("");
  });

  it("só oferece atendimento a quem conduz e só recepção cancela, com motivo", async () => {
    const reception = show(["schedule.read_unit", "schedule.manage"]);
    fireEvent.click(await screen.findByRole("button", { name: /Ana Fictícia/ }));
    expect(screen.queryByRole("button", { name: "Iniciar atendimento" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Cancelar horário" }));
    expect(screen.getByRole("button", { name: "Cancelar horário" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Motivo administrativo/), { target: { value: "patient_request" } });
    vi.mocked(clinic.transitionAppointment).mockRejectedValue(conflict("stale_version"));
    fireEvent.click(screen.getByRole("button", { name: "Cancelar horário" }));
    expect(await screen.findByText(/Alguém alterou este compromisso/)).toBeVisible();
    expect(clinic.transitionAppointment).toHaveBeenCalledWith(appointment, "cancel", "patient_request");
    reception.unmount();

    show(["schedule.read_own", "encounter.conduct"]);
    fireEvent.click(await screen.findByRole("button", { name: /Ana Fictícia/ }));
    expect(screen.getByRole("button", { name: "Iniciar atendimento" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Cancelar horário" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Marcar horário" })).toBeNull();
  });

  it("repete o pedido com a mesma chave e solta a vaga perdida para outra pessoa", async () => {
    vi.mocked(clinic.searchDirectory).mockResolvedValue([{ id: 9, name: "Ana Fictícia", birth_date: null }]);
    vi.mocked(clinic.fetchSlots).mockResolvedValue([
      { starts_at: "2027-01-06T00:00:00Z", ends_at: "2027-01-06T00:30:00Z", practitioner: setup.practitioners[0] },
    ]);
    vi.mocked(clinic.bookAppointment)
      .mockRejectedValueOnce(new AxiosError("Network Error"))
      .mockRejectedValueOnce(conflict("practitioner_busy"));
    show(["schedule.read_unit", "schedule.manage"]);
    fireEvent.click(await screen.findByRole("button", { name: "Marcar horário" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByRole("searchbox"), { target: { value: "ana" } });
    fireEvent.click(await within(dialog).findByRole("button", { name: /Ana Fictícia/ }));
    fireEvent.change(within(dialog).getByLabelText("Serviço"), { target: { value: "2" } });
    fireEvent.click(await within(dialog).findByRole("button", { name: /09:00/ }));
    const submit = within(dialog).getByRole("button", { name: "Marcar horário" });
    fireEvent.click(submit);
    expect(await within(dialog).findByText(/Verifique a conexão/)).toBeVisible();
    fireEvent.click(submit);
    expect(await within(dialog).findByText(/profissional já está ocupado/)).toBeVisible();
    const [first, second] = vi.mocked(clinic.bookAppointment).mock.calls;
    expect(second).toEqual(first);
    await waitFor(() => expect(submit).toBeDisabled());
  });

  it("sem nenhuma unidade, quem configura cai na configuração e os outros sabem a quem pedir", async () => {
    vi.mocked(clinic.fetchClinicSetup).mockResolvedValue({ ...setup, locations: [] });
    const { unmount } = show(["schedule.configure", "schedule.read_unit"], "/schedule");
    expect(await screen.findByRole("tab", { name: "Configuração" })).toHaveAttribute("aria-selected", "true");
    unmount();
    show(["schedule.read_unit"], "/schedule");
    expect(await screen.findByText(/Quem administra precisa cadastrar/)).toBeVisible();
  });

  it("mostra cada área conforme a capacidade e não inventa taxa sem base", async () => {
    vi.mocked(clinic.fetchClinicMetrics).mockResolvedValue({
      timezone: "Asia/Tokyo", date_from: "2027-01-01", date_to: "2027-01-02", offered_minutes: 0, booked_minutes: 0,
      by_status: { requested: 0, scheduled: 0, confirmed: 0, checked_in: 0, in_progress: 0, completed: 0, cancelled: 0, no_show: 0 },
      occupancy_rate: null, attended_or_missed: 0, no_show_rate: null, waited_count: 0, median_wait_minutes: null,
    });
    show(["schedule.configure"], "/schedule");
    expect(await screen.findAllByText("Sem dados")).toHaveLength(3);
    expect(screen.queryByRole("tab", { name: "Compromissos" })).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: "Configuração" }));
    expect(screen.getByRole("button", { name: /Remover\s*Dra. Lia, domingo, das 08:00 às 12:00/ })).toBeEnabled();
    // Unidade nova começa no fuso da organização, não em um fixo.
    expect(screen.getByLabelText(/^Fuso/)).toHaveValue("America/Manaus");
  });

  it("alterna dia, semana e lista e deixa cancelados só na lista", async () => {
    vi.mocked(clinic.fetchAppointments).mockResolvedValue([
      appointment,
      { ...appointment, id: 6, status: "cancelled", starts_at: "2027-01-05T02:00:00Z", patient: { id: 10, name: "Beto Fictício" } },
    ]);
    show(["schedule.read_unit"]);
    await screen.findByRole("button", { name: /Ana Fictícia/ });
    expect(screen.queryByText("Beto Fictício")).toBeNull();

    fireEvent.click(screen.getByRole("radio", { name: "Semana" }));
    const tuesday = await screen.findByRole("listitem", { name: /terça-feira, 5 de janeiro/ });
    expect(within(tuesday).getByRole("button", { name: /Ana Fictícia/ })).toHaveTextContent("09:00");
    expect(clinic.fetchAppointments).toHaveBeenLastCalledWith(
      expect.objectContaining({ starts_from: "2027-01-03T15:00:00.000Z", starts_until: "2027-01-10T15:00:00.000Z" }),
    );
    fireEvent.click(screen.getByRole("button", { name: /Ver 1 cancelamento ou falta/ }));
    expect(await screen.findByRole("button", { name: /Beto Fictício/ })).toHaveTextContent("Cancelado");

    fireEvent.click(screen.getByRole("radio", { name: "Dia" }));
    fireEvent.click(screen.getByRole("button", { name: "Próximo dia" }));
    expect(await screen.findByRole("heading", { name: /6 de janeiro de 2027/i })).toBeVisible();
    fireEvent.change(screen.getByLabelText("Profissional"), { target: { value: "7" } });
    await waitFor(() => expect(clinic.fetchAppointments).toHaveBeenLastCalledWith(expect.objectContaining({ practitioner_id: 7 })));
  });

  it("remarca com motivo e versão, e mostra o histórico no fuso da unidade", async () => {
    const booked = { ...appointment, status: "scheduled" as const };
    vi.mocked(clinic.fetchAppointments).mockResolvedValue([booked]);
    vi.mocked(clinic.fetchSlots).mockResolvedValue([
      { starts_at: "2027-01-06T01:00:00Z", ends_at: "2027-01-06T01:30:00Z", practitioner: setup.practitioners[0] },
    ]);
    vi.mocked(clinic.fetchAppointmentEvents).mockResolvedValue([{
      id: 1, action: "reschedule", from_status: "scheduled", to_status: "scheduled", reason_code: "patient_request",
      details: { previous_starts_at: "2027-01-04T00:00:00Z" }, actor_user_id: 2, occurred_at: "2027-01-03T03:00:00Z",
    }]);
    vi.mocked(clinic.rescheduleAppointment).mockResolvedValue({ ...booked, version: 4 });
    show(["schedule.read_unit", "schedule.manage"]);
    fireEvent.click(await screen.findByRole("button", { name: /Ana Fictícia/ }));
    expect(await screen.findByText(/04\/01\/2027,? 09:00/)).toBeVisible();

    fireEvent.click(screen.getByRole("button", { name: "Remarcar" }));
    const submit = screen.getByRole("button", { name: "Remarcar" });
    fireEvent.change(screen.getByLabelText(/Motivo administrativo/), { target: { value: "clinic_unavailable" } });
    expect(submit).toBeDisabled();
    fireEvent.click(await screen.findByRole("button", { name: /10:00/ }));
    fireEvent.click(submit);
    await waitFor(() => expect(clinic.rescheduleAppointment).toHaveBeenCalledWith(5, {
      starts_at: "2027-01-06T01:00:00Z", practitioner_id: 7, expected_version: 3, reason_code: "clinic_unavailable", fit_in: false,
    }));
    expect(await screen.findByRole("button", { name: "Cancelar horário" })).toBeVisible();
  });

  it("encaixe pede hora e profissional e converte do fuso da unidade", async () => {
    const booked = { ...appointment, status: "scheduled" as const };
    vi.mocked(clinic.fetchAppointments).mockResolvedValue([booked]);
    vi.mocked(clinic.fetchSlots).mockResolvedValue([]);
    vi.mocked(clinic.rescheduleAppointment).mockResolvedValue(booked);
    show(["schedule.read_unit", "schedule.manage"]);
    fireEvent.click(await screen.findByRole("button", { name: /Ana Fictícia/ }));
    fireEvent.click(screen.getByRole("button", { name: "Remarcar" }));
    fireEvent.click(await screen.findByRole("checkbox", { name: /Encaixe/ }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(dialog.querySelector("input[type=date]")!, { target: { value: "2027-01-07" } });
    fireEvent.change(dialog.querySelector("input[type=time]")!, { target: { value: "20:15" } });
    fireEvent.change(within(dialog).getByLabelText(/Motivo administrativo/), { target: { value: "fit_in" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Remarcar" }));
    await waitFor(() => expect(clinic.rescheduleAppointment).toHaveBeenCalledWith(5, expect.objectContaining({
      starts_at: "2027-01-07T11:15:00.000Z", practitioner_id: 7, fit_in: true,
    })));
  });

  it("encerra o atendimento com retorno sugerido e abre o prontuário só de quem atende", async () => {
    const open = {
      ...appointment, status: "in_progress" as const,
      encounter: { id: 31, started_at: "2027-01-05T00:02:00Z", finished_at: null, follow_up_days: null },
    };
    vi.mocked(clinic.fetchAppointments).mockResolvedValue([open]);
    vi.mocked(clinic.finishEncounter).mockResolvedValue({
      ...open, status: "completed", version: 4, encounter: { ...open.encounter, finished_at: "2027-01-05T00:30:00Z", follow_up_days: 30 },
    });
    show(["schedule.read_own", "encounter.conduct"]);
    fireEvent.click(await screen.findByRole("button", { name: /Ana Fictícia/ }));
    expect(screen.getByRole("link")).toHaveAttribute("href", "/patients/9");
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "30" } });
    const keep = screen.getByRole("combobox", { name: /Continuar acompanhando/ });
    expect(keep).toHaveValue("");
    fireEvent.change(keep, { target: { value: "90" } });
    fireEvent.click(screen.getByRole("button", { name: "Encerrar atendimento" }));
    await waitFor(() => expect(clinic.finishEncounter).toHaveBeenCalledWith(31, { follow_up_days: 30, keep_access_days: 90 }));
    expect(await screen.findByText("30 dias")).toBeVisible();
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("reúne os pedidos de todas as unidades e abre cada um para responder", async () => {
    vi.mocked(clinic.fetchRequestedAppointments).mockResolvedValue([{ ...appointment, status: "requested" }]);
    show(["schedule.read_unit", "schedule.manage"]);
    fireEvent.click(await screen.findByRole("tab", { name: "Pedidos" }));
    fireEvent.click(await screen.findByRole("button", { name: /Responder\s*Ana Fictícia/ }));
    expect(await screen.findByRole("dialog")).toBeVisible();
    expect(vi.mocked(clinic.fetchRequestedAppointments)).toHaveBeenCalled();
  });

  it("marca a partir da lista de espera e tira quem desistiu", async () => {
    const entry = {
      id: 12, status: "waiting", created_at: "2027-01-02T20:00:00Z", patient: { id: 9, name: "Ana Fictícia" },
      service: setup.services[0], location: setup.locations[0], practitioner: null,
    };
    vi.mocked(clinic.fetchWaitlist).mockResolvedValue([entry]);
    vi.mocked(clinic.leaveWaitlist).mockResolvedValue(undefined);
    vi.mocked(clinic.fetchSlots).mockResolvedValue([
      { starts_at: "2027-01-06T00:00:00Z", ends_at: "2027-01-06T00:30:00Z", practitioner: setup.practitioners[0] },
    ]);
    vi.mocked(clinic.bookAppointment).mockResolvedValue({ ...appointment, status: "scheduled" });
    show(["schedule.read_unit", "schedule.manage"]);
    fireEvent.click(await screen.findByRole("tab", { name: "Lista de espera" }));
    // 20:00Z do dia 2 já é dia 3 em Tóquio.
    expect(await screen.findByText(/03\/01\/2027/)).toBeVisible();
    const row = screen.getByText(/03\/01\/2027/).closest("li")!;
    fireEvent.click(within(row).getByRole("button", { name: "Marcar horário" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(dialog.querySelector("input[type=date]")!, { target: { value: "2027-01-06" } });
    fireEvent.click(await within(dialog).findByRole("button", { name: /09:00/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Marcar horário" }));
    await waitFor(() => expect(clinic.bookAppointment).toHaveBeenCalledWith(
      expect.objectContaining({ waitlist_id: 12, patient_id: 9, service_id: 2 }), expect.any(String),
    ));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: /Retirar da lista\s*Ana Fictícia/ }));
    await waitFor(() => expect(vi.mocked(clinic.leaveWaitlist).mock.calls[0][0]).toBe(12));
  });

  it("cadastra bloqueio no fuso da unidade e avisa quantos compromissos ele atinge", async () => {
    vi.mocked(clinic.createSetupItem).mockResolvedValue({ affected_appointments: 2 });
    vi.mocked(clinic.dispatchReminders).mockResolvedValue({ sent: 1, cancelled: 3, postponed: 1, failed: 0, without_contact: 4 });
    show(["schedule.configure"], "/schedule");
    fireEvent.click(await screen.findByRole("tab", { name: "Configuração" }));
    const form = screen.getByRole("form", { name: /Bloqueios em Unidade Norte/ });
    const type = (name: string, value: string) =>
      fireEvent.change(form.querySelector(`[name=${name}]`)!, { target: { value } });
    type("kind", "vacation"); type("practitioner", "7");
    type("startDay", "2027-02-01"); type("start", "08:00"); type("endDay", "2027-02-02"); type("end", "18:00");
    fireEvent.submit(form);
    await waitFor(() => expect(clinic.createSetupItem).toHaveBeenCalledWith("blocks", {
      practitioner_id: 7, location_id: 1, kind: "vacation",
      starts_at: "2027-01-31T23:00:00.000Z", ends_at: "2027-02-02T09:00:00.000Z",
    }));
    expect(await screen.findByText(/2 compromissos já marcados/)).toBeVisible();

    const service = screen.getByRole("form", { name: /em Serviços/ });
    fireEvent.change(service.querySelector("[name=name]")!, { target: { value: "Retorno" } });
    fireEvent.submit(service);
    await waitFor(() => expect(clinic.createSetupItem).toHaveBeenCalledWith("services", { name: "Retorno", duration_minutes: 30, buffer_minutes: 0 }));

    fireEvent.click(screen.getByRole("button", { name: /Remover\s*Dra. Lia, domingo/ }));
    await waitFor(() => expect(clinic.removeSetupItem).toHaveBeenCalledWith("availabilities", 6));
    fireEvent.click(screen.getByRole("button", { name: "Processar lembretes vencidos" }));
    // O e-mail sai de verdade quando há servidor: a tela não pode dizer que o envio foi simulado.
    expect(await screen.findByText(/1 entregues ao canal de envio, 1 adiados, 0 com falha, 3 descartados, 4 sem canal/)).toBeVisible();
    expect(screen.getByText(/Sem servidor de e-mail nesta instalação, nada chega a ele/)).toBeVisible();
    expect(screen.queryByText(/simulado/i)).toBeNull();
  });
});

describe("pedido por convite", () => {
  it("abre no dia de quem olha, e não no do relógio UTC", async () => {
    const zone = { ...Intl.DateTimeFormat().resolvedOptions(), timeZone: "America/Sao_Paulo" };
    const here = vi.spyOn(Intl.DateTimeFormat.prototype, "resolvedOptions").mockReturnValue(zone);
    vi.useFakeTimers({ toFake: ["Date"], now: new Date("2027-01-06T01:30:00Z") });
    vi.mocked(clinic.fetchInviteSlots).mockResolvedValue({ timezone: "Asia/Tokyo", location_name: "Unidade Norte", slots: [] });
    try {
      const token = "t".repeat(43);
      show([], `/booking#${token}`);
      await waitFor(() => expect(clinic.fetchInviteSlots).toHaveBeenCalledWith(token, "2027-01-05"));
    } finally {
      vi.useRealTimers();
      here.mockRestore();
    }
  });

  it("não consulta nada sem convite e envia só o horário escolhido", async () => {
    const empty = show([], "/booking");
    expect(screen.getByRole("alert")).toHaveTextContent("só funciona com um convite");
    expect(clinic.fetchInviteSlots).not.toHaveBeenCalled();
    empty.unmount();

    const token = "t".repeat(43);
    vi.mocked(clinic.fetchInviteSlots).mockResolvedValue({
      timezone: "Asia/Tokyo", location_name: "Unidade Norte", slots: ["2027-01-06T00:00:00Z"],
    });
    vi.mocked(clinic.requestInviteSlot).mockResolvedValue({ starts_at: "2027-01-06T00:00:00Z" });
    show([], `/booking#${token}`);
    fireEvent.click(await screen.findByRole("radio", { name: /quarta-feira, 6 de janeiro às 09:00/ }));
    fireEvent.click(screen.getByRole("button", { name: "Enviar pedido" }));
    expect(await screen.findByText("Pedido enviado")).toBeVisible();
    expect(clinic.requestInviteSlot).toHaveBeenCalledWith(token, "2027-01-06T00:00:00Z");
  });
});
