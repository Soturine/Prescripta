// A entrada da demonstração: contas por função, tema escuro e a lista de roteiros.
export default async function start(rec, page) {
  await rec.step("page");
  await rec.still(160, 500);
  await rec.click(page.locator('input[name="theme"][value="dark"]'));
  await rec.still(200, 900);
  await rec.click(page.locator('input[name="theme"][value="light"]'));
  await rec.step("accounts");
  const last = page.getByRole("button", { name: /auditor@|admin@/ }).last();
  await rec.scrollTo(last, 470, 22);
  await rec.still(160, 500);
  await rec.step("tours");
  await rec.click(page.locator("button[aria-expanded]").filter({ has: page.locator("svg") }).first());
  await page.locator(".tour-panel").waitFor();
  await rec.still(200, 700);
}
