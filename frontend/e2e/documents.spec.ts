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

test("laudo digitalizado: número lido de imagem só entra marcado um a um", async ({ page, context }) => {
  const printer = await context.newPage();
  await printer.setViewportSize({ width: 1240, height: 1000 });
  await printer.setContent(`<body style="font: 26px Arial; line-height: 1.7; margin: 80px">
    <p>Nega alergia a penicilina. Alergia a dipirona confirmada em 2019.</p>
    <p>Creatinina 1,4 mg/dL</p><p>Potássio 5,6 mEq/L</p></body>`);
  const image = (await printer.screenshot()).toString("base64");
  await printer.setContent(`<body style="margin: 0"><img src="data:image/png;base64,${image}" style="width: 100%"></body>`);
  const buffer = await printer.pdf({ format: "A4" });
  await printer.close();

  await login(page, "medico");
  await page.goto("/patients/2");
  const documents = page.getByRole("region", { name: "Documentos clínicos" });
  await documents.getByLabel(/Arquivo PDF, até/).setInputFiles({ name: "scan.pdf", mimeType: "application/pdf", buffer });
  await documents.getByLabel("Título do documento").fill("Laudo digitalizado fictício");
  await documents.getByRole("button", { name: "Anexar documento" }).click();
  const read = documents.getByRole("button", { name: "Ler 1 página digitalizada" });
  await expect(read.or(documents.getByText(/não foi lida/)).first()).toBeVisible();
  test.skip(!process.env.PRESCRIPTA_REQUIRE_OCR && !(await read.isVisible()), "sem os dados de idioma: python -m app.cli.ocr_data");
  await read.click();

  await expect(documents.getByText(/Páginas lidas de imagem: 1/)).toBeVisible({ timeout: 40_000 });
  await expect(documents.getByRole("checkbox", { name: /^penicilina/i })).toBeHidden();
  await expect(documents.getByRole("checkbox", { name: /Marcar (todos|os demais) em exames/ })).toBeHidden();
  const creatinine = documents.getByRole("checkbox", { name: /Creatinina/ });
  await expect(creatinine).toHaveAccessibleName(/Compare o número com o original/);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await documents.getByRole("checkbox", { name: /^dipirona/i }).check();
  await documents.getByRole("button", { name: /^Registrar 1 aceitos/ }).click();
  await expect(documents.getByRole("heading", { name: "Aceitos (1)" })).toBeVisible();
});
