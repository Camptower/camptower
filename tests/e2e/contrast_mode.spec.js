const { runDjangoShell, expect, test } = require("./fixtures");
const { openAppearanceSwitch } = require("./kioskAccess");

async function signInApplicationAdmin(page, workerIndex) {
  runDjangoShell(workerIndex, `
from django.contrib.auth import get_user_model
get_user_model().objects.create_superuser(
    username="contrast-demo", email="contrast-demo@example.test", password="synthetic-demo-42",
)
`);
  await page.goto("/login/");
  await page.getByLabel("Benutzername oder E-Mail:").fill("contrast-demo@example.test");
  await page.getByLabel("Passwort:").fill("synthetic-demo-42");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/?$/);
}

test("high contrast is independent from the persisted light and dark theme", async ({ page }, testInfo) => {
  await signInApplicationAdmin(page, testInfo.workerIndex);
  const contrastToggle = await openAppearanceSwitch(page, "Hoher Kontrast");
  await expect(contrastToggle).toHaveAttribute("aria-checked", "false");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");

  await contrastToggle.click();
  await expect(page.locator("html")).toHaveAttribute("data-contrast", "high");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(255, 255, 255)");
  await expect(page.locator("body")).toHaveCSS("color", "rgb(0, 0, 0)");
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

  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: testInfo.outputPath("high-contrast-mobile-dark.png"), fullPage: true });
  await page.emulateMedia({ forcedColors: "active" });
  await expect.poll(() => page.evaluate(() => matchMedia("(forced-colors: active)").matches)).toBe(true);
  const createCamp = page.getByRole("link", { name: "Lager anlegen" });
  await createCamp.focus();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Shift+Tab");
  await expect(createCamp).toBeFocused();
  await expect(createCamp).toHaveCSS("outline-style", "solid");
  await expect(createCamp).toHaveCSS("outline-width", "3px");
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
        const contrast = (text, background) => {
          const luminance = color => color.match(/\d+/g).slice(0, 3).map(n => Number(n) / 255)
            .map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
            .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0);
          const values = [luminance(text), luminance(background)];
          return (Math.max(...values) + 0.05) / (Math.min(...values) + 0.05);
        };
        return ["success", "info", "warning", "error"].map(level => {
          alert.className = "message " + level;
          const style = getComputedStyle(alert);
          const icon = getComputedStyle(alert, "::before");
          return {
            text: style.color, fill: style.backgroundColor, border: style.borderTopColor, icon: icon.content,
            textRatio: contrast(style.color, style.backgroundColor),
            borderRatio: contrast(style.borderTopColor, style.backgroundColor),
          };
        });
      }, { theme, high });
      for (const field of ["text", "fill", "border", "icon"]) expect(new Set(styles.map(row => row[field])).size).toBe(4);
      for (const row of styles) {
        expect(row.icon).not.toBe("none");
        expect(row.textRatio).toBeGreaterThanOrEqual(4.5);
        expect(row.borderRatio).toBeGreaterThanOrEqual(3);
      }
    }
  }
});
