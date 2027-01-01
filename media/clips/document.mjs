// O médico anexa um laudo fictício, vê de que frase saiu cada item e aceita só a alergia.
import { textPdf } from "./_pdf.mjs";
const REPORT = {
  "pt-BR": ["Resumo de consulta ficticio", "Alergias:", "- Ibuprofeno (urticaria em 2019)", "Nega alergia a penicilina.", "Mae com diabetes.", "Em uso de sertralina 50 mg pela manha."],
  "en-US": ["Made-up visit summary", "Allergies:", "- Ibuprofen (hives in 2019)", "Denies allergy to penicillin.", "Mother with diabetes.", "Taking sertraline 50 mg in the morning."],
  "es-ES": ["Resumen de consulta ficticio", "Alergias:", "- Ibuprofeno (urticaria en 2019)", "Niega alergia a penicilina.", "Madre con diabetes.", "En tratamiento con sertralina 50 mg por la manana."],
};
/** O laudo fictício em PDF, no idioma do clipe. */
export const reportPdf = (locale) => ({ name: "laudo.pdf", mimeType: "application/pdf", buffer: textPdf(REPORT[locale]) });
export default async function document(rec, page, locale) {
  await rec.enter("medico");
  await rec.step("open");
  await rec.menu("/patients");
  await rec.click(page.locator('main a[href="#/patients/1"]').first());
  await page.locator("main h1").waitFor();
  await rec.settle();
  await rec.still(200, 500);
  const documents = page.getByRole("region", { name: rec.t("documents.title") });
  await rec.step("attach");
  await documents.locator('input[type="file"]').setInputFiles(reportPdf(locale));
  await documents.getByLabel(rec.t("documents.documentTitle")).fill({ "pt-BR": "Laudo fictício", "en-US": "Made-up report", "es-ES": "Informe ficticio" }[locale]);
  const attach = documents.getByRole("button", { name: rec.t("documents.attach") });
  await rec.scrollTo(attach, 420, 16);
  await rec.click(attach);
  const extract = documents.getByRole("button", { name: rec.t("documents.extract") }).first();
  await extract.waitFor();
  await rec.scrollTo(extract, 380, 10);
  await rec.click(extract);
  const found = documents.getByRole("heading", { name: rec.t("documents.review.title") });
  await found.waitFor();
  await rec.settle();
  await rec.step("review");
  await rec.scrollTo(found, 110, 18);
  await rec.still(160, 300);
  const allergy = documents.getByRole("checkbox", { name: /^ibuprofen/i });
  const medicine = documents.getByRole("checkbox", { name: /^sertralin/i });
  const row = (box) => box.locator("xpath=ancestor::li[1]");
  await rec.region("items", row(allergy), row(medicine));
  await rec.step("accept");
  await rec.click(allergy);
  const save = documents.locator("button", { hasText: "1" }).filter({ hasText: new RegExp(rec.t("documents.review.submit", { accepted: 1, count: 1, rejected: ".*" }).slice(0, 8)) }).first();
  await rec.scrollTo(save, 430, 14);
  await rec.click(save);
  await rec.still(200, 600);
}
