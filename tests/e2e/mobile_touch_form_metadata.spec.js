const { expect, test } = require("./fixtures");
const { openKiosk, openAppearanceSwitch } = require("./kioskAccess");

test.use({ serviceWorkers: "block" });

test.describe("Mobile Touch Targets & Form Metadata", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("Theme toggle has at least 44x44px touch target size on mobile", { tag: "@cross-browser" }, async ({ page }) => {
    await openKiosk(page, "/kiosk/login/");
    const themeToggle = await openAppearanceSwitch(page, "Dunkles Farbschema");
    await expect(themeToggle).toBeVisible();

    const box = await themeToggle.boundingBox();
    expect(box).not.toBeNull();
    expect(box.width).toBeGreaterThanOrEqual(44);
    expect(box.height).toBeGreaterThanOrEqual(44);

    const popover = page.locator(".appearance-popover").filter({ has: themeToggle });
    const summary = popover.locator(":scope > summary");
    await summary.press("Enter");
    await expect(popover).not.toHaveAttribute("open", "");
    await summary.press("Enter");
    await expect(themeToggle).toBeVisible();
    const initialTheme = await themeToggle.getAttribute("aria-checked");
    await themeToggle.press("Enter");
    await expect(themeToggle).toHaveAttribute("aria-checked", initialTheme === "true" ? "false" : "true");
    await page.keyboard.press("Escape");
    await expect(popover).not.toHaveAttribute("open", "");
    await expect(summary).toBeFocused();
  });

  for (const [mode, loginPath] of [["private", "/kiosk/login/"], ["central", "/central/kiosk/login/"]]) {
    test(`Appearance switch keeps its indicator legible on hover in the ${mode} kiosk`, { tag: "@cross-browser" }, async ({ page }) => {
      await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
      await openKiosk(page, loginPath);
      const theme = await openAppearanceSwitch(page, "Dunkles Farbschema");
      for (const dark of [false, true]) {
        await theme.hover();
        await expect(theme).toHaveAttribute("aria-checked", String(dark));
        await expect(theme.locator("[data-switch-state]")).toHaveText(dark ? "An" : "Aus");
        const ratios = await theme.evaluate(button => {
          const track = button.querySelector(".appearance-switch__track");
          const buttonStyle = getComputedStyle(button);
          const trackStyle = getComputedStyle(track);
          const knobStyle = getComputedStyle(track.firstElementChild);
          const luminance = color => color.match(/[\d.]+/g).slice(0, 3)
            .map(channel => Number(channel) / 255)
            .map(channel => channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4)
            .reduce((sum, channel, index) => sum + channel * [0.2126, 0.7152, 0.0722][index], 0);
          const contrast = (first, second) => {
            const colors = [luminance(first), luminance(second)];
            return (Math.max(...colors) + 0.05) / (Math.min(...colors) + 0.05);
          };
          return {
            text: contrast(buttonStyle.color, buttonStyle.backgroundColor),
            indicator: contrast(knobStyle.backgroundColor, trackStyle.backgroundColor),
          };
        });
        expect(ratios.text).toBeGreaterThanOrEqual(4.5);
        expect(ratios.indicator).toBeGreaterThanOrEqual(3);
        await page.mouse.move(0, 0);
        if (!dark) await theme.press("Enter");
      }
    });
  }

  test("Buttons and inputs have at least 44px height on mobile", { tag: "@cross-browser" }, async ({ page }) => {
    await openKiosk(page, "/kiosk/login/");
    const loginButton = page.getByRole("button", { name: "Anmelden" });
    await expect(loginButton).toBeVisible();

    const buttonBox = await loginButton.boundingBox();
    expect(buttonBox).not.toBeNull();
    expect(buttonBox.height).toBeGreaterThanOrEqual(44);

    const participantSelect = page.locator("select#id_participant");
    await expect(participantSelect).toBeVisible();

    const selectBox = await participantSelect.boundingBox();
    expect(selectBox).not.toBeNull();
    expect(selectBox.height).toBeGreaterThanOrEqual(44);
  });

  test("Kiosk registration checkbox labels are at least 44px high on mobile", { tag: "@cross-browser" }, async ({ page }) => {
    await openKiosk(page, "/kiosk/login/");
    await page.getByRole("button", { name: "Selbst registrieren", exact: true }).click();
    const dialog = page.locator("#self-registration-dialog");
    const nextButton = dialog.getByRole("button", { name: "Weiter" });
    await dialog.getByLabel("Vorname").fill("Ada");
    await dialog.getByLabel("Nachname").fill("Lovelace");
    await nextButton.click();
    const today = new Date().toISOString().slice(0, 10);
    await dialog.locator("#id_enrollment_arrival_date").fill(today);
    await dialog.locator("#id_enrollment_departure_date").fill(today);
    await nextButton.click();

    const checkbox = page.getByRole("checkbox", { name: /Ermäßigter Kindertarif/ });
    await expect(checkbox).toBeVisible();
    const label = dialog.locator("label").filter({ has: checkbox });
    const labelBox = await label.boundingBox();
    expect(labelBox?.height).toBeGreaterThanOrEqual(44);
    await label.click();
    await expect(checkbox).toBeChecked();
  });
});
