import { render, screen } from "@testing-library/react";
import { lazy, Suspense } from "react";
import { beforeEach, expect, it, vi } from "vitest";

import { allowConsoleMessage } from "../test/setup";
import ScreenFailure from "./ScreenFailure";

function show(error: Error) {
  allowConsoleMessage(/.*/);
  const Broken = lazy(() => Promise.reject(error));
  return render(<ScreenFailure><Suspense><Broken /></Suspense></ScreenFailure>);
}

beforeEach(() => vi.spyOn(navigator, "onLine", "get").mockReturnValue(true));

it("arquivo que não existe mais quer dizer versão nova, e a pessoa decide quando recarregar", async () => {
  show(new TypeError("Failed to fetch dynamically imported module: /assets/Patients-abc.js"));
  expect(await screen.findByRole("alert")).toHaveTextContent("O Prescripta foi atualizado");
  expect(screen.getByRole("button", { name: "Recarregar" })).toBeInTheDocument();
});

it("sem conexão, não culpa a versão", async () => {
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
  show(new TypeError("Importing a module script failed."));
  expect(await screen.findByRole("alert")).toHaveTextContent("Sem conexão");
});

it("outro erro não mostra detalhe técnico nem dado", async () => {
  show(new Error("paciente Eva Ficticia"));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Esta tela parou de funcionar");
  expect(alert).not.toHaveTextContent("Eva");
});
