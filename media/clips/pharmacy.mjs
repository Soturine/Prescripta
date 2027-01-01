// Farmácia: intervenções, catálogo, dados de outro sistema e estoque.
export default async function pharmacy(rec, page) {
  await rec.enter("farmacia");
  await rec.step("interventions");
  await rec.menu("/pharmacy");
  await rec.step("catalogue");
  await rec.menu("/medications");
  await rec.scrollTo(page.getByRole("heading", { name: rec.t("medicationsPage.list") }), 120, 24);
  await rec.still(160, 500);
  await rec.step("import");
  await rec.menu("/clinical-imports");
  await rec.still(160, 500);
  await rec.step("stock");
  await rec.menu("/stock");
  await rec.still(160, 500);
}
