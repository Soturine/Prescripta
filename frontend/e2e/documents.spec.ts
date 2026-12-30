import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { login } from "./helpers";

const LETTER = `
  <h1>Resumo de consulta fictício</h1>
  <p>Alergias:</p><p>- Ibuprofeno (urticária em 2019)</p>
  <p>Em uso de sertralina 50 mg pela manhã.</p>
  <p>Mãe com diabetes.</p>`;

test("alergia aceita no laudo passa a bloquear a prescrição; o que não foi aceito fica de fora", async ({ page, context }) => {
  const printer = await context.newPage();
  await printer.setContent(LETTER);
  const buffer = await printer.pdf({ format: "A4" });
  await printer.close();

  await login(page, "medico");
  await page.goto("/patients/1");
  const documents = page.getByRole("region", { name: "Documentos clínicos" });
  await documents.getByLabel(/Arquivo PDF, até/).setInputFiles({ name: "resumo.pdf", mimeType: "application/pdf", buffer });
  await documents.getByLabel("Título do documento").fill("Resumo de consulta fictício");
  await documents.getByRole("button", { name: "Anexar documento" }).click();
  await documents.getByRole("button", { name: "Extrair itens" }).click();

  const allergy = documents.getByRole("checkbox", { name: /^ibuprofeno/i });
  await expect(allergy).not.toBeChecked();
  await expect(documents.getByRole("button", { name: /^Registrar 0 aceitos/ })).toBeDisabled();
  await expect(documents.getByText(/Mãe com diabetes/)).toBeHidden();
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await allergy.check();
  await documents.getByRole("button", { name: /^Registrar 1 aceitos/ }).click();
  await expect(documents.getByRole("heading", { name: "Aceitos (1)" })).toBeVisible();
  await expect(documents.getByRole("heading", { name: "Rejeitados (2)" })).toBeVisible();

  const patient = await (await page.request.get("http://127.0.0.1:8013/api/patients/1")).json();
  expect(patient.allergies.map((item: string) => item.toLowerCase())).toContain("ibuprofeno");
  expect(JSON.stringify(patient)).not.toContain("sertralina");

  await page.goto("/prescription-check");
  await page.locator('[name="patient_id"]').selectOption("1");
  await page.locator('[name="medication_id"]').selectOption({ label: "Ibuvida (ibuprofeno)" });
  await page.locator('[name="amount"]').fill("400");
  await page.locator('[name="frequency_per_day"]').fill("2");
  await page.locator('[name="route"]').selectOption("oral");
  await page.getByRole("button", { name: "Executar checagem" }).click();
  await expect(page.getByRole("heading", { name: "Prescrição bloqueada" })).toBeVisible();
});
