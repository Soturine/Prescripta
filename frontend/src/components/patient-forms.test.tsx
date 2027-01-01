import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { hasUnsavedWork } from "../hooks/useUnsavedWork";
import i18n from "../i18n";
import type { Patient } from "../types/patient";
import ClinicalProfileCard from "./ClinicalProfileCard";
import PatientForm from "./PatientForm";
import QuickTriageForm from "./QuickTriageForm";

const patient: Patient = {
  id: 1, revision: "v1", name: "Paciente Fictícia", birth_date: "1980-01-01", age: 45, weight_kg: 62.5, height_cm: 165,
  sex_for_dosing_calculation: null, phone: null, email: null, mother_name: null,
  allergies: [], comorbidities: [], current_medications: ["losartana"],
  renal_condition: "nefropatia diabética", hepatic_condition: "sem_informacao", cardiac_condition: null,
  gastrointestinal_history: null, hypertension: null, diabetes: true, pregnancy_or_lactation: false,
  mental_health_factors: [], reproductive_gynecologic_factors: [], adverse_reactions: [], clinical_notes: null,
  confirmed_absent: ["allergies", "mental_health_factors"],
  clinical_states: {
    allergies: "confirmed_absent", comorbidities: "unknown", current_medications: "present",
    adverse_reactions: "unknown", mental_health_factors: "confirmed_absent",
    reproductive_gynecologic_factors: "unknown", hypertension: "unknown", diabetes: "present",
    pregnancy_or_lactation: "confirmed_absent",
  },
  clinical_profile_reviewed_at: null, clinical_profile_completeness_score: 50, clinical_profile_badge: "Incompleto",
  identifiers: [], possible_duplicate_matches: [],
};

const submitted = (mock: ReturnType<typeof vi.fn>) => mock.mock.calls[0][0];

beforeEach(async () => {
  await i18n.changeLanguage("pt-BR");
});

describe("PatientForm", () => {
  it("avisa antes de perder o que foi digitado, e só enquanto não foi salvo", async () => {
    const typing = render(<MemoryRouter><PatientForm onSubmit={vi.fn()} submitLabel="Cadastrar" /></MemoryRouter>);
    expect(hasUnsavedWork()).toBe(false);
    fireEvent.change(screen.getByLabelText("Nome"), { target: { value: "Pessoa Fictícia" } });
    expect(hasUnsavedWork()).toBe(true);
    fireEvent.change(screen.getByLabelText("Idade"), { target: { value: "40" } });
    fireEvent.click(screen.getByRole("button", { name: "Cadastrar" }));
    await waitFor(() => expect(hasUnsavedWork()).toBe(false));
    typing.unmount();
  });

  it("não transforma pergunta sem resposta em não, nem sugere peso", async () => {
    const onSubmit = vi.fn();
    render(<MemoryRouter><PatientForm submitLabel="Cadastrar" onSubmit={onSubmit} /></MemoryRouter>);
    fireEvent.change(screen.getByLabelText("Nome"), { target: { value: "Pessoa Fictícia" } });
    fireEvent.change(screen.getByLabelText("Idade"), { target: { value: "40" } });
    expect(screen.getByLabelText("Peso kg")).toHaveValue(null);
    expect(screen.getByLabelText("Peso kg")).toHaveAccessibleDescription("Sem o peso, a checagem de medicamentos não é feita.");
    fireEvent.change(screen.getByLabelText("Peso kg"), { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: "Cadastrar" }));
    expect(await screen.findByText("O peso precisa ser maior que zero.")).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
    // O erro descreve o campo sem mudar o nome dele.
    expect(screen.getByLabelText("Peso kg")).toHaveAccessibleDescription("O peso precisa ser maior que zero.");
    expect(screen.getByLabelText("Peso kg")).toBeInvalid();

    fireEvent.change(screen.getByLabelText("Peso kg"), { target: { value: "58" } });
    fireEvent.click(screen.getByRole("button", { name: "Cadastrar" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(submitted(onSubmit)).toMatchObject({
      age: 40, weight_kg: 58, hypertension: null, diabetes: null, pregnancy_or_lactation: null,
      allergies: [], confirmed_absent: [],
    });
    // Nada da pessoa anterior pode sobrar para o próximo cadastro.
    await waitFor(() => expect(screen.getByLabelText("Peso kg")).toHaveValue(null));
    expect(screen.getByLabelText("Idade")).toHaveValue(null);
    expect(screen.getByLabelText("Nome")).toHaveValue("");
  });

  it("cadastra sem peso e envia ausência, não zero", async () => {
    const onSubmit = vi.fn();
    render(<MemoryRouter><PatientForm submitLabel="Cadastrar" onSubmit={onSubmit} /></MemoryRouter>);
    fireEvent.change(screen.getByLabelText("Nome"), { target: { value: "Pessoa Fictícia" } });
    fireEvent.change(screen.getByLabelText("Idade"), { target: { value: "40" } });
    fireEvent.click(screen.getByRole("button", { name: "Cadastrar" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(submitted(onSubmit)).toMatchObject({ age: 40, weight_kg: null });
  });

  it.each([
    ["pt-BR", "Altura cm", "Idade", "Informe 1 ou mais.", "Informe 130 ou menos."],
    ["en-US", "Height cm", "Age", "Enter 1 or more.", "Enter 130 or less."],
  ])("explica cada campo recusado no idioma da tela (%s)", async (locale, height, age, low, high) => {
    await i18n.changeLanguage(locale);
    const onSubmit = vi.fn();
    render(<MemoryRouter><PatientForm initialPatient={{ ...patient, birth_date: null }} submitLabel="Salvar" onSubmit={onSubmit} /></MemoryRouter>);
    fireEvent.change(screen.getByLabelText(height), { target: { value: "0" } });
    fireEvent.change(screen.getByLabelText(age), { target: { value: "200" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    expect(await screen.findByText(low)).toBeVisible();
    expect(screen.getByLabelText(height)).toHaveAccessibleDescription(low);
    expect(screen.getByLabelText(age)).toHaveAccessibleDescription(high);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("explica que a idade é um número inteiro", async () => {
    const onSubmit = vi.fn();
    render(<MemoryRouter><PatientForm initialPatient={{ ...patient, birth_date: null }} submitLabel="Salvar" onSubmit={onSubmit} /></MemoryRouter>);
    fireEvent.change(screen.getByLabelText("Idade"), { target: { value: "40.5" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    expect(await screen.findByText(i18n.t("validation.integer"))).toBeVisible();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("salvar sem mexer preserva o que estava registrado", async () => {
    const onSubmit = vi.fn();
    render(<MemoryRouter><PatientForm initialPatient={patient} submitLabel="Salvar" onSubmit={onSubmit} /></MemoryRouter>);
    expect(screen.getByLabelText("Condição renal")).toHaveValue("nefropatia diabética");
    expect(screen.getByLabelText("Condição hepática")).toHaveValue("");
    expect(screen.getByLabelText("Hipertensão")).toHaveValue("");
    expect(screen.getByLabelText("Diabetes")).toHaveValue("yes");
    expect(screen.getByLabelText("Gravidez/lactação")).toHaveValue("no");
    expect(screen.getByLabelText("Sem alergias conhecidas")).toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    // A idade calculada não é reenviada: depois do aniversário a API recusaria a divergência.
    expect(submitted(onSubmit)).toMatchObject({
      birth_date: "1980-01-01", age: null, renal_condition: "nefropatia diabética",
      hypertension: null, diabetes: true, pregnancy_or_lactation: false,
    });
    expect(submitted(onSubmit).confirmed_absent.sort()).toEqual(["allergies", "mental_health_factors"]);
  });

  it("digitar um item desfaz a confirmação de que não há nenhum", async () => {
    const onSubmit = vi.fn();
    render(<MemoryRouter><PatientForm initialPatient={patient} submitLabel="Salvar" onSubmit={onSubmit} /></MemoryRouter>);
    fireEvent.change(screen.getByLabelText("Alergias"), { target: { value: "dipirona" } });
    expect(screen.getByLabelText("Sem alergias conhecidas")).not.toBeChecked();
    fireEvent.change(screen.getByLabelText("Hipertensão"), { target: { value: "no" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(submitted(onSubmit)).toMatchObject({
      allergies: ["dipirona"], hypertension: false, confirmed_absent: ["mental_health_factors"],
    });
  });
});

describe("QuickTriageForm", () => {
  it("envia só o que foi respondido e volta em branco", async () => {
    await i18n.changeLanguage("en-US");
    const onSubmit = vi.fn();
    render(<QuickTriageForm onSubmit={onSubmit} />);
    fireEvent.change(screen.getByLabelText("Diabetes"), { target: { value: "no" } });
    fireEvent.click(screen.getByLabelText("Takes no medications"));
    fireEvent.click(screen.getByRole("button", { name: "Save quick triage" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(submitted(onSubmit)).toMatchObject({
      hypertension: null, diabetes: false, pregnancy_or_lactation: null, renal_condition: null,
      confirmed_absent: ["current_medications"],
    });
    await waitFor(() => expect(screen.getByLabelText("Diabetes")).toHaveValue(""));
  });
});

describe("ClinicalProfileCard", () => {
  const value = (label: string) => screen.getByText(label).nextSibling?.textContent;

  it("mostra sim, não, não informado e conflito como respostas diferentes", () => {
    const conflicting = { ...patient, clinical_states: { ...patient.clinical_states, pregnancy_or_lactation: "conflicting" as const } };
    render(<ClinicalProfileCard patient={conflicting} />);
    expect(value("Hipertensão")).toBe("Não informado");
    expect(value("Diabetes")).toBe("Sim");
    expect(value("Gravidez/lactação")).toBe("Registros em conflito");
    expect(value("Saúde mental")).toBe("Não");
    expect(value("Condição renal")).toBe("nefropatia diabética");
    expect(value("Risco cardiovascular")).toBe("Não informado");
  });
});
