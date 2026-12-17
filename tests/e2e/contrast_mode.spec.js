const { execFileSync } = require("node:child_process");
const { existsSync } = require("node:fs");
const { e2eDatabaseUrl, expect, test } = require("./fixtures");
const { openAppearanceSwitch } = require("./kioskAccess");

async function signInApplicationAdmin(page, workerIndex) {
  const python = existsSync(".venv/bin/python") ? ".venv/bin/python" : "python";
  execFileSync(python, ["src/manage.py", "shell", "-v", "0", "-c", `
from django.contrib.auth import get_user_model
get_user_model().objects.create_superuser(
    username="contrast-demo", email="contrast-demo@example.test", password="synthetic-demo-42",
)
`], { env: { ...process.env, DATABASE_URL: e2eDatabaseUrl(workerIndex), DJANGO_DEBUG: "1", DJANGO_SECRET_KEY: "test_sk_playwright_local_only" } });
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
