const { openAdmin, expect, expectContrast, test } = require("./fixtures");
const { openAppearanceSwitch } = require("./kioskAccess");

async function expectReadableAppearanceIcon(summary) {
  await expect(summary).toHaveAccessibleName("Darstellungseinstellungen");
  const colors = await summary.evaluate(element => {
    const icon = getComputedStyle(element, "::before");
    return {
      icon: icon.backgroundColor,
      mask: icon.maskImage,
      height: parseFloat(icon.height),
      background: getComputedStyle(element).backgroundColor,
    };
  });
  expect(colors.mask).toContain("image/svg+xml");
  expect(colors.height).toBeGreaterThanOrEqual(14);
  expectContrast(colors.icon, colors.background, 3);
}

async function expectReadableSwitch(control) {
  const colors = await control.evaluate(button => {
    const track = button.querySelector(".appearance-switch__track");
    const style = getComputedStyle(button);
    return {
      text: getComputedStyle(button.querySelector(".appearance-switch__label")).color,
      state: getComputedStyle(button.querySelector("[data-switch-state]")).color,
      fill: style.backgroundColor,
      border: style.borderTopColor,
      track: getComputedStyle(track).backgroundColor,
      thumb: getComputedStyle(track.firstElementChild).backgroundColor,
    };
  });
  expectContrast(colors.text, colors.fill, 4.5);
  expectContrast(colors.state, colors.fill, 4.5);
  expectContrast(colors.border, colors.fill, 3);
  expectContrast(colors.thumb, colors.track, 3);
}

async function openContrastByKeyboard(page) {
  await page.locator(".appearance-popover > summary").press("Enter");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  const toggle = page.getByRole("switch", { name: "Hoher Kontrast" });
  await expect(toggle).toBeFocused();
  return toggle;
}

test("high contrast is independent from the persisted light and dark theme", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await openAdmin(page);
  const contrastToggle = await openAppearanceSwitch(page, "Hoher Kontrast");
  await expect(contrastToggle).toHaveAttribute("aria-checked", "false");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");

  await contrastToggle.click();
  await expect(page.locator("html")).toHaveAttribute("data-contrast", "high");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(255, 255, 255)");
  await expect(page.locator("body")).toHaveCSS("color", "rgb(0, 0, 0)");
  await expectReadableSwitch(contrastToggle);
  await page.screenshot({ path: testInfo.outputPath("high-contrast-desktop.png"), fullPage: true });

  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-contrast", "high");
  await openAppearanceSwitch(page, "Hoher Kontrast");
  await expect(contrastToggle).toHaveAttribute("aria-checked", "true");

  await page.evaluate(() => localStorage.setItem("fliegerlager-theme", "dark"));
  await page.reload();
  await openAppearanceSwitch(page, "Hoher Kontrast");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("html")).toHaveAttribute("data-contrast", "high");
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(0, 0, 0)");
  await expect(page.locator("body")).toHaveCSS("color", "rgb(255, 255, 255)");
  await expectReadableSwitch(contrastToggle);

  await page.setViewportSize({ width: 390, height: 844 });
  await openAppearanceSwitch(page, "Hoher Kontrast");
  await expect(contrastToggle).toBeInViewport({ ratio: 1 });
  await page.screenshot({ path: testInfo.outputPath("high-contrast-mobile-dark.png"), fullPage: true });
  await page.emulateMedia({ forcedColors: "active" });
  await expect.poll(() => page.evaluate(() => matchMedia("(forced-colors: active)").matches)).toBe(true);
  await expectReadableSwitch(contrastToggle);
  await contrastToggle.press("Escape");
  const createCamp = page.getByRole("link", { name: "Lager anlegen" });
  await createCamp.focus();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Shift+Tab");
  await expect(createCamp).toBeFocused();
  await expect(createCamp).toHaveCSS("outline-style", "solid");
  await expect(createCamp).toHaveCSS("outline-width", "3px");

  await createCamp.press("Enter");
  const registration = page.locator("#id_feature_self_registration");
  await expect(registration).toBeChecked();
  const indicator = await registration.evaluate(input => {
    const thumb = getComputedStyle(input, "::before");
    const style = getComputedStyle(input);
    return {
      appearance: style.appearance,
      track: style.backgroundColor,
      thumb: thumb.backgroundColor,
      display: thumb.display,
      durations: [style.transitionDuration, thumb.transitionDuration],
    };
  });
  if (indicator.display === "none") {
    expect(indicator.appearance).toBe("auto");
  } else {
    expect(indicator.durations).toEqual(["0s", "0s"]);
    expectContrast(indicator.thumb, indicator.track, 3);
  }
});

test("Mobile contrast controls stay inside the login card and public navigation viewport", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await page.emulateMedia({ colorScheme: "dark", contrast: "more" });
  for (const path of ["/login/", "/account/recovery/", "/legal/impressum/"]) {
    await page.goto(path);
    const toggle = await openContrastByKeyboard(page);
    await expect(page.locator(".appearance-popover__panel"), path).toBeInViewport({ ratio: 1 });
    await expect(toggle).toBeInViewport({ ratio: 1 });
    await expectReadableSwitch(toggle);
    await page.keyboard.press("Escape");
    await expect(page.locator(".appearance-popover > summary")).toBeFocused();
  }
});

test("Blocked contrast storage keeps the system setting and announces the failed change", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "localStorage", { get() { throw new DOMException("Blocked", "SecurityError"); } });
  });
  await page.emulateMedia({ contrast: "more" });
  await page.goto("/kiosk/access/");
  const toggle = await openContrastByKeyboard(page);
  await expect(toggle).toHaveAttribute("aria-checked", "true");
  await page.keyboard.press("Space");
  await expect(toggle).toHaveAttribute("aria-checked", "true");
  await expect(page.getByRole("status").filter({ hasText: "konnte nicht gespeichert werden" })).toBeVisible();
  await page.emulateMedia({ contrast: "no-preference" });
  await expect(toggle).toHaveAttribute("aria-checked", "false");
});

test("System contrast follows changes until a keyboard choice overrides it across kiosks", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 });
  await page.emulateMedia({ colorScheme: "light", contrast: "more", reducedMotion: "reduce" });
  await page.goto("/kiosk/access/");
  const root = page.locator("html");
  const summary = page.locator(".appearance-popover > summary");
  await expect(root).toHaveAttribute("data-contrast", "high");
  const toggle = await openContrastByKeyboard(page);
  await expect(toggle).toHaveAttribute("aria-checked", "true");
  await expect(toggle.locator("[data-switch-state]")).toHaveText("An");
  await expect(toggle.locator(".appearance-switch__track > span")).toHaveCSS("transition-duration", "0s");
  await expect(toggle).toBeInViewport({ ratio: 1 });
  await expectReadableSwitch(toggle);
  await expectReadableAppearanceIcon(summary);
  await page.emulateMedia({ contrast: "no-preference" });
  await expect(toggle).toHaveAttribute("aria-checked", "false");
  await expectReadableSwitch(toggle);
  await page.emulateMedia({ contrast: "more" });
  await expect(toggle).toHaveAttribute("aria-checked", "true");
  expect(await page.evaluate(() => localStorage.getItem("fliegerlager-contrast"))).toBeNull();

  await toggle.press("Space");
  await expect(toggle.locator("[data-switch-state]")).toHaveText("Aus");
  await page.keyboard.press("Escape");
  await expect(summary).toBeFocused();
  await page.reload();
  await expect(root).not.toHaveAttribute("data-contrast", "high");
  await page.goto("/central/kiosk/access/");
  await openAppearanceSwitch(page, "Hoher Kontrast");
  await expect(toggle).toHaveAttribute("aria-checked", "false");
  await toggle.press("Enter");
  await page.emulateMedia({ contrast: "no-preference", colorScheme: "dark" });
  await page.reload();
  await expect(root).toHaveAttribute("data-theme", "dark");
  await expect(root).toHaveAttribute("data-contrast", "high");
  await openAppearanceSwitch(page, "Hoher Kontrast");
  await expectReadableSwitch(toggle);
});

test("Kiosk access keeps keyboard focus legible with increased and forced contrast", { tag: "@cross-browser" }, async ({ page }) => {
  await page.emulateMedia({ contrast: "more" });
  await page.goto("/kiosk/access/");
  const field = page.getByLabel("Lager-PIN");
  await expect(field).toBeVisible();
  await field.press("Tab");
  await page.keyboard.press("Shift+Tab");
  await expect(field).toBeFocused();
  await expect(field).toHaveCSS("outline-style", "solid");
  const focus = await field.evaluate(input => ({
    ring: getComputedStyle(input).outlineColor,
    surface: getComputedStyle(input.form).backgroundColor,
  }));
  expectContrast(focus.ring, focus.surface, 3);
  await page.emulateMedia({ forcedColors: "active" });
  await expect.poll(() => page.evaluate(() => matchMedia("(forced-colors: active)").matches)).toBe(true);
  await expectReadableAppearanceIcon(page.locator(".appearance-popover > summary"));
  const toggle = await openContrastByKeyboard(page);
  await page.keyboard.press("Space");
  await expect(toggle).toBeFocused();
  await expect(toggle).toHaveCSS("outline-style", "solid");
  await expect(toggle).toHaveCSS("outline-width", "3px");
  await expect(toggle.locator("[data-switch-state]")).toHaveText("Aus");
  await expectReadableSwitch(toggle);
  await toggle.press("Enter");
  await expect(toggle.locator("[data-switch-state]")).toHaveText("An");
  await expectReadableSwitch(toggle);
  await expect(toggle.locator(".appearance-switch__track")).toHaveCSS("border-top-style", "solid");
});

test("Vier Meldungstypen behalten Symbol und Kontrast in beiden Themes", { tag: "@cross-browser" }, async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/account/recovery/confirm/synthetic-invalid/");
  const notice = page.locator(".message.error");
  await expect(notice).toHaveAttribute("role", "alert");
  for (const theme of ["light", "dark"]) {
    for (const high of [false, true]) {
      // Probe all four CSS variants on the same real alert. Actual roles are tested in both base templates.
      const styles = await notice.evaluate((alert, { theme, high }) => {
        document.documentElement.dataset.theme = theme;
        document.documentElement.dataset.contrast = high ? "high" : "normal";
        return ["success", "info", "warning", "error"].map(level => {
          alert.className = "message " + level;
          const style = getComputedStyle(alert);
          const icon = getComputedStyle(alert, "::before");
          return {
            text: style.color, fill: style.backgroundColor, border: style.borderTopColor, icon: icon.content,
          };
        });
      }, { theme, high });
      for (const field of ["text", "fill", "border", "icon"]) expect(new Set(styles.map(row => row[field])).size).toBe(4);
      for (const row of styles) {
        expect(row.icon).not.toBe("none");
        expectContrast(row.text, row.fill, 4.5);
        expectContrast(row.border, row.fill, 3);
      }
    }
  }
});
