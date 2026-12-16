const { expect, test } = require("./fixtures");

test("maintenance shows the public notice instead of either kiosk login until manual release", { tag: "@cross-browser" }, async ({ page, browser, baseURL }, testInfo) => {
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
    await page.getByRole("button", { name: "Admin anlegen" }).click();
  }
  await expect(page).toHaveURL(/\/camps\/$/);
  const activeCamp = page.getByRole("row").filter({ has: page.getByRole("cell", { name: "Aktiv", exact: true }) });
  await expect(activeCamp).toHaveCount(1);
  await activeCamp.getByRole("link").click();
  await page.getByRole("link", { name: "Lager-PIN verwalten" }).click();
  await page.getByLabel("Öffentlicher Hinweis").fill("Die Testinstanz wird aktualisiert.");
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
    ]) {
      await kiosk.setViewportSize(viewport);
      const response = await kiosk.goto(prefix + "login/");
      expect(response.status()).toBe(503);
      await expect(kiosk.getByRole("heading", { name: "Kiosk vorübergehend geschlossen" })).toBeVisible();
      await expect(kiosk.getByText("Die Testinstanz wird aktualisiert.")).toBeVisible();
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
        await expect(notice).toBeInViewport({ ratio: 1 });
      }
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
