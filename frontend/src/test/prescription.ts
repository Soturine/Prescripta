import { fireEvent, screen } from "@testing-library/react";

/** O formulário abre vazio de propósito; os testes escolhem o que um profissional escolheria. */
export async function fillPrescription(patientId: number, medicationId: number) {
  fireEvent.change(await screen.findByLabelText("Paciente"), { target: { value: String(patientId) } });
  fireEvent.change(screen.getByLabelText("Medicamento"), { target: { value: String(medicationId) } });
  fireEvent.change(screen.getByLabelText(/Quantidade por administração/), { target: { value: "100" } });
  fireEvent.change(screen.getByLabelText(/Administrações por dia/), { target: { value: "1" } });
  fireEvent.change(screen.getByLabelText("Via"), { target: { value: "oral" } });
}
