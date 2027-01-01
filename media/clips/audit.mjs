// Auditoria: eventos e o relatório emitido com código de verificação.
export default async function audit(rec, page) {
  await rec.enter("auditor");
  await rec.step("events");
  await rec.menu("/audit");
  await rec.scrollTo(page.locator("main table").first(), 130, 20);
  await rec.still(160, 500);
  await rec.step("reports");
  const pdf = page.getByRole("button", { name: rec.t("audit.generatePdf") });
  await pdf.evaluate((element) => element.scrollIntoView({ block: "center", behavior: "instant" }));
  await rec.still(200, 200);
  await rec.click(pdf);
  await page.waitForTimeout(1500);
  await rec.menu("/reports");
  await rec.still(200, 700);
}
