import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { selectLocale } from "../i18n";
import ForeignCatalogNotice from "./ForeignCatalogNotice";
import IdentifierDialog from "./IdentifierDialog";
import PortugueseTextNotice from "./PortugueseTextNotice";

const calls = vi.hoisted(() => ({ create: vi.fn(), countries: vi.fn(), organization: {} as Record<string, unknown> }));
vi.mock("../services/api", async (original) => ({ ...(await original<object>()), createPatientIdentifier: calls.create }));
vi.mock("../services/organization", async (original) => ({ ...(await original<object>()), fetchCountries: calls.countries }));
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ user: { organization: calls.organization } }) }));

describe("country of the organization", () => {
  beforeEach(async () => {
    await selectLocale("pt-BR");
    vi.clearAllMocks();
    calls.organization = { country: "ES", has_local_catalog: false };
    calls.countries.mockResolvedValue({ items: [
      { country: "BR", identifiers: ["CPF"] }, { country: "ES", identifiers: ["DNI", "NIE", "passport"] },
    ] });
  });

  it("warns abroad that medications are Brazilian and stays quiet in Brazil", () => {
    const { container, rerender } = render(<ForeignCatalogNotice />);
    expect(screen.getByText("Medicamentos e doses são do Brasil")).toBeVisible();
    calls.organization = { country: "BR", has_local_catalog: true };
    rerender(<ForeignCatalogNotice />);
    expect(container).toBeEmptyDOMElement();
  });

  it("says which texts stay in Portuguese, except to who reads Portuguese", async () => {
    const { container } = render(<PortugueseTextNotice />);
    expect(container).toBeEmptyDOMElement();
    await act(() => selectLocale("es-ES"));
    expect(screen.getByText("Textos en portugués")).toBeVisible();
  });

  it("offers the documents of that country only and explains a refusal", async () => {
    calls.create.mockRejectedValueOnce(new Error("400")).mockResolvedValueOnce({});
    const close = vi.fn();
    render(<QueryClientProvider client={new QueryClient()}><IdentifierDialog onClose={close} patientId={7} /></QueryClientProvider>);
    await screen.findByRole("option", { name: "NIE" });
    expect(screen.queryByRole("option", { name: "CPF" })).toBeNull();
    fireEvent.change(screen.getByLabelText("Número"), { target: { value: " 12345678A " } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar documento" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Confira o tipo e os dígitos");
    expect(close).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Número"), { target: { value: "12345678Z" } });
    expect(screen.queryByRole("alert")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Salvar documento" }));
    await waitFor(() => expect(close).toHaveBeenCalled());
    expect(calls.create).toHaveBeenLastCalledWith(7, { identifier_type: "DNI", identifier_value: "12345678Z", issuing_system: null, is_primary: false });
  });
});
