// O médico prescreve Novalgina para quem tem alergia a dipirona; depois, um caso em que faltam dados.
export default async function check(rec, page) {
  await rec.enter("medico");
  await rec.step("open");
  await rec.menu("/prescription-check");
  const patient = page.locator('[name="patient_id"]');
  const run = page.locator('main form button[type="submit"]').last();
  const fill = async (who, medication, amount) => {
    await rec.scrollTo(patient, 190, 12);
    await rec.choose(patient, who);
    await rec.choose(page.locator('[name="medication_id"]'), { label: medication });
    await page.locator('[name="amount"]').fill("");
    await rec.type(page.locator('[name="amount"]'), amount);
    await rec.scrollTo(page.locator('[name="frequency_per_day"]'), 200, 12);
    await page.locator('[name="frequency_per_day"]').fill("");
    await rec.type(page.locator('[name="frequency_per_day"]'), "3");
    await rec.choose(page.locator('[name="route"]'), "oral");
  };
  const answer = async (state) => {
    await rec.scrollTo(run, 430, 14);
    await rec.click(run);
    const band = page.locator(`main .decision-band[data-state="${state}"]`);
    await band.waitFor();
    await rec.settle();
    await rec.still(200, 250);
    await rec.scrollTo(band, 125, 18);
    return band.getByRole("heading").first();
  };
  await rec.step("fill");
  await fill("1", "Novalgina Demo (dipirona)", "500");
  await rec.step("run");
  const blocked = await answer("blocked");
  await rec.region("blocked", blocked, blocked.locator("xpath=following-sibling::*[1]"));
  await rec.region("blocked-area", blocked, blocked.locator("xpath=following-sibling::*[2]"));
  await rec.step("finding");
  const finding = page.getByRole("heading", { name: "Alergia relevante identificada" });
  await rec.scrollTo(finding, 300, 16);
  await rec.region("finding", finding, finding.locator("xpath=following-sibling::*[1]"));
  await rec.step("second");
  await fill("2", "Metfor (metformina)", "500");
  const missing = await answer("insufficient");
  await rec.region("missing", missing, missing.locator("xpath=following-sibling::*[1]"));
  await rec.still(160, 400);
}
