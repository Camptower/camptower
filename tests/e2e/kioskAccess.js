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
  const control = page.getByRole("switch", { name });
  if (!(await control.isVisible())) {
    const popover = page.locator(".appearance-popover");
    if (await popover.count()) {
      await popover.locator(":scope > summary").click();
    } else {
      const settings = page.locator(".admin-global-menu");
      if (await settings.count() && !(await settings.evaluate(menu => menu.open))) {
        await settings.locator(":scope > summary").click();
      }
    }
  }
  await expect(control).toBeVisible();
  return control;
}

async function configureCampKioskAccess(page) {
  await openCampGroup(page, "settings");
  await page.getByRole("link", { name: "Lager-PIN verwalten" }).click();
  await expect(page.getByRole("heading", { name: "Lager-PIN verwalten" })).toBeVisible();
  await page.getByLabel("Neue Lager-PIN").fill(KIOSK_ACCESS_PIN);
  await page.getByLabel("Lager-PIN wiederholen").fill(KIOSK_ACCESS_PIN);
  await page.getByRole("button", { name: /Lager-PIN (einrichten|ändern)/ }).click();
  await expect(page.getByText("Lager-PIN gespeichert. Alle bisherigen Lagerzugänge wurden widerrufen.")).toBeVisible();
  await page.getByRole("link", { name: "Zurück zur Übersicht" }).click();
  await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
}

async function openKiosk(page, path = "/kiosk/login/") {
  await page.goto(path);
  if (page.url().includes("/access/")) {
    await expect(page.getByRole("heading", { name: "Lager-PIN eingeben" })).toBeVisible();
    await page.getByLabel("Lager-PIN").fill(KIOSK_ACCESS_PIN);
    await page.getByRole("button", { name: "Weiter" }).click();
  }
  await expect(page).not.toHaveURL(/\/access\//);
}

module.exports = {
  KIOSK_ACCESS_PIN,
  configureCampKioskAccess,
  openCampNavigation,
  openKiosk,
  openCampGroup,
  openAppearanceSwitch,
};
