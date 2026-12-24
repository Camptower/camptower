const { test, expect, openAdmin } = require("./fixtures");
const { openCampGroup } = require("./kioskAccess");

test("Finanzdaten über die Lagerfinanzen herunterladen", async ({ page }) => {
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await openAdmin(page);
  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await page.getByLabel("Name").fill("Export-Testlager");
  await page.getByLabel("Jahr").fill("2026");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page).toHaveURL(/\/camps\/\d+\/$/);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Abrechnungsläufe & Kostenstellen", exact: true }).click();
  await page.getByRole("link", { name: "Finanzdaten exportieren" }).press("Enter");
  await expect(page.getByRole("heading", { name: "Exportzeitraum" })).toBeVisible();
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await expect(page.getByRole("button", { name: "DATEV herunterladen" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  await page.locator("#id_start").fill("2026-03-01");
  const button = page.getByRole("button", { name: "Excel herunterladen" });
  const [file] = await Promise.all([page.waitForEvent("download"), button.press("Enter")]);
  expect(file.suggestedFilename()).toMatch(/^Finanzen_\d+_2026-03-01_2026-12-31\.xlsx$/);
  expect(await file.failure()).toBeNull();
  await page.locator("#id_end").fill("2026-02-01");
  await button.click();
  await expect(page.getByRole("alert")).toContainText("Startdatum");
  expect(errors).toEqual([]);
});
