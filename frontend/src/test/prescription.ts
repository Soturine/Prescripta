import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect } from "vitest";

/** Espera a lista chegar do servidor e escolhe o item. */
async function choose(label: string, id: number) {
  const list = await screen.findByLabelText(label);
  await waitFor(() => expect(within(list).getAllByRole("option").map((option) => (option as HTMLOptionElement).value)).toContain(String(id)));
  fireEvent.change(list, { target: { value: String(id) } });
}

/** O formulário abre vazio de propósito; os testes escolhem o que um profissional escolheria. */
export async function fillPrescription(patientId: number, medicationId: number) {
  await choose("Paciente", patientId);
  await choose("Medicamento", medicationId);
  fireEvent.change(screen.getByLabelText(/Quantidade por administração/), { target: { value: "100" } });
  fireEvent.change(screen.getByLabelText(/Administrações por dia/), { target: { value: "1" } });
  fireEvent.change(screen.getByLabelText("Via"), { target: { value: "oral" } });
}
