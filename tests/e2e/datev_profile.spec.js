const { readFile } = require("node:fs/promises");
const { test, expect, openAdmin, runDjangoShell, waitForPageFonts } = require("./fixtures");
const { openCampGroup } = require("./kioskAccess");

async function checkLayout(page, action) {
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 844 });
    for (const colorScheme of ["light", "dark"]) {
      await page.emulateMedia({ colorScheme });
      await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await action.click({ trial: true });
    }
  }
}

test("DATEV-Profil im Lager prüfen, aktivieren und im Buchungsstapel verwenden", {
  tag: "@cross-browser",
}, async ({ page }, testInfo) => {
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", event => {
    if (event.type() === "error") errors.push(event.text());
  });
  page.on("response", response => {
    if (response.status() >= 400) errors.push(response.url());
  });
  await openAdmin(page);
  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await page.getByLabel("Name").fill("DATEV-Testlager");
  await page.getByLabel("Jahr").fill("2025");
  await page.getByRole("button", { name: "Speichern" }).click();
  await waitForPageFonts(page, /\/camps\/\d+\/$/);
  const campId = new URL(page.url()).pathname.split("/")[2];
  runDjangoShell(testInfo.workerIndex, `
from billing.models import Camp
from tests.factories import ParticipantFactory, PaymentFactory
PaymentFactory(participant=ParticipantFactory(camp=Camp.objects.get(pk=${campId})), method="Bar")
`);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Abrechnungsläufe & Kostenstellen", exact: true }).click();
  await page.getByRole("link", { name: "Finanzdaten exportieren" }).press("Enter");
  await page.getByRole("link", { name: "DATEV-Profil verwalten" }).press("Enter");
  await waitForPageFonts(page, `/camps/${campId}/export/finance/datev/`);
  await expect(page.getByRole("heading", { level: 1, name: "DATEV-Profil" })).toBeVisible();
  await page.locator("#id_consultant_number").fill("12345");
  await page.locator("#id_client_number").fill("67890");
  await page.locator("#id_fiscal_year_start").fill("2025-01-01");
  await page.locator("#id_account_length").fill("4");
  await page.locator("#id_chart_of_accounts").fill("42");
  await page.locator("#id_batch_name").fill("Teststapel");
  await expect(page.locator("#id_currency")).toHaveValue("EUR");
  await page.locator("#id_rules-0-kind").selectOption("payment");
  await expect(page.locator("#id_rules-0-scope")).toHaveValue("");
  await page.locator("#id_rules-0-scope").selectOption("all");
  await page.locator("#id_rules-0-category").fill("Bar");
  await page.locator("#id_rules-0-account").fill("1234");
  await page.locator("#id_rules-0-counter_account").fill("5678");
  await page.locator("#id_rules-0-side").selectOption("S");
  await page.locator("#id_rules-0-kost1_sphere").fill("1");

  const preview = page.getByRole("button", { name: "Vorschau prüfen" });
  await checkLayout(page, preview);
  await preview.press("Enter");
  await expect(page.getByRole("heading", { level: 2, name: "Vorschau" })).toBeVisible();
  await expect(page.locator("main")).toContainText("Teststapel");
  await expect(page.locator("main")).toContainText("5678");
  const password = page.locator("#id_current_password");
  await expect(password).toHaveAttribute("type", "password");
  await password.fill("strong-test-pass-123");
  await page.locator("#id_confirm").press("Space");
  await expect(page.locator("#id_confirm")).toBeChecked();
  const activate = page.getByRole("button", { name: "Profil aktivieren" });
  await checkLayout(page, activate);
  await activate.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "Revision 1" })).toBeVisible();
  await page.reload();
  await expect(page.locator("#id_rules-0-account")).toHaveValue("1234");
  await expect(page.locator("#id_rules-0-counter_account")).toHaveValue("5678");
  await page.getByRole("link", { name: /Zurück zum Finanzexport/ }).press("Enter");
  await waitForPageFonts(page, `/camps/${campId}/export/finance/`);
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "DATEV herunterladen" }).press("Enter"),
  ]);
  expect(download.suggestedFilename()).toBe(`EXTF_CampTower_${campId}_2025-01-01_2025-12-31.csv`);
  expect(await download.failure()).toBeNull();
  const lines = (await readFile(await download.path(), "latin1")).split("\r\n");
  expect(lines).toHaveLength(4);
  expect(lines[0]).toContain(';12345;67890;20250101;4;20250101;20251231;"Teststapel";');
  expect(lines[2].split(";").slice(0, 10)).toEqual(["10,00", '"S"', "", "", "", "", "1234", "5678", "", "0107"]);
  expect(lines[2].split(";")[36]).toBe('"1"');
  expect(errors).toEqual([]);
});
