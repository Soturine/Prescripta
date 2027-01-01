// A fisioterapia abre um registro assinado: o texto não muda, a correção é outro registro.
export default async function record(rec, page) {
  await rec.enter("fisioterapia");
  await rec.step("open");
  await rec.menu("/patients");
  await rec.click(page.locator('main a[href="#/patients/1"]').first());
  await page.locator("main h1").waitFor();
  await rec.settle();
  await rec.still(200, 500);
  await rec.step("signed");
  await page.evaluate(() => { location.hash = "#/patients/1/records"; });
  await page.locator('main a[href^="#/records/"]').first().waitFor();
  await rec.settle();
  await rec.still(200, 600);
  await rec.click(page.locator('main a[href^="#/records/"]').first());
  const status = page.getByText(rec.t("records.status.signed"), { exact: true }).first();
  await status.waitFor();
  await rec.settle();
  await rec.still(200, 400);
  await rec.step("correct");
  const more = page.locator("main details > summary").filter({ hasText: rec.t("records.addSomething") });
  await rec.scrollTo(more, 150, 22);
  await rec.click(more);
  await rec.choose(page.locator("main details select").first(), "correction");
  await rec.still(200, 600);
}
