// Administração: equipe, módulos da clínica e estado da IA.
export default async function management(rec, page) {
  await rec.enter("admin");
  await rec.step("team");
  await rec.menu("/users");
  await rec.step("modules");
  await rec.menu("/organization");
  await rec.scrollTo(page.getByRole("heading", { level: 2 }).nth(1), 110, 18);
  await rec.step("ai");
  await rec.menu("/settings/ai");
  await rec.still(160, 400);
}
