const { expect, test } = require("./fixtures");
const { openKiosk } = require("./kioskAccess");

test.use({ serviceWorkers: "block" });
test.describe.configure({ mode: "serial" });

test("Skip-Link is keyboard accessible and focuses main content", { tag: "@cross-browser" }, async ({ page }) => {
  await openKiosk(page, "/kiosk/login/");
  const skipLink = page.locator(".skip-link");
  await skipLink.focus();
  await expect(skipLink).toBeFocused();
  await expect(skipLink).toBeVisible();

  await page.keyboard.press("Enter");
  const mainContent = page.locator("#main-content");
  await expect(mainContent).toBeFocused();
});

test("Kiosk self-registration wizard manages step focus and announcements", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await openKiosk(page, "/kiosk/login/");
  const registerButton = page.getByRole("button", { name: "Selbst registrieren", exact: true });
  await expect(registerButton).toBeVisible();
  await registerButton.click();

  const dialog = page.locator("#self-registration-dialog");
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("heading", { name: "Selbstregistrierung" })).toBeVisible();
  await expect(dialog.locator(".wizard-step__title").first()).toHaveCSS("text-align", "start");
  await expect(dialog.locator(".button-step-next")).toHaveCSS("min-height", "48px");
  const stepIndicator = dialog.locator(".wizard-progress__num").first();
  await expect(stepIndicator).toHaveCSS("transition-property", "background-color, border-color, color");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(stepIndicator).toHaveCSS("transition-duration", "0s");

  await expect.poll(() => dialog.evaluate((element) => ({
    isModal: element.matches(":modal"),
    containsFocus: element.contains(document.activeElement),
  }))).toEqual({ isModal: true, containsFocus: true });

  const firstName = page.locator("#id_enrollment_first_name");
  const lastName = page.locator("#id_enrollment_last_name");
  await firstName.fill("Max");
  await lastName.fill("Mustermann");
  await expect(firstName).toHaveValue("Max");
  await expect(lastName).toHaveValue("Mustermann");

  const nextButton = dialog.locator(".button-step-next");
  await nextButton.click();

  const step2Title = dialog.getByRole("heading", { name: "Anreise & Abreise" });
  await expect(step2Title).toBeFocused();

  const announcer = dialog.locator("#wizard-step-announcer");
  await expect(announcer).toHaveText(/Schritt 2 von 4/);
  await page.screenshot({ path: testInfo.outputPath("kiosk-wizard-desktop.png") });

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(dialog).toHaveCSS("width", "390px");
  await expect(dialog.locator(".wizard-footer")).toHaveCSS("position", "sticky");
  const prevButton = dialog.locator(".button-step-prev");
  await prevButton.click();

  const step1Title = dialog.getByRole("heading", { name: "Persönliche Angaben" });
  await expect(step1Title).toBeFocused();
  await expect(announcer).toHaveText(/Schritt 1 von 4/);
  await page.screenshot({ path: testInfo.outputPath("kiosk-wizard-mobile.png") });
});

test("Kiosk dialog sets initial focus and restores focus to trigger on close", { tag: "@cross-browser" }, async ({ page }) => {
  await openKiosk(page, "/kiosk/login/");
  const registerButton = page.getByRole("button", { name: "Selbst registrieren", exact: true });
  await expect(registerButton).toBeVisible();
  await registerButton.focus();
  await expect(registerButton).toBeFocused();

  await registerButton.click();
  const dialog = page.locator("#self-registration-dialog");
  await expect(dialog).toBeVisible();

  const isInitialFocusInside = await page.evaluate(() => {
    const dialog = document.getElementById("self-registration-dialog");
    return dialog && dialog.contains(document.activeElement);
  });
  expect(isInitialFocusInside).toBe(true);

  const cancelButton = dialog.getByRole("button", { name: "Abbrechen" });
  await cancelButton.click();
  await expect(dialog).not.toBeVisible();
  await expect(registerButton).toBeFocused();
});
