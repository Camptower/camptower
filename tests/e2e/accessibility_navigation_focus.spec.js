const { expect, test } = require("./fixtures");
const { openKiosk } = require("./kioskAccess");

test.use({ serviceWorkers: "block" });
test.describe.configure({ mode: "serial" });

test("Focused skip link stays readable in dark mode across surfaces", { tag: "@cross-browser" }, async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("fliegerlager-theme", "dark"));
  for (const path of ["/login/", "/guardian/access/code/", "/kiosk/access/", "/central/kiosk/access/"]) {
    await page.goto(path);
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    const link = page.locator(".skip-link");
    await link.focus();
    await expect(link).toBeFocused();
    const contrast = await link.evaluate((element) => {
      const luminance = (color) => color.match(/[\d.]+/g).slice(0, 3)
        .map((channel) => Number(channel) / 255)
        .map((value) => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4)
        .reduce((sum, value, i) => sum + value * [0.2126, 0.7152, 0.0722][i], 0);
      const style = getComputedStyle(element);
      const colors = [luminance(style.color), luminance(style.backgroundColor)];
      return (Math.max(...colors) + 0.05) / (Math.min(...colors) + 0.05);
    });
    expect(contrast, path).toBeGreaterThanOrEqual(4.5);
  }
});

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
  const current = dialog.locator('[aria-current="step"] .wizard-progress__label');
  await expect(current).toHaveText("Aufenthalt");
  await expect(current).toHaveCSS("text-decoration-line", "underline");
  const completed = dialog.locator(".wizard-progress__step.is-completed .wizard-progress__label");
  await expect(completed).toHaveText("Person");
  expect(await completed.evaluate(label => getComputedStyle(label, "::before").content)).toContain("✓");
  await page.screenshot({ path: testInfo.outputPath("kiosk-wizard-desktop.png") });

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(dialog).toHaveCSS("width", "390px");
  await expect(dialog.locator(".wizard-footer")).toHaveCSS("position", "sticky");
  const prevButton = dialog.locator(".button-step-prev");
  await prevButton.click();

  const step1Title = dialog.getByRole("heading", { name: "Persönliche Angaben" });
  await expect(step1Title).toBeFocused();
  await expect(announcer).toHaveText(/Schritt 1 von 4/);
  await expect(current).toHaveText("Person");
  await expect(completed).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("kiosk-wizard-mobile.png") });
});

test("Kiosk help keeps written instructions without animated examples under reduced motion", { tag: "@cross-browser" }, async ({ page }) => {
  await openKiosk(page, "/kiosk/login/");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/help/");
  const examples = page.locator(".guide-media img");
  await expect(examples).toHaveCount(5);
  await expect(page.locator(".guide-media img:visible")).toHaveCount(0);
  await expect(page.locator("#kiosk-login .guide-step-list")).toBeVisible();
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await expect(examples.first()).toBeVisible();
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

test("Rubber-band scrolling cannot expose the skip link before keyboard focus", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/kiosk/access/");
  const link = page.locator(".skip-link");
  await expect(link).toHaveCSS("clip-path", "inset(50%)");
  await page.keyboard.press("Tab");
  await expect(link).toBeFocused();
  await expect(link).toHaveCSS("clip-path", "none");
  await expect(link).toBeInViewport({ ratio: 1 });
  await page.keyboard.press("Enter");
  await expect(page.locator("#main-content")).toBeFocused();
  await expect(link).toHaveCSS("clip-path", "inset(50%)");
});
