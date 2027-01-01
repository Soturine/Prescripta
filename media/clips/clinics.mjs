// A mesma psicóloga troca de clínica: pacientes, menu e permissões mudam juntos.
const OTHER = /Espaço Escuta|Listening Space|Espacio Escucha/;
export default async function clinics(rec, page) {
  await rec.enter("psicologia");
  await rec.step("switch");
  await rec.click(page.locator("header details > summary").first());
  const other = page.getByRole("button", { name: OTHER });
  await other.waitFor();
  await rec.still(160, 700);
  await rec.click(other);
  await page.locator("header details > summary").first().filter({ hasText: OTHER }).waitFor();
  await rec.settle();
  await rec.still(200, 500);
}
