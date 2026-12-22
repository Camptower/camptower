const { fillSetupToken, expect, test: base } = require("./fixtures");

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
    await fillSetupToken(page);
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

test("direct profile fallback saves personal settings on desktop and mobile", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await openProfileTestAccount(page);
  await page.getByRole("link", { name: "E2E-Lagerzugang", exact: true }).click();
  const campUrl = page.url();
  const header = page.getByRole("navigation", { name: "Kopfzeile" });
  await expect(header.locator("[data-pwa-install]")).toHaveCount(0);
  await expect(header.getByRole("link", { name: "Passkeys", exact: true })).toHaveCount(0);
  await header.locator(".admin-profile-menu > summary").press("Enter");
  await page.goto(await header.getByRole("link", { name: "demo@example.test: Profileinstellungen" }).getAttribute("href"));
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
  await page.goto(campUrl);
  const identity = header.getByRole("link", { name: "Mara Muster: Profileinstellungen" });
  await expect(identity).toBeHidden();
  await header.locator(".admin-profile-menu > summary").press("Enter");
  await page.goto(await identity.getAttribute("href"));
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
  await page.goto(await header.getByRole("link", { name: /: Profileinstellungen$/ }).getAttribute("href"));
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

test("profile dialog offers installation with push disabled", async ({ page }, testInfo) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "userAgent", { get: () => "iPhone Safari" });
  });
  await openProfileTestAccount(page);
  const source = page.url();
  const menu = page.locator(".admin-profile-menu > summary");
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await menu.click();
    await page.getByRole("link", { name: /: Profileinstellungen$/ }).click();
    const profile = page.getByRole("dialog", { name: "Profileinstellungen" });
    await expect(profile.getByLabel("Vorname")).toBeFocused();
    await page.screenshot({ path: testInfo.outputPath(`profile-install-${width}.png`) });
    const app = profile.getByRole("region", { name: "App", exact: true });
    const install = app.getByRole("button", { name: "Installieren", exact: true });
    await expect(app.getByText("Noch nicht installiert", { exact: true })).toBeVisible();
    await install.click();
    const instructions = page.getByRole("dialog", { name: "App installieren" });
    await expect(instructions.getByText("Zum Home-Bildschirm", { exact: true })).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath(`profile-instructions-${width}.png`) });
    await instructions.getByRole("button", { name: "Schließen" }).click();
    await expect(install).toBeFocused();
    await expect(page).toHaveURL(source);
    await page.keyboard.press("Escape");
    await expect(profile).toBeHidden();
    await expect(menu).toBeFocused();
  }
});

test("profile installation instructions and saving still work without JavaScript", async ({ page, browser, baseURL }) => {
  await openProfileTestAccount(page);
  const context = await browser.newContext({ baseURL, javaScriptEnabled: false });
  try {
    await context.addCookies(await page.context().cookies());
    const fallback = await context.newPage();
    await fallback.goto(new URL(page.url()).pathname);
    await fallback.locator(".admin-profile-menu > summary").click();
    await fallback.getByRole("link", { name: /: Profileinstellungen$/ }).click();
    await expect(fallback.getByRole("heading", { name: "Profileinstellungen", exact: true })).toBeVisible();
    const app = fallback.getByRole("region", { name: "App", exact: true });
    await expect(app.getByText(/Zum Home-Bildschirm/)).toBeVisible();
    await expect(app.getByRole("button", { name: "Installieren", exact: true })).toBeHidden();
    await fallback.getByLabel("Vorname").fill("Mira");
    await fallback.getByRole("button", { name: "Stammdaten speichern" }).click();
    await expect(fallback.getByText("Profileinstellungen gespeichert.")).toBeVisible();
  } finally {
    await context.close();
  }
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
      await page.goto(await account.getAttribute("href"));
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

test("Profile settings keep their context and confirm discarding edits", { tag: "@cross-browser" }, async ({ page }) => {
  await openProfileTestAccount(page);
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 844 });
    const source = page.url();
    const menu = page.locator(".admin-profile-menu > summary");
    await menu.click();
    await page.getByRole("link", { name: /: Profileinstellungen$/ }).click();
    const overlay = page.getByRole("dialog", { name: "Profileinstellungen" });
    const name = overlay.getByLabel("Vorname");
    await expect(name).toBeVisible();
    await expect(page).toHaveURL(source);
    const bounds = await overlay.boundingBox();
    expect(Math.abs(bounds.x + bounds.width / 2 - width / 2)).toBeLessThan(2);
    expect(Math.abs(bounds.y + bounds.height / 2 - 422)).toBeLessThan(2);

    await name.fill(`Demo ${width}`);
    const backdropY = bounds.y + bounds.height / 2;
    await page.mouse.move(bounds.x + 12, backdropY);
    await page.mouse.down();
    await page.mouse.move(2, backdropY, { steps: 10 });
    await page.mouse.up();
    await expect(overlay).toBeVisible();
    await page.mouse.move(2, backdropY);
    await page.mouse.down();
    await page.mouse.wheel(0, 100);
    await page.mouse.up();
    await expect(overlay).toBeVisible();

    let confirmation;
    page.once("dialog", async prompt => {
      confirmation = prompt.message();
      await prompt.dismiss();
    });
    await page.mouse.click(2, backdropY);
    await expect.poll(() => confirmation).toContain("verwerfen");
    await expect(name).toHaveValue(`Demo ${width}`);
    for (const dismiss of [
      () => page.keyboard.press("Escape"),
      () => overlay.getByRole("button", { name: "Schließen" }).click(),
    ]) {
      page.once("dialog", prompt => prompt.dismiss());
      await dismiss();
      await expect(name).toHaveValue(`Demo ${width}`);
    }
    const lastName = overlay.getByLabel("Nachname");
    await lastName.evaluate(field => field.removeAttribute("maxlength"));
    await lastName.fill("M".repeat(151));
    const save = overlay.getByRole("button", { name: "Speichern", exact: true });
    await save.click();
    await expect(lastName).toHaveAttribute("aria-invalid", "true");
    await expect(lastName).toBeFocused();
    await expect(name).toHaveValue(`Demo ${width}`);
    await lastName.fill("Beispiel");

    await save.click();
    await expect(overlay).toBeHidden();
    await expect(page).toHaveURL(source);
    await expect(menu).toBeFocused();
    await menu.click();
    await expect(page.getByRole("link", { name: new RegExp(`Demo ${width}.*Profileinstellungen`) })).toBeVisible();
    await page.getByRole("link", { name: /: Profileinstellungen$/ }).click();
    await expect(name).toHaveValue(`Demo ${width}`);
    await name.fill("Dieser Name wird verworfen");
    page.once("dialog", prompt => prompt.accept());
    const reopened = await overlay.boundingBox();
    await page.mouse.click(2, reopened.y + reopened.height / 2);
    await expect(overlay).toBeHidden();
    await expect(menu).toBeFocused();

    await menu.click();
    await page.getByRole("link", { name: /: Profileinstellungen$/ }).click();
    await expect(name).toHaveValue(`Demo ${width}`);
    const clean = await overlay.boundingBox();
    await page.mouse.click(2, clean.y + clean.height / 2);
    await expect(overlay).toBeHidden();
    await expect(menu).toBeFocused();
  }
});

test("rapid profile dialog dismissal at 320px restores focus to the keyboard menu trigger", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 700 });
  await openProfileTestAccount(page);
  const trigger = page.locator(".admin-profile-menu > summary");
  await trigger.focus();
  await page.keyboard.press("Enter");
  const link = page.getByRole("link", { name: /: Profileinstellungen$/ });
  await expect(link).toBeVisible();
  await link.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Profileinstellungen" });
  await expect(dialog.getByLabel("Vorname")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
});
