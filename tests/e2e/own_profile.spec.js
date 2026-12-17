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
  const section = page.getByRole("region", { name: "Meine Stammdaten" });
  await expect(section.getByRole("button", { name: "Stammdaten speichern" })).toBeVisible();

  const fields = ["first_name", "last_name", "phone"];
  const boxes = await section.evaluate((region, names) => {
    const fieldRects = names.map((name) => {
      const field = region.querySelector(`input[name="${name}"]`);
      const label = field.labels[0];
      return { input: field.getBoundingClientRect().toJSON(), label: label.getBoundingClientRect().toJSON() };
    });
    return { fieldRects, save: region.querySelector("button[type=submit]").getBoundingClientRect().toJSON() };
  }, fields);

  for (const { input, label } of boxes.fieldRects) {
    expect(input.top - label.bottom).toBeCloseTo(4, 0);
  }
  const desktop = page.viewportSize().width >= 900;
  if (desktop) {
    const [firstName, lastName, phone] = boxes.fieldRects;
    expect(firstName.label.top).toBeCloseTo(lastName.label.top, 0);
    expect(lastName.input.left - firstName.input.right).toBeCloseTo(16, 0);
    expect(phone.input.width).toBeCloseTo(lastName.input.right - firstName.input.left, 0);
  }
  for (let i = desktop ? 2 : 1; i < boxes.fieldRects.length; i++) {
    expect(boxes.fieldRects[i].label.top - boxes.fieldRects[i - 1].input.bottom).toBeCloseTo(16, 0);
  }
  const last = boxes.fieldRects.at(-1).input;
  expect(boxes.save.top - last.bottom).toBeCloseTo(16, 0);
  expect(boxes.save.right).toBeCloseTo(last.right, 0);
}

test("back-office account identity opens and saves personal settings on desktop and mobile", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await openProfileTestAccount(page);
  const header = page.getByRole("navigation", { name: "Kopfzeile" });
  await expect(header.locator("[data-pwa-install]")).toHaveCount(0);
  await expect(header.getByRole("link", { name: "Passkeys", exact: true })).toHaveCount(0);
  await header.locator(".admin-profile-menu > summary").press("Enter");
  await header.getByRole("link", { name: "demo@example.test: Profileinstellungen" }).click();
  await expect(page.getByRole("heading", { name: "Profileinstellungen", exact: true })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Lagerbereich" })).toContainText("E2E-Lagerzugang");
  await expect(page.locator("#admin-sidebar-items").getByRole("link", { name: "Übersicht", exact: true })).toBeVisible();
  await page.getByLabel("Vorname").fill("Mara");
  await page.getByLabel("Nachname").fill("Muster");
  await page.getByLabel("Telefon").fill("0123 4567");
  await page.getByRole("button", { name: "Stammdaten speichern" }).click();
  await expect(page.getByText("Profileinstellungen gespeichert.")).toBeVisible();
  await expect(page.getByLabel("Telefon")).toHaveValue("0123 4567");
  const profileMenu = page.locator(".admin-profile-menu > summary");
  await profileMenu.press("Enter");
  await expect(page.locator(".admin-profile-menu").getByRole("link", { name: "Mara Muster: Profileinstellungen" })).toHaveAttribute("aria-current", "page");
  await profileMenu.press("Escape");
  await expect(page.getByRole("link", { name: "Passkeys verwalten" })).toBeVisible();
  await expectProfileFieldSpacing(page);
  await page.screenshot({ path: testInfo.outputPath("profile-desktop.png"), fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/camps/");
  const identity = header.getByRole("link", { name: "Mara Muster: Profileinstellungen" });
  await expect(identity).toBeHidden();
  await header.locator(".admin-profile-menu > summary").press("Enter");
  await identity.press("Enter");
  await expect(page.getByRole("heading", { name: "Profileinstellungen", exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
  await expectProfileFieldSpacing(page);
  await page.screenshot({ path: testInfo.outputPath("profile-mobile.png"), fullPage: true });

  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.screenshot({ path: testInfo.outputPath("profile-mobile-dark.png"), fullPage: true });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.screenshot({ path: testInfo.outputPath("profile-desktop-dark.png"), fullPage: true });

  await page.setViewportSize({ width: 320, height: 844 });
  const close = await page.getByRole("link", { name: "Schließen", exact: true }).boundingBox();
  const save = await page.getByRole("button", { name: "Stammdaten speichern" }).boundingBox();
  for (const control of [close, save]) {
    expect(control.height).toBeGreaterThanOrEqual(44);
    expect(control.x).toBeGreaterThanOrEqual(0);
    expect(control.x + control.width).toBeLessThanOrEqual(320);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
});

test("the profile opens the iOS installation guide and hides installation in standalone mode", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "userAgent", { get: () => "iPhone Safari" });
  });
  await openProfileTestAccount(page);
  const header = page.getByRole("navigation", { name: "Kopfzeile" });
  await expect(header.locator("[data-pwa-install]")).toHaveCount(0);
  await header.locator(".admin-profile-menu > summary").press("Enter");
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

test("Close returns to the previous admin page on desktop and mobile", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await openProfileTestAccount(page);
  const header = page.getByRole("navigation", { name: "Kopfzeile" });
  const account = header.getByRole("link", { name: /: Profileinstellungen$/ });
  const close = page.getByRole("link", { name: "Schließen", exact: true });

  for (const viewport of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    await test.step(`${viewport.width}px`, async () => {
      await page.setViewportSize(viewport);
      await page.goto("/users/");
      await header.locator(".admin-profile-menu > summary").press("Enter");
      await account.press("Enter");
      await expect(page.getByRole("heading", { name: "Profileinstellungen", exact: true })).toBeVisible();
      await expect(close).toHaveAttribute("href", "/users/");
      await close.focus();
      await close.press("Enter");
      await expect(page).toHaveURL(/\/users\/$/);
    });
  }

  await page.goto("/account/profile/");
  await expect(close).toHaveAttribute("href", "/camps/");
});

test.describe("intercepted profile requests", () => {
  // A service worker can bypass Playwright's request interception in WebKit.
  test.use({ serviceWorkers: "block" });

  test("profile save keeps its position, rejects duplicate submits and recovers from a failed response", async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await openProfileTestAccount(page);
    await page.goto("/account/profile/");

    const section = page.getByRole("region", { name: "Meine Stammdaten" });
    const firstName = section.getByLabel("Vorname");
    const save = section.getByRole("button", { name: "Stammdaten speichern" });
    await firstName.fill("Alex");
    const initialBox = await save.boundingBox();
    let requests = 0;
    let releaseFirstRequest;
    const firstRequest = new Promise((resolve) => { releaseFirstRequest = resolve; });

    await page.route(/\/account\/profile\//, async (route) => {
      if (route.request().method() !== "POST") {
        await route.continue();
        return;
      }
      requests += 1;
      if (requests === 1) {
        await firstRequest;
        await route.fulfill({ status: 503, body: "Synthetic server failure" });
        return;
      }
      await route.continue();
    });

    await save.click({ noWaitAfter: true });
    const pendingButton = section.getByRole("button", { name: "Speichert …", exact: true });
    await expect(pendingButton).toHaveAttribute("aria-disabled", "true");
    await expect(section.getByRole("status")).toHaveText("Speichert …");
    expect(await pendingButton.boundingBox()).toEqual(initialBox);
    await expect(page.getByText("Profileinstellungen gespeichert.")).toHaveCount(0);
    await page.screenshot({ path: testInfo.outputPath("profile-mobile-pending.png") });
    await pendingButton.press("Enter");
    await firstName.press("Enter");
    releaseFirstRequest();

    await expect(section.getByRole("alert")).toContainText("konnten nicht gespeichert werden");
    await expect(firstName).toHaveValue("Alex");
    await expect(save).toBeEnabled();
    expect(requests).toBe(1);
    await page.screenshot({ path: testInfo.outputPath("profile-mobile-save-error.png") });

    await save.click();
    await expect(page.getByText("Profileinstellungen gespeichert.")).toBeVisible();
    expect(requests).toBe(2);
    await expect(firstName).toHaveValue("Alex");
    await page.screenshot({ path: testInfo.outputPath("profile-mobile-saved.png") });
  });
});

test("profile save shows a server validation error at the field and retains the entered values", async ({ page }, testInfo) => {
  await openProfileTestAccount(page);
  await page.goto("/account/profile/");
  const section = page.getByRole("region", { name: "Meine Stammdaten" });
  const lastName = section.getByLabel("Nachname");
  await section.getByLabel("Vorname").fill("Alex");
  await lastName.evaluate((field) => field.removeAttribute("maxlength"));
  const excessiveName = "M".repeat(151);
  await lastName.fill(excessiveName);
  const save = section.getByRole("button", { name: "Stammdaten speichern" });
  await save.click();

  await expect(lastName).toHaveAttribute("aria-invalid", "true");
  const errorId = await lastName.getAttribute("aria-describedby");
  await expect(page.locator(`[id="${errorId}"]`)).toBeVisible();
  await expect(lastName).toBeFocused();
  await expect(lastName).toHaveValue(excessiveName);
  await expect(section.getByLabel("Vorname")).toHaveValue("Alex");
  await expect(page.getByText("Profileinstellungen gespeichert.")).toHaveCount(0);
  await expect(save).toBeEnabled();
  await page.screenshot({ path: testInfo.outputPath("profile-desktop-validation.png") });
});
