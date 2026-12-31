import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { fetchFollowUps, revokeCareTeam } from "../services/api";
import FollowUps from "./FollowUps";

vi.mock("../services/api", () => ({ fetchFollowUps: vi.fn(), revokeCareTeam: vi.fn() }));

it("mostra à administração quem acompanha quem e encerra só depois de confirmar", async () => {
  vi.mocked(fetchFollowUps)
    .mockResolvedValueOnce([{ id: 5, professional_name: "Paula Psicóloga", patient_name: "Ana Fictícia", until: "2027-03-31T15:00:00Z" }])
    .mockResolvedValue([]);
  vi.mocked(revokeCareTeam).mockResolvedValue(undefined);
  vi.stubGlobal("confirm", vi.fn().mockReturnValueOnce(false).mockReturnValue(true));
  render(<QueryClientProvider client={new QueryClient()}><FollowUps /></QueryClientProvider>);
  expect(await screen.findByText("Paciente Ana Fictícia, até 31 de março de 2027")).toBeVisible();
  const end = screen.getByRole("button", { name: "Encerrar o acompanhamento de Ana Fictícia por Paula Psicóloga" });
  fireEvent.click(end);
  expect(revokeCareTeam).not.toHaveBeenCalled();
  fireEvent.click(end);
  await waitFor(() => expect(screen.queryByText("Paula Psicóloga")).toBeNull());
  expect(revokeCareTeam).toHaveBeenCalledWith(5, "Encerrado pela administração");
});
