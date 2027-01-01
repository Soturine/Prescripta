// A recepção abre a agenda de hoje e aprova um pedido que veio do portal.
export default async function reception(rec, page) {
  await rec.enter("recepcao");
  const title = page.locator("main h1");
  await rec.step("day");
  await rec.still(150, 300);
  await rec.scrollTo(page.getByRole("tablist").first(), 90, 16);
  await rec.step("requests");
  await rec.click(page.getByRole("tab", { name: new RegExp(`^${rec.t("schedule.tabs.requested")}`) }));
  await title.waitFor();
  const answer = page.getByRole("button", { name: new RegExp(rec.t("schedule.requested.answer")) }).first();
  await answer.waitFor();
  await rec.settle();
  await rec.still(200, 300);
  await rec.step("answer");
  await rec.click(answer);
  const dialog = page.getByRole("dialog");
  await dialog.waitFor();
  await rec.settle();
  await rec.still(200, 700);
  const approve = dialog.getByRole("button", { name: rec.t("schedule.actions.approve") });
  await approve.scrollIntoViewIfNeeded();
  await rec.still(160, 200);
  await rec.click(approve);
  await rec.still(200, 500);
}
