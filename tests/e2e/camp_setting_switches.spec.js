const { expect, test, openAdmin } = require("./fixtures");
const { openCampGroup } = require("./kioskAccess");

const settingsUrl = /\/camps\/\d+\/edit\/$/;
const quickSettingsUrl = /\/camps\/\d+\/settings\/features\/[^/]+\/$/;
const activeSetting = { key: "is_active", name: "Aktiv", on: /bisher aktive Lager/ };
const settingsList = [
  { key: "show_kiosk_invoices", name: "Rechnungen im Kiosk anzeigen", on: /Lagerabrechnungen im Kiosk freigeben/ },
  { key: "consent", name: "Lagerregeln und Unterlagen", on: /Pflicht-Erklärungen/, off: /keine Freigabe/ },
  { key: "profile", name: "Profil bearbeiten", on: /Profil im Kiosk bearbeiten/ },
  { key: "family", name: "Familienmitglieder verwalten", on: /Familienmitglieder im Kiosk/ },
  { key: "partners", name: "Partnerfunktionen", on: /Partnerfunktionen im Kiosk/, off: /Benachrichtigungen/ },
  { key: "meals", name: "Essen buchen", off: /Benachrichtigungen/ },
  { key: "drinks", name: "Getränke buchen" },
  { key: "attendance", name: "Anwesenheit melden" },
  { key: "shifts", name: "Dienste verwalten", off: /Benachrichtigungen/ },
  { key: "donations", name: "Spenden buchen" },
  { key: "expenses", name: "Auslagen einreichen", off: /Benachrichtigungen/ },
  { key: "self_registration", name: "Selbstregistrierung", on: /Selbstregistrierung/ },
  { key: "kjfp", name: "KJFP-Export" },
  { key: "notifications", name: "Optionale Benachrichtigungen", off: /Lagerbenachrichtigungen/ },
];
// These tests mock POST responses; blocking the app service worker keeps those requests observable.
test.use({ serviceWorkers: "block" });

async function openCampSettings(page, campName) {
  await page.goto("/camps/");
  await page.getByRole("link", { name: campName, exact: true }).click();
  await openCampGroup(page, "camp");
  await page.getByRole("link", { name: "Lagerdaten & Einstellungen", exact: true }).click();
  await expect(page).toHaveURL(settingsUrl);
  await expect(page.getByRole("heading", { name: "Lagerdaten & Einstellungen" })).toBeVisible();
}

function campSettings(page) {
  return page.locator(".camp-settings");
}

function campSwitch(page, name) {
  return campSettings(page).getByRole("switch", { name, exact: true });
}

function sharedStatus(page) {
  return campSettings(page).locator("[data-camp-switch-status]");
}

function switchEndpoint(setting) {
  return new RegExp(`/camps/\\d+/settings/features/${setting.key}/$`);
}

function nextState(checked) {
  return checked === "true" ? "false" : "true";
}

async function expectConsentNavigation(page, enabled) {
  const sidebar = page.locator("#admin-sidebar-items");
  const submissions = sidebar.locator('a[href$="/consent/submissions/"]');
  const guardians = sidebar.locator('a[href$="/consent/guardians/"]');
  await expect(submissions).toHaveCount(enabled ? 1 : 0);
  await expect(guardians).toHaveCount(enabled ? 1 : 0);
  if (enabled) {
    await expect(submissions).toContainText("Einreichungen kontrollieren");
    await expect(guardians).toContainText("Elternkontakte zuordnen");
  }
  const bottomNav = page.locator(".admin-bottom-nav");
  const bottomLink = bottomNav.locator("[data-admin-bottom-third-link]");
  await expect(bottomLink).toHaveCount(1);
  await expect(bottomLink).toContainText(enabled ? "Unterlagen" : "Downloads");
}

async function pressSwitch(page, setting, key, confirmedState, accept = true) {
  const control = campSwitch(page, setting.name);
  const dialog = page.locator("#camp-switch-confirm-dialog");
  await expect(control).toHaveAttribute("data-switch-label", setting.name);
  await control.press(key);
  const confirmation = confirmedState === "true" ? setting.off : setting.on;
  if (confirmation) {
    await expect(dialog).toBeVisible();
    await expect(dialog.locator("[data-switch-confirmation-copy]")).toContainText(confirmation);
    await dialog.getByRole("button", { name: accept ? "Bestätigen" : "Abbrechen", exact: true }).press("Enter");
    await expect(dialog).toBeHidden();
  } else {
    await expect(dialog).toBeHidden();
  }
}

async function expectSwitchState(control, checked) {
  await expect(control).toHaveAttribute("aria-checked", checked);
  await expect(control.locator("[data-camp-switch-state]")).toHaveText(checked === "true" ? "An" : "Aus");
}

async function checkDelayedSave(page, setting, confirmed) {
  const control = campSwitch(page, setting.name);
  const status = sharedStatus(page);
  const endpoint = switchEndpoint(setting);
  let requests = 0;
  let allowSave;
  const delayed = new Promise((resolve) => { allowSave = resolve; });
  await page.route(endpoint, async (route) => {
    requests += 1;
    await delayed;
    await route.continue();
  });

  try {
    await pressSwitch(page, setting, "Enter", confirmed);
    await expect.poll(() => requests).toBe(1);
    await expect(control).toHaveAttribute("aria-disabled", "true");
    await expectSwitchState(control, confirmed);
    await expect(status).not.toContainText(/^Gespeichert\./);
    await control.focus();
    await page.keyboard.press("Enter");
    expect(requests).toBe(1);
  } finally {
    allowSave();
  }

  await expectSwitchState(control, nextState(confirmed));
  await expect(control).not.toHaveAttribute("aria-disabled", "true");
  await expect(control).toBeFocused();
  await expect(status).toContainText(`Gespeichert. ${setting.name}`);
  expect(requests).toBe(1);
  await page.unroute(endpoint);
}

async function checkFailedSave(page, setting, confirmed) {
  const control = campSwitch(page, setting.name);
  const endpoint = switchEndpoint(setting);
  const errorText = "Synthetischer Speicherfehler";
  let requests = 0;
  await page.route(endpoint, async (route) => {
    requests += 1;
    await route.fulfill({ status: 500, json: { error: errorText } });
  });
  await pressSwitch(page, setting, "Space", confirmed);
  await expect(sharedStatus(page)).toContainText(errorText);
  expect(requests).toBe(1);
  await expectSwitchState(control, confirmed);
  await expect(control).toBeDisabled();
  const check = sharedStatus(page).getByRole("link", { name: "Stand prüfen" });
  await expect(check).toBeFocused();
  await page.unroute(endpoint);
  await check.click();
  await expect(control).toBeEnabled();
  await expectSwitchState(control, confirmed);
}

const viewports = [{ width: 1280, height: 900 }, { width: 390, height: 844 }];
for (const viewport of viewports) {
  test(`Preorder switches confirm only persisted changes at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await openAdmin(page);
    await openCampSettings(page, "E2E-Lagerzugang");
    await openCampGroup(page, "camp");
    await page.locator("#admin-sidebar-items").getByRole("link", { name: "Vorbestellungen" }).click();
    await expect(campSettings(page).getByRole("button", { name: "Speichern" })).toHaveCount(0);
    for (const setting of [
      { key: "allow_breakfast_prebooking_before_camp", name: "Frühstück vor Lagerbeginn freigeben" },
      { key: "allow_dinner_prebooking_before_camp", name: "Abendessen vor Lagerbeginn freigeben" },
    ]) {
      const control = campSwitch(page, setting.name);
      const initial = await control.getAttribute("aria-checked");
      await checkDelayedSave(page, setting, initial);
      await checkFailedSave(page, setting, nextState(initial));
      await page.reload();
      await expectSwitchState(control, nextState(initial));
      await pressSwitch(page, setting, "Enter", nextState(initial));
      await expectSwitchState(control, initial);
    }
  });
}

for (const viewport of viewports) {
  test(`Camp switches save independently at ${viewport.width}px`, async ({ page }) => {
    test.slow();
    await page.setViewportSize(viewport);
    await openAdmin(page);
    await openCampSettings(page, "E2E-Lagerzugang");

    for (const editable of [settingsList.slice(0, 1), settingsList.slice(1)]) {
      const basic = editable[0].key === "show_kiosk_invoices";
      if (!basic) {
        await openCampGroup(page, "camp");
        await page.locator("#admin-sidebar-items").getByRole("link", { name: "Nutzerfunktionen" }).click();
        await expect(page.getByRole("heading", { name: "Nutzerfunktionen" })).toBeVisible();
      }
      const visible = basic ? [activeSetting, ...editable] : editable;
      const settings = campSettings(page);
      const status = sharedStatus(page);
      await expect(settings.getByRole("switch")).toHaveCount(visible.length);
      for (const { name } of visible) {
        const control = campSwitch(page, name);
        await expect(control).toBeVisible();
        await expect(control).toHaveAttribute("aria-checked", /^(true|false)$/);
      }
      await expect(status).toHaveCount(1);
      await expect(status).toHaveAttribute("role", "status");
      expect(await status.evaluate((node) => !node.closest("[data-camp-switch-row]"))).toBe(true);

      const originalStates = new Map();
      for (const setting of editable) {
        await test.step(setting.name, async () => {
          const confirmed = await campSwitch(page, setting.name).getAttribute("aria-checked");
          originalStates.set(setting.key, confirmed);
          await checkDelayedSave(page, setting, confirmed);
          if (setting.key === "consent") {
            await expectConsentNavigation(page, nextState(confirmed) === "true");
          }
          await checkFailedSave(page, setting, nextState(confirmed));
          if (setting.key === "consent") {
            await expectConsentNavigation(page, nextState(confirmed) === "true");
          }
        });
      }

      await page.reload();
      for (const setting of editable) {
        await expectSwitchState(campSwitch(page, setting.name), nextState(originalStates.get(setting.key)));
        if (setting.key === "consent") {
          await expectConsentNavigation(page, nextState(originalStates.get(setting.key)) === "true");
        }
      }
      for (const setting of editable) {
        const confirmed = originalStates.get(setting.key);
        await pressSwitch(page, setting, "Enter", nextState(confirmed));
        await expectSwitchState(campSwitch(page, setting.name), confirmed);
        if (setting.key === "consent") await expectConsentNavigation(page, confirmed === "true");
      }
    }
  });
}

for (const viewport of viewports) {
  test(`Switching active camps requires confirmation and keeps one active at ${viewport.width}px`, async ({ page }) => {
    test.slow();
    await page.setViewportSize(viewport);
    await openAdmin(page);
    const secondCamp = `Synthetisches Schalterlager ${Date.now()}`;
    await page.getByRole("link", { name: "Lager anlegen", exact: true }).click();
    await page.locator("#id_name").fill(secondCamp);
    await page.locator("#id_year").fill(String(new Date().getFullYear()));
    await page.locator("#id_is_active").uncheck();
    await page.getByRole("button", { name: "Speichern", exact: true }).click();
    await expect(page).toHaveURL(/\/camps\/\d+\/$/);
    await openCampGroup(page, "camp");
    await page.getByRole("link", { name: "Lagerdaten & Einstellungen", exact: true }).click();
    await expect(page).toHaveURL(settingsUrl);
    const secondSettingsUrl = page.url();
    const active = campSwitch(page, "Aktiv");
    await expect(active).toHaveAttribute("aria-checked", "false");

    const requests = [];
    page.on("request", (request) => {
      if (request.method() === "POST" && quickSettingsUrl.test(new URL(request.url()).pathname)) {
        requests.push(request);
      }
    });
    await pressSwitch(page, activeSetting, "Enter", "false", false);
    await expectSwitchState(active, "false");
    await expect(active).toBeFocused();
    expect(requests).toHaveLength(0);

    await checkFailedSave(page, activeSetting, "false");
    await checkDelayedSave(page, activeSetting, "false");
    expect(requests).toHaveLength(2);

    const deactivating = page.waitForResponse((response) =>
      response.url().endsWith("/settings/features/is_active/") && response.request().method() === "POST"
    );
    await active.press("Enter");
    expect((await deactivating).status()).toBe(400);
    await expect(sharedStatus(page)).toContainText("Aktiviere stattdessen ein anderes Lager.");
    await expect(active).toHaveAttribute("aria-checked", "true");

    await page.reload();
    await expect(active).toHaveAttribute("aria-checked", "true");
    await openCampSettings(page, "E2E-Lagerzugang");
    await expect(active).toHaveAttribute("aria-checked", "false");
    await pressSwitch(page, activeSetting, "Enter", "false");
    await expect(active).toHaveAttribute("aria-checked", "true");
    await page.goto(secondSettingsUrl);
    await expect(active).toHaveAttribute("aria-checked", "false");
  });
}

test("Lost consent switch response requires a fresh read before another change", async ({ page }) => {
  await openAdmin(page);
  await openCampSettings(page, "E2E-Lagerzugang");
  await openCampGroup(page, "camp");
  await page.locator("#admin-sidebar-items").getByRole("link", { name: "Nutzerfunktionen" }).click();
  const consent = settingsList.find(setting => setting.key === "consent");
  const control = campSwitch(page, consent.name);
  const initial = await control.getAttribute("aria-checked");
  await page.route(switchEndpoint(consent), async route => {
    expect((await route.fetch()).ok()).toBeTruthy();
    await route.abort();
  }, { times: 1 });
  await pressSwitch(page, consent, "Enter", initial);
  await expect(sharedStatus(page)).toContainText("Änderung nicht bestätigt");
  await expect(control).toBeDisabled();
  await expect(campSwitch(page, "Essen buchen")).toBeDisabled();
  await sharedStatus(page).getByRole("link", { name: "Stand prüfen" }).click();
  await expectSwitchState(control, nextState(initial));
  await expectConsentNavigation(page, nextState(initial) === "true");
  await pressSwitch(page, consent, "Enter", nextState(initial));
  await expectSwitchState(control, initial);
});
