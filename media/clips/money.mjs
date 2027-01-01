// A recepção cobra um atendimento e registra o recebimento; a administração vê o estoque.
export default async function money(rec, page) {
  await rec.enter("recepcao");
  await rec.step("open");
  await rec.menu("/finance");
  await rec.step("charge");
  const visit = page.getByRole("checkbox", { name: /Ana Exemplo/ }).first();
  await visit.waitFor();
  await rec.click(visit);
  await rec.click(page.getByRole("button", { name: rec.t("finance.billable.charge") }).first());
  const dialog = page.getByRole("dialog");
  await dialog.waitFor();
  await rec.settle();
  await rec.still(200, 500);
  await rec.step("receive");
  const receive = dialog.getByRole("button", { name: rec.t("finance.charges.receiveSubmit") });
  await receive.scrollIntoViewIfNeeded();
  await rec.still(160, 200);
  await rec.click(receive);
  await rec.still(200, 600);
}
