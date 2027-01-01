import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import * as clinic from "../services/clinic";
import CalendarFeed from "./CalendarFeed";

vi.mock("../services/clinic", async (original) => ({
  ...(await original<typeof clinic>()),
  createCalendarFeed: vi.fn(),
  fetchCalendarFeed: vi.fn(),
  removeCalendarFeed: vi.fn(),
}));

const show = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><CalendarFeed /></QueryClientProvider>);
const off = { active: false, created_at: null, last_read_at: null };
const on = { active: true, created_at: "2027-01-01T12:00:00Z", last_read_at: null };

it("mostra o endereço uma vez e avisa antes de trocar o que já está em uso", async () => {
  vi.mocked(clinic.fetchCalendarFeed).mockResolvedValueOnce(off).mockResolvedValue(on);
  vi.mocked(clinic.createCalendarFeed).mockResolvedValue("codigo");
  vi.mocked(clinic.removeCalendarFeed).mockResolvedValue(undefined);
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Criar endereço" }));
  expect(await screen.findByDisplayValue(/\/api\/calendar\/codigo\.ics$/)).toBeVisible();
  expect(await screen.findByText(/Nenhum calendário leu/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Trocar endereço" })).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Desligar" }));
  await vi.waitFor(() => expect(clinic.removeCalendarFeed).toHaveBeenCalled());
  expect(screen.queryByDisplayValue(/codigo/)).toBeNull();
});
