const { expect } = require("@playwright/test");

const KIOSK_ACCESS_PIN = "864208";

async function openCampNavigation(page) {
  const global = page.locator("html[data-admin-mobile-menu] .admin-global-menu");
  if (await global.count()) {
    if (!(await global.evaluate(menu => menu.open))) {
      await global.locator(":scope > summary").click();
    }
    await expect(global).toHaveAttribute("open", "");
    return;
  }
  const navigation = page.locator(".camp-task-nav");
  if (await navigation.count() && !(await navigation.evaluate(menu => menu.open))) {
    await navigation.locator(":scope > summary").click();
  }
}

async function openCampGroup(page, name) {
  const group = page.locator(`#admin-sidebar-items details[data-camp-nav-group="${name}"]`);
  if (!await group.count()) return;
  await openCampNavigation(page);
  if (!(await group.evaluate(element => element.open))) {
    await group.locator(":scope > summary").click();
  }
}

async function openAppearanceSwitch(page, name) {
  const control = page.getByRole("switch", { name, exact: true, includeHidden: true });
  await expect(control).toBeAttached();
  if (!(await control.isVisible())) {
    const disclosure = control.locator("xpath=ancestor::details[1]");
    const trigger = disclosure.locator(":scope > summary");
    await expect(trigger).toBeVisible();
    if (!(await disclosure.evaluate(element => element.open))) {
      await trigger.click();
    }
    await expect(disclosure).toHaveAttribute("open", "");
  }
  await expect(control).toBeVisible();
  return control;
}

async function openCampKioskAccessSettings(page) {
  const navigation = page.getByRole("navigation", { name: "Lageraufgaben", exact: true, includeHidden: true });
  const settings = navigation.locator('details[data-camp-nav-group="settings"]');
  await expect(settings).toBeAttached();
  await openCampGroup(page, "settings");
  await expect(settings).toHaveAttribute("open", "");
  const link = settings.getByRole("link", { name: "Lager-PIN verwalten", exact: true });
  await expect(link).toBeVisible();
  await link.click();
  await expect(page.getByRole("heading", { name: "Lager-PIN verwalten", exact: true })).toBeVisible();
}

async function configureCampKioskAccess(page) {
  await openCampKioskAccessSettings(page);
  await page.getByLabel("Neue Lager-PIN").fill(KIOSK_ACCESS_PIN);
  await page.getByLabel("Lager-PIN wiederholen").fill(KIOSK_ACCESS_PIN);
  await page.getByRole("button", { name: /Lager-PIN (einrichten|ändern)/ }).click();
  await expect(page.getByText("Lager-PIN gespeichert. Alle bisherigen Lagerzugänge wurden widerrufen.")).toBeVisible();
  await page.getByRole("link", { name: "Zurück zur Übersicht" }).click();
  await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
}

async function openKiosk(page, path = "/kiosk/login/", accessPin = KIOSK_ACCESS_PIN) {
  await page.goto(path);
  if (page.url().includes("/access/")) {
    await expect(page.getByRole("heading", { name: "Lager-PIN eingeben" })).toBeVisible();
    await page.getByLabel("Lager-PIN").fill(accessPin);
    await page.getByRole("button", { name: "Weiter" }).click();
  }
  await expect(page).not.toHaveURL(/\/access\//);
}

module.exports = {
  KIOSK_ACCESS_PIN,
  configureCampKioskAccess,
  openCampKioskAccessSettings,
  openCampNavigation,
  openKiosk,
  openCampGroup,
  openAppearanceSwitch,
};
