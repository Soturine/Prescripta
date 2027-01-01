import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";

import { HOME_ACTIONS, homeActions } from "../config/homeActions";
import { APP_ROUTES } from "../config/routes";
import { useAuth } from "../context/AuthContext";
import i18n from "../i18n";
import * as organization from "../services/organization";
import FirstSteps from "./FirstSteps";

vi.mock("../context/AuthContext", () => ({ useAuth: vi.fn() }));
vi.mock("../services/organization", async (original) => ({ ...(await original<typeof organization>()), fetchFirstSteps: vi.fn() }));

const person = (manages: boolean) => vi.mocked(useAuth).mockReturnValue({
  can: () => manages, canAny: () => true, user: { organization: { modules: ["scheduling", "portal"] } },
} as never);
const show = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><FirstSteps /></MemoryRouter></QueryClientProvider>);

beforeEach(() => { vi.clearAllMocks(); person(true); });

it("mostra o que falta, com o caminho, e marca o que já foi feito", async () => {
  vi.mocked(organization.fetchFirstSteps).mockResolvedValue([{ code: "team", done: true }, { code: "hours", done: false }]);
  show();
  expect(await screen.findByText("1 de 2 passos prontos")).toBeVisible();
  const [team, hours] = screen.getAllByRole("listitem");
  expect(within(team).queryByRole("link")).toBeNull();
  expect(team).toHaveTextContent("pronto");
  expect(within(hours).getByRole("link")).toHaveAttribute("href", "/schedule");
});

it("some quando tudo está pronto e não é pedida por quem não administra", async () => {
  vi.mocked(organization.fetchFirstSteps).mockResolvedValue([{ code: "team", done: true }]);
  const { container, unmount } = show();
  await vi.waitFor(() => expect(organization.fetchFirstSteps).toHaveBeenCalledTimes(1));
  expect(container).toBeEmptyDOMElement();
  unmount();
  person(false);
  show();
  expect(organization.fetchFirstSteps).toHaveBeenCalledTimes(1);
});

it("todo atalho do painel leva a uma tela que existe e tem texto", () => {
  const routes = APP_ROUTES.map((route) => route.to);
  for (const [to, key] of Object.entries(HOME_ACTIONS)) {
    expect(routes).toContain(to);
    expect(i18n.exists(`actions.${key}Title`) && i18n.exists(`actions.${key}Description`)).toBe(true);
  }
  expect(homeActions("pesquisador")[0]).toBe("/research");
  expect(homeActions("fisioterapeuta")[0]).toBe("/schedule");
});
