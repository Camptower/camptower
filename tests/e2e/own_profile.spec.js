const { expect, test: base } = require("./fixtures");

// Use a separate worker pool so profile edits cannot change other specs' accounts.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});

async function openProfileTestAccount(page) {
  const email = "demo@example.test";
  const password = "synthetic-profile-password-42";
  await page.goto("/setup/");
  if (new URL(page.url()).pathname === "/login/") {
    await page.locator("#id_username").fill(email);
    await page.locator("#id_password").fill(password);
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  } else {
    await expect(page.getByRole("heading", { name: "Ersteinrichtung" })).toBeVisible();
    await page.locator("#id_username").fill("demo");
    await page.locator("#id_email").fill(email);
    await page.locator("#id_password1").fill(password);
    await page.locator("#id_password2").fill(password);
    await page.getByRole("button", { name: "Admin anlegen" }).click();
  }
  await expect(page).toHaveURL(/\/camps\/?$/);
}

async function expectProfileFieldSpacing(page) {
  for (const name of ["Vorname", "Nachname", "Telefon"]) {
    const row = page.getByLabel(new RegExp(`^${name}:?$`)).locator("..");
    await expect(row).toHaveCSS("display", "grid");
    await expect(row).toHaveCSS("margin-bottom", "16px");
  }
}

test("back-office account identity opens and saves personal settings on desktop and mobile", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await openProfileTestAccount(page);
  const header = page.getByRole("navigation", { name: "Kopfzeile" });
  await expect(header.locator("[data-pwa-install]")).toHaveCount(0);
  await expect(header.getByRole("link", { name: "Passkeys", exact: true })).toHaveCount(0);
  await header.getByRole("link", { name: "demo@example.test: Profileinstellungen" }).click();
  await expect(page.getByRole("heading", { name: "Profileinstellungen", exact: true })).toBeVisible();
  await page.getByLabel("Vorname").fill("Mara");
  await page.getByLabel("Nachname").fill("Muster");
  await page.getByLabel("Telefon").fill("0123 4567");
  await page.getByRole("button", { name: "Stammdaten speichern" }).click();
  await expect(page.getByText("Profileinstellungen gespeichert.")).toBeVisible();
  await expect(page.getByLabel("Telefon")).toHaveValue("0123 4567");
  await expect(header.getByRole("link", { name: "Mara Muster: Profileinstellungen" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("link", { name: "Passkeys verwalten" })).toBeVisible();
  await expectProfileFieldSpacing(page);
  await page.screenshot({ path: testInfo.outputPath("profile-desktop.png"), fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/camps/");
  const identity = header.getByRole("link", { name: "Mara Muster: Profileinstellungen" });
  await expect(identity).toBeHidden();
  await header.locator(".admin-global-menu > summary").press("Enter");
  await identity.press("Enter");
  await expect(page.getByRole("heading", { name: "Profileinstellungen", exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
  await expectProfileFieldSpacing(page);
  await page.screenshot({ path: testInfo.outputPath("profile-mobile.png"), fullPage: true });
});

test("the profile opens the iOS installation guide and hides installation in standalone mode", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "userAgent", { get: () => "iPhone Safari" });
  });
  await openProfileTestAccount(page);
  const header = page.getByRole("navigation", { name: "Kopfzeile" });
  await expect(header.locator("[data-pwa-install]")).toHaveCount(0);
  await header.getByRole("link", { name: /: Profileinstellungen$/ }).click();
  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute("href", /manifest\.webmanifest$/);
  const app = page.getByRole("region", { name: "App", exact: true });
  await app.getByRole("button", { name: "Installieren", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "App installieren" });
  await expect(dialog.getByText("Zum Home-Bildschirm", { exact: true })).toBeVisible();
  await dialog.getByRole("button", { name: "Schließen" }).click();
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "standalone", { get: () => true });
  });
  await page.reload();
  await expect(app.getByText("Installiert", { exact: true })).toBeVisible();
  await expect(app.locator("[data-pwa-install]")).toBeHidden();
});
