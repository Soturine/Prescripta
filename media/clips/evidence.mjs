// Pesquisa e auditoria.
export default async function evidence(rec, page) {
  await rec.enter("pesquisa");
  await rec.step("study");
  await rec.menu("/research");
  await rec.step("analysis");
  await rec.click(page.getByRole("tab", { name: rec.t("research.tabs.analysis") }));
  await rec.still(200, 500);
}
