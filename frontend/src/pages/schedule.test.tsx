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
    user: { id: 7 },
    can: (...wanted: string[]) => wanted.every((item) => auth.capabilities.includes(item)),
    canAny: (...wanted: string[]) => wanted.some((item) => auth.capabilities.includes(item)),
  }),
}));
vi.mock("../services/clinic", async (original) => {
  const actual = await original<typeof clinic>();
  const mocked = Object.fromEntries(
    Object.entries(actual).map(([key, value]) => [key, /^(clinicError|isConflict)/.test(key) ? value : vi.fn()]),
  );
  return mocked;
});

const setup: ClinicSetup = {
  locations: [{ id: 1, name: "Unidade Norte", timezone: "Asia/Tokyo" }],
  services: [{ id: 2, name: "Consulta", duration_minutes: 30, buffer_minutes: 10 }],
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
  resource: null, encounter: null,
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
  vi.clearAllMocks();
  vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
  vi.mocked(clinic.fetchClinicSetup).mockResolvedValue(setup);
  vi.mocked(clinic.fetchAppointments).mockResolvedValue([appointment]);
  vi.mocked(clinic.fetchAppointmentEvents).mockResolvedValue([]);
});

describe("agenda", () => {
  it("mostra a hora da unidade e pede o dia inteiro no fuso dela", async () => {
    show(["schedule.read_unit", "schedule.manage"]);
    const entry = await screen.findByRole("button", { name: /Ana Fictícia/ });
    expect(entry).toHaveTextContent("09:00");
    expect(entry).toHaveTextContent("Chegou");
    expect(clinic.fetchAppointments).toHaveBeenCalledWith(
      expect.objectContaining({ starts_from: "2027-01-04T15:00:00.000Z", starts_until: "2027-01-05T15:00:00.000Z" }),
    );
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
  });
});

describe("pedido por convite", () => {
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
