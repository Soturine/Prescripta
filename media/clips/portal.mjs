// A paciente entra no portal e pede um horário.
// No telefone: a mesma tela, na largura de um aparelho comum.
export const viewport = { width: 400, height: 640 };
export default async function portal(rec, page) {
  await rec.step("open");
  await rec.click(page.locator('a[href="#/portal/demo"]'));
  const fill = page.getByRole("button", { name: rec.t("portal.signIn.fill") });
  await fill.waitFor();
  await rec.settle();
  await rec.still(200, 400);
  await rec.step("enter");
  await rec.click(fill);
  await rec.click(page.locator('form button[type="submit"]').first());
  await page.getByRole("button", { name: rec.t("portal.terms.read") }).waitFor();
  await rec.settle();
  await rec.click(page.getByRole("button", { name: rec.t("portal.terms.read") }));
  await rec.still(200, 500);
  await rec.step("ask");
  await rec.click(page.getByRole("link", { name: rec.t("portal.appointments.ask") }));
  await page.locator('input[type="radio"]').first().waitFor();
  await rec.settle();
  await rec.click(page.locator('input[type="radio"]').first(), { dx: 0.5 });
  const slot = page.locator(".slot-chip").first();
  await slot.waitFor();
  await rec.scrollTo(slot, 330, 14);
  await rec.click(slot);
  const send = page.getByRole("button", { name: rec.t("portal.booking.submit") });
  await rec.scrollTo(send, 430, 12);
  await rec.click(send);
  await rec.still(200, 600);
}
