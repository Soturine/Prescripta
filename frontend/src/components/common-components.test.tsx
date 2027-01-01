import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import EmptyState from "./EmptyState";
import LoadingState from "./LoadingState";
import PageHeader from "./PageHeader";
import RiskBadge from "./RiskBadge";
import SourceBadge from "./SourceBadge";
import Tabs from "./ui/Tabs";

describe("estados comuns", () => {
  it("expõe loading e vazio semanticamente", () => {
    const { rerender } = render(<LoadingState label="Carregando pacientes" />);
    expect(screen.getByText("Carregando pacientes")).toBeVisible();
    rerender(<EmptyState description="Solicite um vínculo." title="Nenhum paciente autorizado" />);
    expect(screen.getByRole("heading", { name: "Nenhum paciente autorizado" })).toBeVisible();
  });

  it("mantém heading focável e ação contextual", () => {
    render(<MemoryRouter><PageHeader actions={<a href="/patients">Voltar</a>} description="Descrição" title="Workspace" /></MemoryRouter>);
    expect(screen.getByRole("heading", { name: "Workspace" })).toHaveAttribute("tabindex", "-1");
    expect(screen.getByRole("link", { name: "Voltar" })).toBeVisible();
  });

  it.each(["denied", "needs_review", "estado_novo"])("o estado %s não aparece com a cor de liberado", (status) => {
    const { container, rerender } = render(<RiskBadge status="liberado" />);
    const released = container.firstElementChild!.className;
    rerender(<RiskBadge status={status} />);
    expect(container.firstElementChild!.className).not.toBe(released);
  });

  it("não usa apenas cor para risco e fonte", () => {
    render(<><RiskBadge level="critico" /><SourceBadge jurisdiction="BR" source="Anvisa" status="pending_review" /></>);
    expect(screen.getByText("Crítico")).toBeVisible();
    expect(screen.getByText("Anvisa, BR, pendente")).toBeVisible();
  });
});

it("as setas andam na própria faixa de abas, mesmo com outra faixa igual antes na tela", () => {
  const options = [{ id: "a", label: "Primeira" }, { id: "b", label: "Segunda" }];
  render(<><Tabs label="De cima" onChange={() => undefined} options={options} value="a" /><Tabs label="De baixo" onChange={() => undefined} options={options} value="a" /></>);
  const below = within(screen.getByRole("tablist", { name: "De baixo" }));
  fireEvent.keyDown(below.getByRole("tab", { name: "Primeira" }), { key: "ArrowRight" });
  expect(below.getByRole("tab", { name: "Segunda" })).toHaveFocus();
});
