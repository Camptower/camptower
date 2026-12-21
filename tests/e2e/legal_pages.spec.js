const { fillSetupToken, expect, test } = require("./fixtures");
const { configureCampKioskAccess, openCampNavigation, openKiosk } = require("./kioskAccess");

async function setupFirstAdmin(page) {
  await page.goto("/setup/");
  if (page.url().includes("/login/")) {
    await page.locator("#id_username").fill("admin");
    await page.locator("#id_password").fill("strong-test-pass-123");
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
    await expect(page).toHaveURL(/\/camps\/$/);
    return;
  }
  await page.locator("#id_username").fill("admin");
  await page.locator("#id_email").fill("admin@example.test");
  await page.locator("#id_password1").fill("strong-test-pass-123");
  await page.locator("#id_password2").fill("strong-test-pass-123");
  await fillSetupToken(page);
  await page.getByRole("button", { name: "Admin anlegen" }).click();
  await expect(page).toHaveURL(/\/camps\/$/);
}

async function createCampAndParticipant(page) {
  const start = new Date();
  const end = new Date(start);
  end.setDate(end.getDate() + 2);
  const dateValue = (date) => {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
  };
  await page.goto("/camps/");
  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await page.getByLabel("Name").fill(`Rechtliches ${Date.now()}`);
  await page.getByLabel("Jahr").fill(String(start.getFullYear()));
  await page.getByLabel("Beginn").fill(dateValue(start));
  await page.locator("#id_ends_on").fill(dateValue(end));
  await page.getByRole("button", { name: "Speichern" }).click();
  await configureCampKioskAccess(page);

  await page.locator('[data-kpi="people"]').click();
  await page.getByRole("link", { name: "Teilnehmer anlegen" }).click();
  await page.getByLabel("Vorname").fill("Rechtliches");
  await page.getByLabel("Nachname").fill("Testkonto");
  await page.getByRole("button", { name: "Speichern" }).click();
  await page.locator(".participant-more-actions > summary").click();
  await page.getByRole("link", { name: "PIN setzen", exact: true }).click();
  await page.getByLabel("Neue PIN").fill("246813");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Teilnehmer-PIN wurde gesetzt.")).toBeVisible();
}

test.use({ serviceWorkers: "block" });

test("global admin edits escaped legal pages and gets an explicit template action", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await setupFirstAdmin(page);
  await page.goto("/settings/legal/");

  await expect(page.getByRole("heading", { name: "Globale Rechtstexte" })).toBeVisible();
  await expect(page.getByText(/Prüfen und ergänzen Sie die Betreiberangaben/i)).toBeVisible();
  await expect(page.locator(".site-footer")).toContainText("Built with love by Jan Sellerbeck 🦫");
  await expect(page.locator(".site-footer").getByRole("link", { name: "Impressum" })).toHaveAttribute(
    "href",
    "/legal/impressum/",
  );
  await expect(page.locator(".site-footer").getByRole("link", { name: "Datenschutz" })).toHaveAttribute(
    "href",
    "/legal/datenschutz/",
  );

  const imprintField = page.locator("#id_imprint_text");
  const imprintPreview = page.locator('[data-legal-preview="imprint"]');
  const privacyField = page.locator("#id_privacy_text");
  await page.getByRole("button", { name: "Impressum-Beispiel übernehmen" }).click();
  await expect(imprintField).toHaveValue(/\[Vor- und Nachname des Anbieters\]/);
  await expect(imprintPreview).toContainText("Angaben gemäß § 5 DDG");
  await page.getByRole("button", { name: "Datenschutz-Beispiel übernehmen" }).click();
  await expect(privacyField).toHaveValue(/\[Vor- und Nachname des Verantwortlichen\]/);
  await expect(privacyField).toHaveValue(/Art. 6 Abs. 1 lit. b DSGVO/);
  await expect(page.locator('[data-legal-preview="privacy"]')).toContainText("Browser-Speicher und installierbare Web-App");
  await page.screenshot({ path: testInfo.outputPath("legal-editor-desktop.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: testInfo.outputPath("legal-editor-mobile.png"), fullPage: true });
  await page.setViewportSize({ width: 1280, height: 900 });

  await imprintField.fill("Beispielzeile\n<script>window.injected = true</script>");
  await expect(imprintPreview).toHaveText("Beispielzeile\n<script>window.injected = true</script>");
  await expect(imprintPreview.locator("script")).toHaveCount(0);
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Impressum-Beispiel übernehmen" }).click();
  await expect(imprintField).toHaveValue(/\[Vor- und Nachname des Anbieters\]/);
  await expect(imprintPreview).toContainText("[Anschrift: Straße und Hausnummer]");
  await imprintField.fill("Testinhalt\n<script>alert('sicher')</script>");
  await page.getByRole("button", { name: "Rechtstexte speichern und veröffentlichen" }).click();
  await expect(page.getByText("Impressum und Datenschutzhinweise wurden gespeichert.")).toBeVisible();
  await expect(page.getByText(/Zuletzt geändert:/)).toBeVisible();

  await page.goto("/legal/impressum/");
  const legalText = page.locator(".legal-page-text");
  await expect(legalText).toHaveText("Testinhalt\n<script>alert('sicher')</script>");
  await expect(legalText.locator("script")).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/legal/datenschutz/");
  await expect(page.locator(".legal-page-text")).toContainText("Fliegerlager-App");
  await page.screenshot({ path: testInfo.outputPath("legal-page-mobile.png"), fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/settings/legal/");
  const globalMenu = page.locator(".admin-global-menu");
  if (!(await globalMenu.evaluate((details) => details.open))) {
    await globalMenu.locator(":scope > summary").click();
  }
  const legalMenu = globalMenu.locator(".admin-legal-menu");
  if (!(await legalMenu.evaluate((details) => details.open))) {
    await legalMenu.locator(":scope > summary").click();
  }
  await expect(globalMenu.getByRole("link", { name: "Impressum", exact: true })).toBeVisible();
  await expect(globalMenu.getByRole("link", { name: "Datenschutz", exact: true })).toBeVisible();
  const layout = await page.evaluate(() => ({
    viewportWidth: innerWidth,
    documentWidth: document.documentElement.scrollWidth,
    footerWidth: document.querySelector(".site-footer").scrollWidth,
  }));
  expect(layout.documentWidth - layout.viewportWidth).toBeLessThanOrEqual(1);
  expect(layout.footerWidth).toBeLessThanOrEqual(layout.viewportWidth);
  expect(pageErrors).toEqual([]);
});

async function expectAlignedKioskSwitches(menu) {
  const switches = menu.getByRole("switch");
  await expect(switches).toHaveCount(2);
  const rows = await switches.evaluateAll(buttons => buttons.map(button => {
    const row = button.getBoundingClientRect();
    const track = button.querySelector(".appearance-switch__track").getBoundingClientRect();
    const state = button.querySelector(".appearance-switch__state").getBoundingClientRect();
    return { top: row.top, bottom: row.bottom, height: row.height, right: row.right,
      state: state.left, track: track.left, end: track.right };
  }));
  expect(rows[0].bottom).toBeLessThanOrEqual(rows[1].top);
  expect(rows[0].state).toBe(rows[1].state);
  expect(rows[0].track).toBe(rows[1].track);
  for (const row of rows) {
    expect(row.height).toBeGreaterThanOrEqual(44);
    expect(row.state).toBeLessThan(row.track);
    expect(row.end).toBeLessThanOrEqual(row.right);
  }
}

test("private and central kiosk menus link to the same protected legal pages", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await setupFirstAdmin(page);
  await page.goto("/settings/legal/");
  await page.locator("#id_imprint_text").fill("Gemeinsamer globaler Rechtstext");
  await page.locator("#id_privacy_text").fill("Gemeinsame Datenschutzhinweise");
  await page.getByRole("button", { name: "Rechtstexte speichern und veröffentlichen" }).click();
  await createCampAndParticipant(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Rechtliches Testkonto" });
  await page.getByLabel("PIN:", { exact: true }).fill("246813");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/kiosk\/$/);
  await expect(page.locator(".site-footer")).toContainText("Built with love by Jan Sellerbeck 🦫");
  await expect(page.locator(".site-footer").getByRole("link", { name: "Impressum" })).toHaveAttribute(
    "href",
    "/kiosk/legal/impressum/",
  );

  const openKioskMenu = page.getByRole("button", { name: /Weitere Bereiche öffnen/ }).or(
    page.locator(".kiosk-mobile-bottom-nav").getByRole("link", { name: "Mehr" }),
  );
  const menu = page.locator("dialog#kiosk-menu-dialog");
  for (const viewport of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    await page.goto("/kiosk/");
    await openKioskMenu.click();
    await expectAlignedKioskSwitches(menu);
    await expect(menu.getByRole("link", { name: "Impressum", exact: true })).toBeVisible();
    await expect(menu.getByRole("link", { name: "Datenschutz", exact: true })).toBeVisible();
    await menu.getByRole("link", { name: "Impressum", exact: true }).click();
    await expect(page).toHaveURL(/\/kiosk\/legal\/impressum\/$/);
    await expect(page.locator(".legal-page-text")).toHaveText("Gemeinsamer globaler Rechtstext");
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/kiosk/");
  await expect(page.locator(".kiosk-mobile-bottom-nav")).toBeVisible();
  const activeKioskLink = page.locator('.kiosk-mobile-bottom-nav [aria-current="page"]');
  await expect(activeKioskLink).toHaveAccessibleName("Kiosk");
  expect(await activeKioskLink.evaluate((link) => getComputedStyle(link).backgroundColor))
    .not.toBe("rgba(0, 0, 0, 0)");
  await expect(page.locator(".kiosk-site-footer")).toBeHidden();
  await openKioskMenu.click();
  await menu.getByRole("link", { name: /Mein Profil/ }).click();
  await expect(page.locator(".kiosk-profile-form")).toBeVisible();
  await expect(page.locator(".kiosk-site-footer")).toBeHidden();
  await expect(page.getByRole("button", { name: "Abmelden", exact: true })).toHaveCount(1);
  await expect(page.locator(".kiosk-live-header").getByRole("button", { name: "Abmelden" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Installieren" })).toHaveCount(0);
  await expect(page.locator(".appearance-popover > summary")).toBeHidden();
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await openKioskMenu.click();
  await expect(menu).toBeVisible();
  for (const name of ["Impressum", "Datenschutz"]) {
    const link = menu.getByRole("link", { name, exact: true });
    await link.scrollIntoViewIfNeeded();
    await expect(link).toHaveAttribute("href", `/kiosk/legal/${name.toLowerCase()}/`);
    await link.click({ trial: true });
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
  await menu.getByRole("link", { name: "Datenschutz", exact: true }).click();
  await expect(page).toHaveURL(/\/kiosk\/legal\/datenschutz\/$/);

  await page.setViewportSize({ width: 1280, height: 900 });
  await openKiosk(page, "/central/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Rechtliches Testkonto" });
  await page.getByLabel("PIN:", { exact: true }).fill("246813");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/central\/kiosk\/$/);
  await page.setViewportSize({ width: 768, height: 844 });
  await expect(page.getByRole("button", { name: "Abmelden", exact: true })).toBeVisible();
  await page.locator(".kiosk-page").evaluate((content) => { content.style.minHeight = "1600px"; });
  await page.evaluate(() => window.scrollTo(0, 360));
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(300);
  await expect.poll(() => page.locator(".kiosk-topbar").evaluate((header) => ({
    top: Math.round(header.getBoundingClientRect().top),
    position: getComputedStyle(header).position,
    bodyOverflowX: getComputedStyle(document.body).overflowX,
  }))).toEqual({ top: 0, position: "sticky", bodyOverflowX: "clip" });
  await expect(page.locator(".kiosk-mobile-bottom-nav")).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("central-navigation-tablet.png") });
  await page.getByRole("button", { name: "Weitere Bereiche öffnen" }).click();
  await page.locator("#kiosk-menu-dialog").getByRole("link", { name: /^Hilfe/ }).click();
  const helpBack = page.getByRole("link", { name: "Zurück zum Kiosk" });
  await expect(helpBack).toHaveAttribute("href", "/central/kiosk/");
  await expect(page.getByRole("button", { name: "Abmelden" })).toHaveCount(1);
  await helpBack.click();
  await expect(page).toHaveURL(/\/central\/kiosk\/$/);
  await page.getByRole("button", { name: "Weitere Bereiche öffnen" }).click();
  const centralMenu = page.locator("dialog#kiosk-menu-dialog");
  await expectAlignedKioskSwitches(centralMenu);
  await expect(centralMenu.getByRole("link", { name: "Impressum", exact: true })).toHaveAttribute(
    "href",
    "/central/kiosk/legal/impressum/",
  );
  await expect(centralMenu.getByRole("link", { name: "Datenschutz", exact: true })).toHaveAttribute(
    "href",
    "/central/kiosk/legal/datenschutz/",
  );
  await centralMenu.getByRole("link", { name: "Datenschutz", exact: true }).click();
  await expect(page.locator(".legal-page-text")).toHaveText("Gemeinsame Datenschutzhinweise");
  await expect(page.locator(".site-footer").getByRole("link", { name: "Datenschutz" })).toHaveAttribute(
    "href",
    "/central/kiosk/legal/datenschutz/",
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator(".site-footer").getByRole("link", { name: "Datenschutz" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
});

test("global settings sidebar keeps the selected section on desktop and mobile", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await setupFirstAdmin(page);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/settings/legal/");

  const settings = page.locator("#admin-sidebar-items");
  await expect(page.getByRole("navigation", { name: "Verwaltung" })).toBeVisible();
  const legal = settings.getByRole("link", { name: "Rechtliches verwalten" });
  const email = settings.getByRole("link", { name: "E-Mail", exact: true });
  const users = settings.getByRole("link", { name: "Nutzer", exact: true });
  await expect(legal).toBeVisible();
  await expect(legal).toHaveAttribute("aria-current", "page");
  await page.screenshot({ path: testInfo.outputPath("settings-navigation-desktop.png") });

  await email.click();
  await expect(email).toHaveAttribute("aria-current", "page");
  await users.click();
  await page.locator(".admin-topbar .admin-global-menu > summary").click();
  await expect(users).toHaveAttribute("aria-current", "page");

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(settings).toBeHidden();
  await page.locator(".admin-global-menu > summary").press("Enter");
  await expect(settings).toBeVisible();
  await openCampNavigation(page);
  await expect(legal).toBeVisible();
  await legal.press("Enter");
  await expect(page.getByRole("heading", { name: "Globale Rechtstexte" })).toBeVisible();
  await page.locator(".admin-global-menu > summary").press("Enter");
  await expect(legal).toHaveAttribute("aria-current", "page");
  await page.screenshot({ path: testInfo.outputPath("settings-navigation-mobile.png") });
});
