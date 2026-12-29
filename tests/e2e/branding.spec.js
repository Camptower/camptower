const { test: base, expect, openAdmin } = require("./fixtures");
const { openKiosk } = require("./kioskAccess");

// Other suites can change the active camp, its access PIN or installation settings.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});

test("operator previews, saves and resets the public branding across all three apps", { tag: "@cross-browser" }, async ({ page, browser, baseURL }) => {
  const name = "Bungalowfahrt";
  const password = "strong-test-pass-123";
  await page.setViewportSize({ width: 390, height: 844 });
  await openAdmin(page);
  await page.waitForLoadState("load");
  await page.locator(".admin-global-menu > summary").press("Enter");
  await page.getByRole("link", { name: "Betreiberbereich", exact: true }).click();
  const section = page.locator("#branding");
  const toggle = section.locator(":scope > summary");
  await toggle.press("Enter");
  const preview = section.locator("#branding-preview");
  await expect(preview).toHaveAttribute("src", /camptower-logo\.svg/);
  await section.locator("[name=display_name]").fill(name);
  const png = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 160;
    canvas.height = 120;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#004855";
    ctx.fillRect(0, 0, 160, 120);
    ctx.fillStyle = "#ffd169";
    ctx.beginPath();
    ctx.moveTo(16, 100);
    ctx.lineTo(80, 16);
    ctx.lineTo(144, 100);
    ctx.fill();
    ctx.fillStyle = "#004855";
    ctx.fillRect(65, 65, 30, 36);
    return canvas.toDataURL().split(",")[1];
  });
  await section.locator("[name=logo]").setInputFiles({
    name: "bungalow.png", mimeType: "image/png", buffer: Buffer.from(png, "base64"),
  });
  await expect(preview).toHaveAttribute("src", /^data:image\/png;base64,/);
  await expect(section.locator("#branding-preview + strong")).toHaveText(name);
  await expect(page.locator(".admin-brand")).toContainText("CampTower");
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
  await section.getByLabel("Aktuelles Passwort").fill(password);
  await section.getByRole("button", { name: "Erscheinungsbild speichern" }).click();
  await expect(page.locator(".admin-brand")).toContainText(name);
  const icon = await page.locator(".admin-brand img").getAttribute("src");
  expect(icon).toMatch(/^\/branding\//);

  const guest = await browser.newPage({ baseURL, viewport: { width: 390, height: 844 } });
  try {
    await guest.goto("/login/");
    await expect(guest.getByRole("heading", { name })).toBeVisible();
    for (const prefix of ["", "/kiosk", "/central/kiosk"]) {
      if (prefix) await openKiosk(guest, prefix + "/login/");
      await expect(guest.locator("main img").first()).toHaveAttribute("src", icon);
      await expect(guest.locator('link[rel="icon"]')).toHaveAttribute("href", icon);
      await expect(guest.locator('link[rel="apple-touch-icon"]')).toHaveAttribute("href", icon);
      const manifest = await guest.evaluate(async () => {
        const response = await fetch(document.querySelector('link[rel="manifest"]').href);
        return response.json();
      });
      expect(manifest.name).toContain(name);
      expect(manifest.id).toBe(prefix ? prefix + "/" : "/camps/");
      expect(manifest.scope).toBe(prefix + "/");
      expect(manifest.icons[0].src).toBe(icon);
      expect(await guest.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await guest.evaluate(() => document.fonts.ready);
    }
    if (!(await section.evaluate(element => element.open))) await toggle.press("Enter");
    await section.getByLabel("Aktuelles Passwort").fill(password);
    await section.getByRole("button", { name: "Standard wiederherstellen" }).click();
    await expect(page.locator(".admin-brand")).toContainText("CampTower");
    await guest.goto("/login/");
    await expect(guest.getByRole("heading", { name: "CampTower" })).toBeVisible();
    await expect(guest.locator('link[rel="icon"]')).toHaveAttribute("href", /camptower-logo\.svg/);
  } finally {
    await guest.close();
  }
});
