import { onlineManager, type QueryClient } from "@tanstack/react-query";
import { QueryClientProvider, useMutation, useQuery } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { createPortalClient } from "../portal/client";
import { queryClient } from "./session";

const sign = vi.fn();
const read = vi.fn();

function Screen() {
  const signing = useMutation({ mutationFn: sign });
  useQuery({ queryKey: ["ficha"], queryFn: read, retry: false });
  return <button type="button" onClick={() => signing.mutate()}>{signing.isError ? "não saiu" : signing.isPending ? "saindo" : "assinar"}</button>;
}

const show = (client: QueryClient) => render(<QueryClientProvider client={client}><Screen /></QueryClientProvider>);

beforeEach(() => {
  read.mockReset().mockResolvedValue("lido");
  sign.mockReset().mockRejectedValue(new Error("Network Error"));
});
afterEach(() => {
  onlineManager.setOnline(true);
  queryClient.clear();
});

it.each([["equipe", () => queryClient], ["portal", createPortalClient]])(
  "ação pedida sem conexão falha na hora e não sai depois (%s)",
  async (_, client) => {
    show(client());
    await waitFor(() => expect(read).toHaveBeenCalledOnce());
    act(() => onlineManager.setOnline(false));
    act(() => screen.getByRole("button").click());
    expect(await screen.findByText("não saiu")).toBeInTheDocument();
    const tried = sign.mock.calls.length;
    await act(async () => onlineManager.setOnline(true));
    // Ao voltar, a tela relê o que mudou enquanto esteve fora.
    await waitFor(() => expect(read).toHaveBeenCalledTimes(2));
    expect(sign).toHaveBeenCalledTimes(tried);
  },
);
