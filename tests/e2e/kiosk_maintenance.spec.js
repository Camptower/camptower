const { fillSetupToken, expect, test } = require("./fixtures");
const { configureCampKioskAccess, openCampKioskAccessSettings } = require("./kioskAccess");

test("maintenance shows the public notice instead of either kiosk login until manual release", { tag: "@cross-browser" }, async ({ page, browser, baseURL }, testInfo) => {
  const maintenanceMessage = `Die Testinstanz wird aktualisiert. ${"Bei schmalen Geräten bleibt dieser Wartungshinweis vollständig lesbar. ".repeat(5)}`;
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/setup/");
  await page.locator("#id_username").fill("admin");
  if (page.url().includes("/login/")) {
    await page.locator("#id_password").fill("strong-test-pass-123");
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  } else {
    await page.locator("#id_email").fill("admin@example.test");
    await page.locator("#id_password1").fill("strong-test-pass-123");
    await page.locator("#id_password2").fill("strong-test-pass-123");
    await fillSetupToken(page);
    await page.getByRole("button", { name: "Admin anlegen" }).click();
  }
  await expect(page).toHaveURL(/\/camps\/$/);
  const activeCamp = page.getByRole("row").filter({ has: page.getByRole("cell", { name: "Aktiv", exact: true }) });
  await expect(activeCamp).toHaveCount(1);
  await activeCamp.getByRole("link").click();
  await expect(page).toHaveURL(/\/camps\/\d+\/$/);
  await expect(page.getByRole("heading", { name: "Übersicht", exact: true })).toBeVisible();
  await configureCampKioskAccess(page);
  await openCampKioskAccessSettings(page);
  await page.getByLabel("Öffentlicher Hinweis").fill(maintenanceMessage);
  await page.getByLabel("Voraussichtliches Ende").fill("2030-07-12T14:30");
  await page.getByRole("button", { name: "Wartungsmodus aktivieren" }).click();
  await expect(page.getByText("Aktiv: Der Kiosk ist geschlossen.")).toBeVisible();

  const guest = await browser.newContext({ baseURL, viewport: { width: 1280, height: 900 } });
  try {
    const kiosk = await guest.newPage();
    for (const [prefix, screenshot, viewport] of [
      ["/kiosk/", "maintenance-desktop.png", { width: 1280, height: 900 }],
      ["/central/kiosk/", "maintenance-central-desktop.png", { width: 1280, height: 900 }],
      ["/central/kiosk/", "maintenance-mobile.png", { width: 390, height: 844 }],
      ["/central/kiosk/", "maintenance-short-portrait.png", { width: 390, height: 560 }],
      ["/central/kiosk/", "maintenance-short-landscape.png", { width: 844, height: 390 }],
    ]) {
      await kiosk.setViewportSize(viewport);
      const response = await kiosk.goto(prefix + "login/");
      expect(response.status()).toBe(503);
      await expect(kiosk.getByRole("heading", { name: "Kiosk vorübergehend geschlossen" })).toBeVisible();
      await expect(kiosk.getByText(maintenanceMessage)).toBeVisible();
      await expect(kiosk.locator("time")).toContainText("14:30 Uhr");
      await expect(kiosk.getByRole("main").locator("form")).toHaveCount(0);
      expect(await kiosk.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
      const notice = kiosk.getByRole("article", { name: "Kiosk vorübergehend geschlossen" });
      const { x, y, width, height } = await notice.boundingBox();
      expect(Math.abs(x + width / 2 - viewport.width / 2), "horizontal center").toBeLessThanOrEqual(2);
      if (viewport.width >= 900) {
        expect(Math.abs(y + height / 2 - viewport.height / 2), "vertical center").toBeLessThanOrEqual(2);
      } else {
        expect(x).toBeGreaterThanOrEqual(0);
        expect(x + width).toBeLessThanOrEqual(viewport.width);
        if (viewport.height >= 800) await expect(notice).toBeInViewport({ ratio: 1 });
      }
      if (viewport.width === 390 || viewport.height === 390) {
        const safeInsets = viewport.width === 390
          ? { top: "24px", right: "20px", bottom: "34px", left: "20px" }
          : { top: "12px", right: "34px", bottom: "12px", left: "34px" };
        const insetMetrics = await kiosk.evaluate((insets) => {
          for (const [side, value] of Object.entries(insets)) {
            document.body.style.setProperty(`--kiosk-maintenance-safe-${side}`, value);
          }
          const header = getComputedStyle(document.querySelector(".kiosk-topbar"));
          const footer = getComputedStyle(document.querySelector(".kiosk-site-footer"));
          return {
            top: header.paddingTop,
            left: header.paddingLeft,
            right: header.paddingRight,
            bottom: footer.paddingBottom,
            viewportFit: document.querySelector('meta[name="viewport"]')?.content,
          };
        }, safeInsets);
        expect(insetMetrics.viewportFit).toContain("viewport-fit=cover");
        expect(parseFloat(insetMetrics.top)).toBeGreaterThanOrEqual(12 + Number.parseFloat(safeInsets.top));
        expect(parseFloat(insetMetrics.left)).toBeGreaterThanOrEqual(Number.parseFloat(safeInsets.left));
        expect(parseFloat(insetMetrics.right)).toBeGreaterThanOrEqual(Number.parseFloat(safeInsets.right));
        expect(parseFloat(insetMetrics.bottom)).toBeGreaterThanOrEqual(12 + Number.parseFloat(safeInsets.bottom));
        await kiosk.evaluate(() => {
          for (const side of ["top", "right", "bottom", "left"]) {
            document.body.style.removeProperty(`--kiosk-maintenance-safe-${side}`);
          }
        });
      }
      await kiosk.getByRole("contentinfo").scrollIntoViewIfNeeded();
      await expect(kiosk.getByRole("contentinfo")).toBeInViewport({ ratio: 1 });
      await kiosk.screenshot({ path: testInfo.outputPath(screenshot), fullPage: true });
    }

    await kiosk.setViewportSize({ width: 1280, height: 250 });
    const shortViewportNotice = kiosk.getByRole("article", { name: "Kiosk vorübergehend geschlossen" });
    const header = await kiosk.getByRole("banner").boundingBox();
    expect((await shortViewportNotice.boundingBox()).y).toBeGreaterThanOrEqual(header.y + header.height);
    await kiosk.getByRole("contentinfo").scrollIntoViewIfNeeded();
    await expect(kiosk.getByRole("contentinfo")).toBeInViewport({ ratio: 1 });

    await page.getByRole("button", { name: "Wartungsmodus beenden" }).click();
    await expect(page.getByText("Nicht aktiv.", { exact: true })).toBeVisible();
    await kiosk.reload();
    await expect(kiosk.getByRole("heading", { name: "Lager-PIN eingeben" })).toBeVisible();
  } finally {
    await guest.close();
  }
});
