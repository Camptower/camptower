const { expect, test } = require("./fixtures");
const { openAppearanceSwitch } = require("./kioskAccess");

test.use({ serviceWorkers: "block" });

test("camp consent toggle follows the compact design and keeps a large label target", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await page.goto("/setup/");
  if (page.url().includes("/login/")) {
    await expect(page.getByRole("heading", { name: "Lager-Abrechnung" })).toBeVisible();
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
    await page.getByRole("button", { name: "Admin anlegen" }).click();
  }
  await expect(page).toHaveURL(/\/camps\/?$/);
  await expect(page).toHaveURL(/\/camps\/?$/);

  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await page.locator("#id_name").fill("Synthetischer Checkbox-Test");
  await page.locator("#id_year").fill("2027");
  await page.locator("#id_starts_on").fill("2027-07-01");
  await page.locator("#id_ends_on").fill("2027-07-08");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
  const campId = page.url().match(/\/camps\/(\d+)\//)?.[1];
  expect(campId).toBeTruthy();
  await page.goto(`/camps/${campId}/edit/`);

  const checkbox = page.locator("#id_feature_consent");
  const label = checkbox.locator("xpath=..");
  const focusWithKeyboard = async () => {
    await page.keyboard.press("Shift+Tab");
    await expect(checkbox).not.toBeFocused();
    await page.keyboard.press("Tab");
    await expect(checkbox).toBeFocused();
  };
  const screenshotDirectory = testInfo.outputPath("checkbox-only");
  require("fs").mkdirSync(screenshotDirectory, { recursive: true });

  for (const viewport of [
    { name: "desktop", width: 1280, height: 900 },
    { name: "mobile", width: 390, height: 844 },
  ]) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await expect(checkbox).not.toBeChecked();

    const dimensions = await checkbox.evaluate((element) => {
      const box = element.getBoundingClientRect();
      const labelBox = element.closest("label").getBoundingClientRect();
      const style = getComputedStyle(element);
      return {
        box: [box.width, box.height],
        label: [labelBox.width, labelBox.height],
        radius: style.borderRadius,
        appearance: style.appearance,
      };
    });
    expect(dimensions.box).toEqual([20, 20]);
    expect(dimensions.label[1]).toBeGreaterThanOrEqual(44);
    expect(dimensions.radius).toBe("6px");
    expect(dimensions.appearance).toBe("none");

    await label.click();
    await expect(checkbox).toBeChecked();
    await page.screenshot({ path: `${screenshotDirectory}/${viewport.name}-checked.png`, fullPage: true });
    await focusWithKeyboard();
    await page.keyboard.press("Space");
    await expect(checkbox).not.toBeChecked();
    const focusStyle = await checkbox.evaluate((element) => ({
      focused: element.matches(":focus-visible"),
      outline: getComputedStyle(element).outlineStyle,
    }));
    expect(focusStyle).toEqual({ focused: true, outline: "solid" });
    await page.screenshot({ path: `${screenshotDirectory}/${viewport.name}-keyboard-focus.png`, fullPage: true });
  }

  await (await openAppearanceSwitch(page, "Dunkles Farbschema")).click();
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 1280, height: 900 });
  const darkTokens = await checkbox.evaluate((element) => {
    const style = getComputedStyle(element);
    const check = getComputedStyle(element, "::before");
    return {
      surface: style.getPropertyValue("--camp-feature-checkbox-surface").trim(),
      accent: style.getPropertyValue("--camp-feature-checkbox-accent").trim(),
      outline: style.getPropertyValue("--camp-feature-checkbox-outline").trim(),
      mark: check.borderBottomColor,
    };
  });
  expect(darkTokens).toEqual({
    surface: "#191c21",
    accent: "#a5c8ff",
    outline: "#8b919c",
    mark: "rgb(0, 49, 94)",
  });
  await label.click();
  await expect(checkbox).toBeChecked();
  await page.screenshot({ path: `${screenshotDirectory}/desktop-checked-dark.png`, fullPage: true });
  await focusWithKeyboard();
  await page.keyboard.press("Space");

  const supportsForcedColorAdjust = await page.evaluate(() => CSS.supports("forced-color-adjust", "none"));
  if (!supportsForcedColorAdjust) {
    testInfo.annotations.push({
      type: "forced-colors",
      description: `${testInfo.project.name} lacks forced-color-adjust; verify the native checkbox fallback in forced colors.`,
    });
  }
  await page.emulateMedia({ forcedColors: "active" });
  const forcedColors = await checkbox.evaluate((element) => ({
    enabled: matchMedia("(forced-colors: active)").matches,
    adjustment: getComputedStyle(element).forcedColorAdjust,
    appearance: getComputedStyle(element).appearance,
    markDisplay: getComputedStyle(element, "::before").display,
    focused: element.matches(":focus-visible"),
    outline: getComputedStyle(element).outlineStyle,
  }));
  expect(forcedColors.enabled).toBe(true);
  expect(forcedColors.focused).toBe(true);
  expect(forcedColors.outline).toBe("solid");
  if (supportsForcedColorAdjust) {
    expect(forcedColors.adjustment).toBe("none");
  } else {
    expect(forcedColors.appearance).toBe("auto");
    expect(forcedColors.markDisplay).toBe("none");
  }
});
