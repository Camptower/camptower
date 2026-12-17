const { execFileSync } = require("node:child_process");
const { existsSync } = require("node:fs");
const { e2eDatabaseUrl, expect, test } = require("./fixtures");
const { openKiosk } = require("./kioskAccess");

async function enableSelfRegistration(testInfo) {
  const python = existsSync(".venv/bin/python") ? ".venv/bin/python" : "python";
  execFileSync(python, ["src/manage.py", "shell", "-v", "0", "-c", `
from billing.models import Camp, CampFeatureOverride
camp = Camp.objects.get(is_active=True)
CampFeatureOverride.objects.update_or_create(
    camp=camp, feature_id="self_registration", defaults={"enabled": True}
)
`], {
    env: {
      ...process.env,
      DATABASE_URL: e2eDatabaseUrl(testInfo.workerIndex),
      DJANGO_DEBUG: "1",
      DJANGO_SECRET_KEY: "test_sk_playwright_local_only",
    },
  });
}

test("kiosk PIN login keeps its portrait stack and uses a visible landscape keypad layout", async ({ page }, testInfo) => {
  await enableSelfRegistration(testInfo);

  for (const [prefix, mode] of [["/kiosk", "private"], ["/central/kiosk", "central"]]) {
    await page.setViewportSize({ width: 1280, height: 900 });
    await openKiosk(page, `${prefix}/login/`);

    await expect(page.getByRole("heading", { name: "Kiosk öffnen" })).toBeVisible();
    await expect(page.locator(".kiosk-login-card__hero p")).not.toContainText("Persönliche PIN");
    const register = page.getByRole("button", { name: "Selbst registrieren", exact: true });
    await expect(register).toBeVisible();
    await expect(register).toBeInViewport();
    await register.click();
    await expect(page.locator("#self-registration-dialog")).toBeVisible();
    await expect(page.locator("#self-registration-dialog").getByRole("heading", { name: "Selbstregistrierung" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator("#self-registration-dialog")).toBeHidden();

    const participant = await page.getByLabel("Teilnehmer").boundingBox();
    const pin = await page.getByLabel("PIN:", { exact: true }).boundingBox();
    const keypad = await page.getByRole("group", { name: "PIN-Ziffernfeld" }).boundingBox();
    const submit = await page.getByRole("button", { name: "Anmelden", exact: true }).boundingBox();
    expect(participant).not.toBeNull();
    expect(pin).not.toBeNull();
    expect(keypad).not.toBeNull();
    expect(submit).not.toBeNull();
    expect(participant.x + participant.width).toBeLessThanOrEqual(keypad.x + 2);
    expect(pin.x + pin.width).toBeLessThanOrEqual(keypad.x + 2);
    expect(submit.x).toBeLessThanOrEqual(participant.x + 2);
    expect(submit.x + submit.width).toBeGreaterThanOrEqual(keypad.x + keypad.width - 2);
    await page.screenshot({ path: testInfo.outputPath(`kiosk-pin-${mode}-landscape.png`) });

    for (const width of [844, 740]) {
      await page.setViewportSize({ width, height: 390 });
      const shortParticipant = await page.getByLabel("Teilnehmer").boundingBox();
      const shortPin = await page.getByLabel("PIN:", { exact: true }).boundingBox();
      const shortKeypad = await page.getByRole("group", { name: "PIN-Ziffernfeld" }).boundingBox();
      const registration = await register.boundingBox();
      expect(shortParticipant).not.toBeNull();
      expect(shortPin).not.toBeNull();
      expect(shortKeypad).not.toBeNull();
      expect(registration).not.toBeNull();
      expect(shortParticipant.x + shortParticipant.width).toBeLessThanOrEqual(shortKeypad.x + 2);
      expect(shortPin.x + shortPin.width).toBeLessThanOrEqual(shortKeypad.x + 2);
      expect(registration.y).toBeGreaterThanOrEqual(shortPin.y + shortPin.height - 2);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
      await page.screenshot({ path: testInfo.outputPath(`kiosk-pin-${mode}-${width}x390.png`) });
    }

    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.getByRole("button", { name: "Selbst registrieren", exact: true })).toBeVisible();
    const portraitParticipant = await page.getByLabel("Teilnehmer").boundingBox();
    const portraitPin = await page.getByLabel("PIN:", { exact: true }).boundingBox();
    const portraitKeypad = await page.getByRole("group", { name: "PIN-Ziffernfeld" }).boundingBox();
    expect(portraitParticipant.y + portraitParticipant.height).toBeLessThanOrEqual(portraitPin.y + 2);
    expect(portraitPin.y + portraitPin.height).toBeLessThanOrEqual(portraitKeypad.y + 2);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
    await page.screenshot({ path: testInfo.outputPath(`kiosk-pin-${mode}-portrait.png`) });
  }
});
