const { execFileSync } = require("node:child_process");
const { existsSync } = require("node:fs");
const { e2eDatabaseUrl, expect, test } = require("./fixtures");
const { KIOSK_ACCESS_PIN } = require("./kioskAccess");

async function seedKioskLayoutCamp(testInfo) {
  const python = existsSync(".venv/bin/python") ? ".venv/bin/python" : "python";
  execFileSync(python, ["src/manage.py", "shell", "-v", "0", "-c", `
from datetime import timedelta
from django.utils import timezone
from billing.models import Camp, CampFeatureOverride, CampKioskAccess, Participant, ParticipantPin

today = timezone.localdate()
camp, _ = Camp.objects.get_or_create(name="E2E-Kiosk-Layout", year=today.year)
camp.starts_on = today - timedelta(days=1)
camp.ends_on = today + timedelta(days=2)
camp.is_active = True
camp.save()
access, _ = CampKioskAccess.objects.get_or_create(camp=camp)
access.set_pin("${KIOSK_ACCESS_PIN}")
access.save()
participant, _ = Participant.objects.get_or_create(camp=camp, first_name="Mira", last_name="Layout")
pin, _ = ParticipantPin.objects.get_or_create(participant=participant)
pin.set_pin("246810")
pin.save()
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

function bottom(box) {
  return box.y + box.height;
}

function right(box) {
  return box.x + box.width;
}

for (const [prefix, mode] of [["/kiosk", "private"], ["/central/kiosk", "central"]]) {
  test(`${mode} kiosk PIN login keeps registration by participant selection in portrait and landscape`, async ({ page }, testInfo) => {
    await seedKioskLayoutCamp(testInfo);
    for (const [width, height] of [[1280, 900], [844, 390], [740, 390], [390, 844]]) {
      await page.context().clearCookies();
      await page.setViewportSize({ width, height });
      const response = await page.goto(`${prefix}/`);
      expect(response.status(), "the layout fixture serves the camp access form").toBe(200);
      await expect(page.getByRole("heading", { name: "Lager-PIN eingeben" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Installieren" })).toHaveCount(0);
      const accessAppearance = page.locator(".appearance-popover > summary");
      await accessAppearance.press("Enter");
      const tracks = page.locator(".appearance-popover[open] .appearance-switch__track");
      await expect(tracks).toHaveCount(2);
      const positions = await tracks.evaluateAll(nodes => nodes.map(node => node.getBoundingClientRect().right));
      expect(Math.abs(positions[0] - positions[1])).toBeLessThanOrEqual(1);
      expect(Math.max(...positions)).toBeLessThanOrEqual(width);
      await accessAppearance.press("Enter");
      const pad = page.getByRole("group", { name: "PIN-Ziffernfeld" });
      await expect(pad.getByRole("button")).toHaveCount(12);
      const field = page.getByLabel("Lager-PIN");
      if (width === 1280 || width === 390) {
        for (const digit of KIOSK_ACCESS_PIN) {
          await pad.getByRole("button", { name: digit, exact: true }).click();
        }
        await expect(field).toHaveValue(KIOSK_ACCESS_PIN);
      } else {
        await field.fill(KIOSK_ACCESS_PIN);
      }
      await page.getByRole("button", { name: "Weiter", exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${prefix}/login/$`));

      await expect(page.getByRole("heading", { name: "Kiosk öffnen" })).toBeVisible();
      await expect(page.locator(".kiosk-login-card__hero p")).not.toContainText("Persönliche PIN");
      const registration = page.getByRole("button", { name: "Selbst registrieren", exact: true });
      const dialog = page.getByRole("dialog", { name: "Selbstregistrierung", exact: true });
      await expect(registration).toHaveCount(1);
      await expect(registration).toBeInViewport();
      await registration.click();
      const heading = dialog.getByRole("heading", { name: "Selbstregistrierung" });
      await expect(heading).toBeVisible();
      // The dialog sets its initial focus in the next animation frame.
      await expect(heading).toBeFocused();
      await dialog.getByRole("button", { name: "Abbrechen", exact: true }).press("Enter");
      await expect(dialog).toBeHidden();
      await expect(registration).toBeFocused();

      const participant = page.getByLabel("Teilnehmer");
      const pin = page.getByLabel("PIN:", { exact: true });
      const keypad = page.getByRole("group", { name: "PIN-Ziffernfeld" });
      const submit = page.getByRole("button", { name: "Anmelden", exact: true });
      await expect(keypad).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      const [participantBox, registerBox, pinBox, keypadBox, submitBox] = await Promise.all(
        [participant, registration, pin, keypad, submit].map(control => control.boundingBox())
      );
      expect(bottom(participantBox)).toBeLessThanOrEqual(registerBox.y);
      expect(registerBox.x).toBeGreaterThanOrEqual(participantBox.x - 2);
      expect(right(registerBox)).toBeLessThanOrEqual(right(participantBox) + 2);

      expect(keypadBox.y - bottom(pinBox)).toBeCloseTo(8, 0);
      expect(keypadBox.x).toBeCloseTo(pinBox.x, 0);
      expect(right(keypadBox)).toBeCloseTo(right(pinBox), 0);
      expect(bottom(keypadBox)).toBeLessThanOrEqual(submitBox.y);
      if (width > height) {
        expect(right(participantBox)).toBeLessThanOrEqual(pinBox.x);
        expect(Math.abs((submitBox.x + right(submitBox)) / 2 - width / 2)).toBeLessThanOrEqual(2);
        expect(submitBox.x).toBeLessThanOrEqual(participantBox.x + 2);
        expect(right(submitBox)).toBeGreaterThanOrEqual(right(keypadBox) - 2);
      } else {
        expect(bottom(registerBox)).toBeLessThanOrEqual(pinBox.y);
      }

      const keySizes = await keypad.getByRole("button").evaluateAll(keys => keys.map(key => {
        const { width, height } = key.getBoundingClientRect();
        return Math.min(width, height);
      }));
      expect(keySizes).toHaveLength(12);
      expect(Math.min(...keySizes)).toBeGreaterThanOrEqual(44);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
      await page.screenshot({ path: testInfo.outputPath(`kiosk-pin-${mode}-${width}x${height}.png`) });

      await expect(page.locator("[data-pwa-install]")).toHaveCount(0);
      const appearance = page.getByRole("contentinfo").getByLabel("Darstellungseinstellungen", { exact: true });
      const darkMode = page.getByRole("switch", { name: "Dunkles Farbschema" });
      await appearance.press("Enter");
      await expect(darkMode).toBeVisible();
      await expect(page.getByRole("switch", { name: "Hoher Kontrast" })).toBeVisible();
      await appearance.press("Enter");
      await expect(darkMode).toBeHidden();

      await participant.selectOption({ label: "Mira Layout" });
      await pin.fill("246810");
      await submit.click();
      await expect(page.getByRole("heading", { name: "Mira Layout", exact: true })).toBeVisible();
    }
  });
}
