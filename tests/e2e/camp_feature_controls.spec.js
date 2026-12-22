const { fillSetupToken, expect, test } = require("./fixtures");
const { configureCampKioskAccess, openKiosk } = require("./kioskAccess");

async function setupAdmin(page) {
  await page.goto("/setup/");
  if (page.url().includes("/login/")) {
    await page.locator("#id_username").fill("admin@example.test");
    await page.locator("#id_password").fill("strong-test-pass-123");
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  } else {
    await page.locator("#id_username").fill("admin@example.test");
    await page.locator("#id_email").fill("admin@example.test");
    await page.locator("#id_password1").fill("strong-test-pass-123");
    await page.locator("#id_password2").fill("strong-test-pass-123");
    await fillSetupToken(page);
    await page.getByRole("button", { name: "Admin anlegen" }).click();
  }
}

async function createParticipant(page, campId) {
  await page.goto(`/camps/${campId}/`);
  await page.locator('[data-kpi="people"]').click();
  await page.getByRole("link", { name: "Teilnehmer anlegen" }).click();
  await page.getByLabel("Vorname").fill("Ada");
  await page.getByLabel("Nachname").fill("Schaltertest");
  await page.getByRole("button", { name: "Speichern" }).click();
  await page.locator(".participant-more-actions > summary").click();
  await page.getByRole("link", { name: "PIN setzen", exact: true }).click();
  const pinDialog = page.getByRole("dialog", { name: "PIN setzen" });
  await pinDialog.getByLabel("Neue PIN").fill("123456");
  await pinDialog.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Teilnehmer-PIN wurde gesetzt.")).toBeVisible();
}

async function checkFeatureMode({ page, browser, baseURL }, mode) {
  await setupAdmin(page);
  // Both entry points redirect here. A second navigation can cancel the login POST in WebKit.
  await expect(page).toHaveURL(/\/camps\/?$/);
  await page.getByRole("link", { name: "Lager anlegen" }).click();
  const today = new Date();
  const start = new Date(today);
  start.setDate(start.getDate() - 2);
  const end = new Date(today);
  end.setDate(end.getDate() + 4);
  const dateValue = (value) => `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, "0")}-${String(value.getDate()).padStart(2, "0")}`;
  await page.getByLabel(/^Name:?$/).fill(`Funktionsschalter ${Date.now()}`);
  await page.getByLabel(/^Jahr:?$/).fill(String(today.getFullYear()));
  await page.getByLabel(/^Beginn:?$/).fill(dateValue(start));
  await page.getByLabel(/^Ende:?$/).fill(dateValue(end));
  await page.getByLabel(/^Aktiv:?$/).check();
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/\d+\/$/);
  const match = page.url().match(/\/camps\/(\d+)\//);
  expect(match).not.toBeNull();
  const campId = match[1];
  await configureCampKioskAccess(page);
  await createParticipant(page, campId);
  const editUrl = `/camps/${campId}/features/`;

  await page.goto(editUrl);
  await expect(page.getByRole("heading", { name: "Nutzerfunktionen" })).toBeVisible();
  await expect(page.getByText("Gilt für dieses Lager. Bestehende Buchungen bleiben erhalten.")).toBeVisible();
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ colorScheme: "light" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ colorScheme: "dark" });
  await page.emulateMedia({ colorScheme: "light" });
  const shifts = page.getByRole("switch", { name: "Dienste verwalten" });
  const family = page.getByRole("switch", { name: "Familienmitglieder verwalten" });
  const consent = page.getByRole("switch", { name: "Lagerregeln und Unterlagen" });
  await expect(shifts).toHaveAttribute("aria-checked", "true");
  await expect(family).toHaveAttribute("aria-checked", "true");
  await expect(consent).toHaveAttribute("aria-checked", "false");
  for (const viewport of [
    { width: 1440, height: 900 },
    { width: 390, height: 844 },
  ]) {
    await page.setViewportSize(viewport);
    const layout = await page.getByRole("region", { name: "Nutzerfunktionen" }).locator("[data-camp-switch-row]").evaluateAll((rows) =>
      rows.map((row) => {
        const control = row.querySelector('button[role="switch"]');
        const track = control.querySelector(".appearance-switch__track");
        const trackRect = track.getBoundingClientRect();
        const controlRect = control.getBoundingClientRect();
        return {
          rowHeight: row.getBoundingClientRect().height,
          trackHeight: trackRect.height,
          trackWidth: trackRect.width,
          trackRight: row.getBoundingClientRect().right - trackRect.right,
          targetHeight: controlRect.height,
          targetWidth: controlRect.width,
          hasAccessibleLabel: control.getAttribute("aria-label") === control.querySelector(".appearance-switch__label").textContent.trim(),
        };
      }),
    );
    expect(layout).toHaveLength(13);
    for (const { rowHeight, trackHeight, trackWidth, targetHeight, targetWidth, hasAccessibleLabel } of layout) {
      expect(rowHeight).toBeGreaterThanOrEqual(targetHeight);
      expect(trackHeight).toBe(20);
      expect(trackWidth).toBe(36);
      expect(targetHeight).toBeGreaterThanOrEqual(44);
      expect(targetWidth).toBeGreaterThanOrEqual(44);
      expect(hasAccessibleLabel).toBe(true);
    }
    expect(Math.max(...layout.map(({ trackRight }) => trackRight)) - Math.min(...layout.map(({ trackRight }) => trackRight))).toBeLessThanOrEqual(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(shifts).toHaveAttribute("type", "submit");
  await shifts.focus();
  await page.keyboard.press("Space");
  const confirmation = page.getByRole("dialog", { name: "Änderung bestätigen" });
  await expect(confirmation.getByText(/geplante optionale Benachrichtigungen/)).toBeVisible();
  await confirmation.getByRole("button", { name: "Bestätigen", exact: true }).click();
  await expect(shifts).toHaveAttribute("aria-checked", "false");
  await family.click();
  await expect(family).toHaveAttribute("aria-checked", "false");
  await page.goto(editUrl);
  await expect(shifts).toHaveAttribute("aria-checked", "false");
  await expect(family).toHaveAttribute("aria-checked", "false");
  await expect(consent).toHaveAttribute("aria-checked", "false");

  const kioskContext = await browser.newContext({ baseURL, viewport: { width: 1440, height: 900 } });
  try {
    const kiosk = await kioskContext.newPage();

      await openKiosk(kiosk, `${mode.prefix}/login/`);
      await kiosk.getByLabel("Teilnehmer").selectOption({ label: "Ada Schaltertest" });
      await kiosk.getByLabel("PIN:", { exact: true }).fill("123456");
      await kiosk.getByRole("button", { name: "Anmelden", exact: true }).click();
      await expect(kiosk).toHaveURL(new RegExp(`${mode.home.replaceAll("/", "\\/")}$`));

      for (const viewport of [
        { width: 1440, height: 900 },
        { width: 390, height: 844 },
      ]) {
        await kiosk.setViewportSize(viewport);
        await kiosk.goto(mode.home);
        await expect(kiosk.locator(`a[href="${mode.shifts}"]`)).toHaveCount(0);
        await expect(kiosk.locator("#family-management-dialog, #family-dialog")).toHaveCount(0);
        for (const dialogId of ["quick-cancel-dialog", "meal-retract-dialog", "summary-dialog", "checkin-dialog"]) {
          await expect(kiosk.locator(`#${dialogId}`)).toBeAttached();
        }
        expect(await kiosk.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
      }

      const denied = await kiosk.goto(mode.shifts);
      expect(denied.status()).toBe(403);
      await expect(kiosk.getByText("Diese Funktion ist für dieses Lager nicht freigegeben.")).toBeVisible();

    await page.goto(editUrl);
    const reenableShifts = page.getByRole("switch", { name: "Dienste verwalten" });
    await expect(reenableShifts).toHaveAttribute("aria-checked", "false");
    await reenableShifts.click();
    await expect(reenableShifts).toHaveAttribute("aria-checked", "true");

      await kiosk.goto(mode.home);
      await expect(kiosk).toHaveURL(new RegExp(`${mode.home.replaceAll("/", "\\/")}$`));
      for (const viewport of [
        { width: 1440, height: 900 },
        { width: 390, height: 844 },
      ]) {
        await kiosk.setViewportSize(viewport);
        await kiosk.goto(mode.home);
        await expect(kiosk).toHaveURL(new RegExp(`${mode.home.replaceAll("/", "\\/")}$`));
        await expect(kiosk.locator(`a[href="${mode.shifts}"]`).first()).toBeAttached();
      }
      const restored = await kiosk.goto(mode.shifts);
      expect(restored.status()).toBe(200);
  } finally {
    await kioskContext.close();
  }
}

test("private camp feature switch persists and gates private kiosk routes", async ({ page, browser, baseURL }) => {
  test.slow();
  const fixtures = { page, browser, baseURL };
  await checkFeatureMode(fixtures, { prefix: "/kiosk", home: "/kiosk/", shifts: "/kiosk/shifts/" });
});

test("central camp feature switch persists and gates central kiosk routes", async ({ page, browser, baseURL }) => {
  test.slow();
  const fixtures = { page, browser, baseURL };
  await checkFeatureMode(fixtures, {
    prefix: "/central/kiosk",
    home: "/central/kiosk/",
    shifts: "/central/kiosk/shifts/",
  });
});
