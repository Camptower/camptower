const { execFileSync } = require("node:child_process");
const { existsSync } = require("node:fs");
const { e2eDatabaseUrl, expect, test } = require("./fixtures");
const { KIOSK_ACCESS_PIN, openKiosk } = require("./kioskAccess");

const accessPin = KIOSK_ACCESS_PIN;
const personPin = "246810";

function seedProfileScenario(testInfo, readOnly) {
  const python = existsSync(".venv/bin/python") ? ".venv/bin/python" : "python";
  execFileSync(python, ["src/manage.py", "shell", "-v", "0", "-c", `
import os
from datetime import timedelta
from django.utils import timezone
from billing.models import (
    Camp, CampFeatureOverride, CampKioskAccess, Participant, ParticipantFamilyMember,
    ParticipantFamilyMemberPin, ParticipantPin,
)
today = timezone.localdate()
camp = Camp.objects.create(name=os.environ["E2E_CAMP_NAME"], year=today.year,
                           starts_on=today, ends_on=today + timedelta(days=2), is_active=True)
access = CampKioskAccess(camp=camp)
access.set_pin(os.environ["E2E_ACCESS_PIN"])
access.save()
for feature, enabled in {"profile": os.environ["E2E_PROFILE_EDITABLE"] == "1", "family": True}.items():
    CampFeatureOverride.objects.create(camp=camp, feature_id=feature, enabled=enabled)
adult = Participant.objects.create(camp=camp, first_name="Ada", last_name="Muster", phone="012345")
adult_pin, _ = ParticipantPin.objects.get_or_create(participant=adult)
adult_pin.set_pin(os.environ["E2E_PERSON_PIN"])
adult_pin.save()
ParticipantFamilyMember.objects.create(guardian=adult, first_name="Kim", last_name="Muster", role="child")
companion = ParticipantFamilyMember.objects.create(
    guardian=adult, first_name="Noa", last_name="Muster", role="companion"
)
companion_pin, _ = ParticipantFamilyMemberPin.objects.get_or_create(family_member=companion)
companion_pin.set_pin(os.environ["E2E_PERSON_PIN"])
companion_pin.save()
`], {
    env: {
      ...process.env,
      DATABASE_URL: e2eDatabaseUrl(testInfo.workerIndex),
      E2E_CAMP_NAME: `Stammdaten Testlager ${testInfo.testId}`,
      E2E_ACCESS_PIN: accessPin,
      E2E_PERSON_PIN: personPin,
      E2E_PROFILE_EDITABLE: readOnly ? "0" : "1",
    },
  });
}

async function openProfile(page) {
  const menu = page.getByRole("button", { name: "Weitere Bereiche öffnen", exact: true }).or(
    page.locator(".kiosk-mobile-bottom-nav").getByRole("link", { name: "Mehr" }),
  );
  await menu.click();
  await page.locator("#kiosk-menu-dialog").getByRole("link", { name: "Mein Profil" }).click();
  await expect(page.locator(".kiosk-profile-form")).toBeVisible();
}

const layouts = [
  { role: "own", width: 390, height: 844, name: "Ada" },
  { role: "child", width: 1280, height: 900, name: "Kim" },
  { role: "companion", width: 1024, height: 768, name: "Noa" },
  { role: "readonly", width: 390, height: 844, name: "Ada" },
];

for (const [mode, base] of [["private", "/kiosk/"], ["central", "/central/kiosk/"]]) {
  for (const layout of layouts) {
    test(`${mode} kiosk profile renders and preserves ${layout.role} workflow`, async ({ page }, testInfo) => {
      seedProfileScenario(testInfo, layout.role === "readonly");
      await page.setViewportSize({ width: layout.width, height: layout.height });
      await openKiosk(page, `${base}login/`, accessPin);
      const actor = layout.role === "companion" ? "Noa" : "Ada";
      await page.getByLabel("Teilnehmer").selectOption({ label: `${actor} Muster` });
      await page.getByLabel("PIN:", { exact: true }).fill(personPin);
      await page.getByRole("button", { name: "Anmelden", exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${base}$`));
      await openProfile(page);
      if (layout.role === "child") await page.getByRole("link", { name: "Kim Muster", exact: true }).click();
      const form = page.locator(".kiosk-profile-form");
      await expect(form.getByRole("group", { name: "Persönliche Angaben" })).toBeVisible();
      await expect(form.getByRole("group", { name: "Kontakt und Anschrift" })).toBeVisible();
      await expect(form.getByLabel("Vorname")).toHaveValue(layout.name);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(layout.width);
      await page.screenshot({ path: testInfo.outputPath(`${mode}-${layout.role}-${layout.width}.png`), fullPage: true });

      if (layout.role === "readonly") {
        await expect(page.getByText("Lesemodus aktiv", { exact: true })).toBeVisible();
        await expect(form.getByLabel("Vorname")).toBeDisabled();
        await expect(form.getByRole("button", { name: "Speichern" })).toHaveCount(0);
        const header = page.getByRole("banner");
        await header.getByRole("link", { name: "Zurück zum Kiosk", exact: true }).click();
      } else if (layout.role === "own") {
        await form.getByLabel("Geburtsdatum").fill("2999-01-01");
        await form.getByRole("button", { name: "Speichern" }).click();
        await expect(form.getByLabel("Geburtsdatum")).toHaveAttribute("aria-invalid", "true");
        await expect(form.getByLabel("Geburtsdatum")).toBeFocused();
        await expect(form.getByLabel("Geburtsdatum")).toHaveValue("2999-01-01");
        await expect(form.getByRole("alert")).toContainText("markierten Angaben");
        await page.screenshot({ path: testInfo.outputPath(`${mode}-error-390.png`), fullPage: true });
        await form.getByRole("link", { name: "Abbrechen", exact: true }).click();
        await expect(page).toHaveURL(new RegExp(`${base}$`));
        await openProfile(page);
        await expect(form.getByLabel("Geburtsdatum")).toHaveValue("");
        await form.getByRole("link", { name: "Abbrechen", exact: true }).click();
      } else {
        await form.getByLabel("Telefon").fill("012346");
        await form.getByRole("button", { name: "Speichern" }).click();
        await expect(page).toHaveURL(new RegExp(`${base}$`));
        await openProfile(page);
        if (layout.role === "child") await page.getByRole("link", { name: "Kim Muster", exact: true }).click();
        await expect(form.getByLabel("Telefon")).toHaveValue("012346");
        await form.getByRole("link", { name: "Abbrechen", exact: true }).click();
      }
      await expect(page).toHaveURL(new RegExp(`${base}$`));
    });
  }
}

test("central kiosk announces only the two inactivity warnings and resets on keyboard input", async ({ page }, testInfo) => {
  seedProfileScenario(testInfo, false);
  await page.setViewportSize({ width: 320, height: 700 });
  const start = new Date();
  await page.clock.install({ time: start });
  await openKiosk(page, "/central/kiosk/login/", accessPin);
  await page.getByLabel("Teilnehmer").selectOption({ label: "Ada Muster" });
  await page.getByLabel("PIN:", { exact: true }).fill(personPin);
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/central\/kiosk\/$/);
  const warning = page.locator("[data-kiosk-countdown-announcer]");
  const clock = page.locator("[data-kiosk-countdown]");
  await expect(clock).toBeVisible();
  await page.clock.pauseAt(new Date(start.getTime() + 60000));
  await page.keyboard.press("Tab");
  await expect(clock).toHaveText("02:00");
  await page.clock.fastForward(89000);
  await expect(warning).toBeEmpty();
  // A background tab can resume a few seconds past either threshold.
  await page.clock.fastForward(3000);
  await expect(clock).toHaveText("00:28");
  await expect(warning).toContainText("in 28 Sekunden");
  await page.clock.fastForward(5000);
  await expect(warning).toContainText("in 28 Sekunden");
  await page.clock.fastForward(15000);
  await expect(clock).toHaveText("00:08");
  await expect(warning).toContainText("in 8 Sekunden");
  await page.keyboard.press("Tab");
  await expect(warning).toBeEmpty();
  await expect(clock).toHaveText("02:00");
  await page.clock.fastForward(121000);
  await expect(page).toHaveURL(/\/central\/kiosk\/login\/$/);
});
