const { test, expect, openAdmin } = require("./fixtures");

test("operator reaches storage limits from settings and must reauthenticate", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openAdmin(page);
  await page.waitForLoadState("load");
  const trigger = page.locator(".admin-global-menu > summary");
  await expect(trigger).toHaveAttribute("aria-controls", "admin-header-menu");
  await trigger.press("Enter");
  await page.getByRole("link", { name: "Speicher und Kiosk" }).click();
  await expect(page).toHaveURL(/\/settings\/limits\/$/);
  const pending = page.getByLabel("Offene Anträge je Person");
  const password = page.getByLabel("Aktuelles Passwort");
  const submit = page.getByRole("button", { name: "Änderungen speichern" });
  await expect(pending).toHaveValue("25");
  await expect(password).toHaveAttribute("type", "password");
  await password.fill("rejected-example");
  await submit.click();
  await expect(page.getByText(/Bitte bestätige die Änderung/)).toBeVisible();
  await expect(password).toHaveValue("");
  await password.fill("strong-test-pass-123");
  await submit.click();
  await expect(page.getByRole("status").filter({ hasText: "wurden gespeichert" })).toBeVisible();
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 844 });
    for (const colorScheme of ["dark", "light"]) {
      await page.emulateMedia({ colorScheme });
      await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      await submit.scrollIntoViewIfNeeded();
      await submit.click({ trial: true });
    }
  }
  await page.goto("/setup/");
  await expect(page).toHaveURL(/\/camps\/$/);
});
