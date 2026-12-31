const { fillSetupToken, runDjangoShell, expect, test } = require("./fixtures");
const { openAppearanceSwitch } = require("./kioskAccess");

test.use({ serviceWorkers: "block" });

async function confirmConsentChange(page, control, key = "Enter") {
  await control.press(key);
  const dialog = page.locator("#camp-switch-confirm-dialog");
  await expect(dialog).toBeVisible();
  await expect(dialog.locator("[data-switch-confirmation-copy]")).toContainText(/Pflicht-Erklärungen|keine Freigabe/i);
  await dialog.getByRole("button", { name: "Bestätigen", exact: true }).press("Enter");
  await expect(dialog).toBeHidden();
}

test("camp consent switch follows compact design and keeps a large keyboard target", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await page.goto("/setup/");
  if (page.url().includes("/login/")) {
    await expect(page.getByRole("heading", { name: "CampTower" })).toBeVisible();
    await page.locator("#id_username").fill("admin@example.test");
    await page.locator("#id_password").fill("strong-test-pass-123");
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  } else {
    await expect(page).toHaveURL(/\/setup\/?$/);
    await expect(page.getByRole("heading", { name: "Ersteinrichtung" })).toBeVisible();
    await page.locator("#id_username").fill("admin");
    await page.locator("#id_email").fill("admin@example.test");
    await page.locator("#id_password1").fill("strong-test-pass-123");
    await page.locator("#id_password2").fill("strong-test-pass-123");
    await fillSetupToken(page);
    await page.getByRole("button", { name: "Admin anlegen" }).click();
  }
  await expect(page).toHaveURL(/\/camps\/?$/);

  // Creating the camp activates it. Keep the worker's configured kiosk for later tests.
  const active = page.getByRole("row").filter({ has: page.getByRole("cell", { name: "Aktiv", exact: true }) });
  const previousUrl = await active.getByRole("link").getAttribute("href");
  const previousCampId = previousUrl.match(/^\/camps\/(\d+)\/$/)?.[1];
  expect(previousCampId).toBeTruthy();
  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await page.locator("#id_name").fill("Synthetischer Switch-Test");
  await page.locator("#id_year").fill("2027");
  await page.locator("#id_starts_on").fill("2027-07-01");
  await page.locator("#id_ends_on").fill("2027-07-08");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
  const campId = page.url().match(/\/camps\/(\d+)\//)?.[1];
  expect(campId).toBeTruthy();
  await page.goto(`/camps/${campId}/features/`);

  const control = page.getByRole("switch", { name: "Lagerregeln und Unterlagen", exact: true });
  const row = page.locator('[data-camp-switch-row][data-switch-key="consent"]');
  const dialog = page.locator("#camp-switch-confirm-dialog");
  const screenshotDirectory = testInfo.outputPath("switch-only");
  require("fs").mkdirSync(screenshotDirectory, { recursive: true });

  for (const viewport of [
    { name: "desktop", width: 1280, height: 900 },
    { name: "mobile", width: 390, height: 844 },
  ]) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await expect(control).toHaveAttribute("aria-checked", "false");
    const dimensions = await control.evaluate((element) => {
      const box = element.getBoundingClientRect();
      return { width: box.width, height: box.height, minHeight: getComputedStyle(element).minHeight };
    });
    expect(dimensions.width).toBeGreaterThanOrEqual(44);
    expect(dimensions.height).toBeGreaterThanOrEqual(44);
    expect(dimensions.minHeight).toBe("44px");

    await control.focus();
    await page.keyboard.press("Tab");
    await expect(control).not.toBeFocused();
    await page.keyboard.press("Shift+Tab");
    await expect(control).toBeFocused();
    await expect.poll(() => control.evaluate((element) => element.matches(":focus-visible"))).toBe(true);
    await confirmConsentChange(page, control);
    await expect(control).toHaveAttribute("aria-checked", "true");
    await expect(page.locator("[data-camp-switch-status]")).toContainText("Gespeichert.");
    await page.screenshot({ path: `${screenshotDirectory}/${viewport.name}-checked.png`, fullPage: true });
    await control.focus();
    await page.keyboard.press("Space");
    await expect(dialog).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(control).toBeFocused();
    await expect(control).toHaveAttribute("aria-checked", "true");
    const focusStyle = await control.evaluate((element) => ({
      focused: element.matches(":focus-visible"),
      outline: getComputedStyle(element).outlineStyle,
    }));
    expect(focusStyle).toEqual({ focused: true, outline: "solid" });
    await page.screenshot({ path: `${screenshotDirectory}/${viewport.name}-keyboard-focus.png`, fullPage: true });
    await confirmConsentChange(page, control, "Space");
    await expect(control).toHaveAttribute("aria-checked", "false");
  }

  await (await openAppearanceSwitch(page, "Dunkles Farbschema")).click();
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 1280, height: 900 });
  await confirmConsentChange(page, control);
  await expect(control).toHaveAttribute("aria-checked", "true");
  const darkColors = await row.evaluate((element) => {
    const button = element.querySelector("[role=switch]");
    const track = button.querySelector(".appearance-switch__track");
    const thumb = track.firstElementChild;
    const root = getComputedStyle(document.documentElement);
    const trackStyle = getComputedStyle(track);
    const thumbStyle = getComputedStyle(thumb);
    const labelStyle = getComputedStyle(button.querySelector(".appearance-switch__label"));
    const panelStyle = getComputedStyle(element.closest(".camp-settings__card"));
    const luminance = (color) => color.match(/[\d.]+/g).slice(0, 3)
      .map((channel) => Number(channel) / 255)
      .map((channel) => channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4)
      .reduce((sum, channel, index) => sum + channel * [0.2126, 0.7152, 0.0722][index], 0);
    const contrast = (first, second) => {
      const colors = [luminance(first), luminance(second)];
      return (Math.max(...colors) + 0.05) / (Math.min(...colors) + 0.05);
    };
    return {
      track: trackStyle.backgroundColor,
      trackText: trackStyle.color,
      thumb: thumbStyle.backgroundColor,
      label: labelStyle.color,
      accent: root.getPropertyValue("--accent").trim(),
      buttonText: root.getPropertyValue("--button-text").trim(),
      text: root.getPropertyValue("--text").trim(),
      panel: panelStyle.backgroundColor,
      labelContrast: contrast(labelStyle.color, panelStyle.backgroundColor),
      indicatorContrast: contrast(thumbStyle.backgroundColor, trackStyle.backgroundColor),
    };
  });
  const asRgb = (value) => value.startsWith("#")
    ? `rgb(${value.match(/[a-f\d]{2}/gi).map((part) => Number.parseInt(part, 16)).join(", ")})`
    : value;
  expect(darkColors.track).toBe(asRgb(darkColors.accent));
  expect(darkColors.trackText).toBe(asRgb(darkColors.buttonText));
  expect(darkColors.thumb).toBe(asRgb(darkColors.buttonText));
  expect(darkColors.label).toBe(asRgb(darkColors.text));
  expect(darkColors.labelContrast).toBeGreaterThanOrEqual(4.5);
  expect(darkColors.indicatorContrast).toBeGreaterThanOrEqual(3);

  const supportsForcedColorAdjust = await page.evaluate(() => CSS.supports("forced-color-adjust", "none"));
  if (!supportsForcedColorAdjust) {
    testInfo.annotations.push({
      type: "forced-colors",
      description: `${testInfo.project.name} lacks forced-color-adjust; verify native forced-colors colors manually.`,
    });
  }
  await page.emulateMedia({ forcedColors: "active" });
  const forcedColors = await control.evaluate((element) => ({
    enabled: matchMedia("(forced-colors: active)").matches,
    focused: element.matches(":focus-visible"),
    outline: getComputedStyle(element).outlineStyle,
    trackBorder: getComputedStyle(element.querySelector(".appearance-switch__track")).borderTopColor,
  }));
  expect(forcedColors.enabled).toBe(true);
  await control.focus();
  await expect.poll(() => control.evaluate((element) => element.matches(":focus-visible"))).toBe(true);
  await expect.poll(() => control.evaluate((element) => getComputedStyle(element).outlineStyle)).toBe("solid");
  await page.screenshot({ path: `${screenshotDirectory}/desktop-forced-colors.png`, fullPage: true });
  expect(forcedColors.trackBorder).not.toBe("rgba(0, 0, 0, 0)");

  runDjangoShell(testInfo.workerIndex, `
from billing.models import Camp
camp = Camp.objects.get(pk=${previousCampId})
camp.is_active = True
camp.save(update_fields=["is_active"])
`);
});
