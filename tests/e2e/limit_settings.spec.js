const { test, expect, openAdmin } = require("./fixtures");

test("operator reaches storage limits from settings and must reauthenticate", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openAdmin(page);
  await page.waitForLoadState("load");
  const trigger = page.locator(".admin-global-menu > summary");
  await expect(trigger).toHaveAttribute("aria-controls", "admin-header-menu");
  await trigger.press("Enter");
  await page.getByRole("link", { name: "Betreiberbereich", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Konfiguration und Integrationen" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Updates und Sicherungen" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Speicher und Kiosk" })).toBeHidden();
  const advanced = page.locator("summary").filter({ hasText: "Erweitert" });
  await advanced.press("Enter");
  await page.getByRole("link", { name: "Speicher und Kiosk" }).click();
  await expect(page.getByLabel("Belege je Lager (MiB)")).toHaveValue("512");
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

test("operator configures retention with a signed preview and manages independent switches", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openAdmin(page);
  await page.goto("/settings/operator/");
  const retention = page.locator("#retention");
  const push = page.locator("#push");
  const password = "strong-test-pass-123";
  await expect(page.getByRole("link", { name: "E-Mail und SMTP" })).toHaveAttribute("href", "/settings/email/");
  await retention.locator("summary").press("Enter");
  await retention.getByLabel("E-Mail-Zustellungen (Tage)").fill("30");
  await retention.getByLabel("Aktuelles Passwort").fill(password);
  await retention.getByRole("button").click();
  await expect(retention.getByRole("alert")).toContainText("unwiderruflich");
  await expect(retention.getByLabel("Aktuelles Passwort")).toHaveValue("");
  await retention.getByRole("checkbox").check();
  await retention.getByLabel("Aktuelles Passwort").fill(password);
  await retention.getByRole("button").click();
  await expect(page.getByRole("status").filter({ hasText: "Betreibereinstellungen gespeichert" })).toBeVisible();
  await page.reload();
  await retention.locator("summary").press("Enter");
  await expect(retention.getByLabel("E-Mail-Zustellungen (Tage)")).toHaveValue("30");
  await retention.locator("summary").press("Enter");
  await push.locator("summary").press("Enter");
  await push.getByLabel("VAPID-Kontakt").fill("mailto:kontakt@example.test");
  await push.getByLabel("Prüfintervall").fill("45");
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 844 });
    for (const colorScheme of ["dark", "light"]) {
      await page.emulateMedia({ colorScheme });
      await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await push.getByRole("button").click({ trial: true });
    }
  }
  await push.getByLabel("Aktuelles Passwort").fill(password);
  await push.getByRole("button").click();
  await expect(page.getByRole("status").filter({ hasText: "Betreibereinstellungen gespeichert" })).toBeVisible();
  await push.locator("summary").press("Enter");
  await expect(push.getByLabel("Prüfintervall")).toHaveValue("45");
  await push.getByLabel("Status").selectOption("on");
  await push.getByLabel("Aktuelles Passwort").fill(password);
  await push.getByRole("button").click();
  await expect(push.getByRole("alert")).toContainText("HTTPS");
  await expect(push.getByLabel("Aktuelles Passwort")).toHaveValue("");
});
