const { runDjangoShell, expect, test } = require("./fixtures");
const { KIOSK_ACCESS_PIN, openKiosk } = require("./kioskAccess");

const participantPin = "246810";

function seedBalanceScenario(testInfo) {
  runDjangoShell(testInfo.workerIndex, `
import os
from datetime import timedelta
from decimal import Decimal
from django.utils import timezone
from billing.models import Camp, CampKioskAccess, Charge, Participant, ParticipantPin, Payment

today = timezone.localdate()
camp = Camp.objects.create(name=os.environ["E2E_CAMP_NAME"], year=today.year,
                           starts_on=today, ends_on=today + timedelta(days=2), is_active=True)
access = CampKioskAccess(camp=camp)
access.set_pin(os.environ["E2E_ACCESS_PIN"])
access.save()
for first_name, last_name, amount in (("Ada", "Balance", "12.34"), ("Ben", "Balance", "56.78")):
    participant = Participant.objects.create(camp=camp, first_name=first_name, last_name=last_name)
    pin, _ = ParticipantPin.objects.get_or_create(participant=participant)
    pin.set_pin(os.environ["E2E_PERSON_PIN"])
    pin.save()
    Charge.objects.create(participant=participant, kind=Charge.Kind.OTHER,
                          description="Synthetischer Kontostand", unit_price=Decimal(amount))
    if first_name == "Ada":
        Payment.objects.create(participant=participant, amount=Decimal("20.00"), paid_on=today,
                               method="synthetisch", note="Testguthaben")
`, {
    E2E_CAMP_NAME: `Saldo-Sitzung ${testInfo.testId}`,
    E2E_ACCESS_PIN: KIOSK_ACCESS_PIN,
    E2E_PERSON_PIN: participantPin,
  });
}

async function loginAs(page, name) {
  await page.getByLabel("Teilnehmer").selectOption({ label: `${name} Balance` });
  await page.getByLabel("PIN:", { exact: true }).fill(participantPin);
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
}

async function expectBalance(page, name, amount) {
  const balance = page.locator(".kiosk-summary-card__value");
  await expect(balance).toBeInViewport();
  await expect(balance).toHaveText(amount);
  await expect(page.locator(".kiosk-live-header__identity h1")).toHaveText(name);
}

async function expectSignedOut(page, base) {
  await expect(page).toHaveURL(new RegExp(`${base}login/$`));
  await expect(page.getByLabel("Teilnehmer")).toBeVisible();
  await expect(page.locator(".kiosk-summary-card__value")).toHaveCount(0);
}

for (const [mode, base, timeout] of [
  ["private", "/kiosk/", false],
  ["central", "/central/kiosk/", false],
  ["central", "/central/kiosk/", true],
]) {
  test(`${mode} mobile kiosk balance follows the account after ${timeout ? "timeout" : "logout"} and switch`, { tag: "@cross-browser" }, async ({ page }, testInfo) => {
    seedBalanceScenario(testInfo);
    if (timeout) await page.clock.install();
    await page.setViewportSize({ width: 390, height: 844 });
    await openKiosk(page, `${base}login/`);
    await loginAs(page, "Ada");
    await expect(page).toHaveURL(new RegExp(`${base}$`));
    await expectBalance(page, "Ada Balance", "+7,66 €");

    const logout = page.getByRole("button", { name: "Abmelden", exact: true });
    if (timeout) {
      await expect(page.locator("[data-kiosk-countdown-root]")).toHaveAttribute("data-timeout-ms", "120000");
      await page.clock.fastForward(120_000);
    } else {
      await logout.click();
    }
    await expectSignedOut(page, base);
    await page.goBack();
    await expectSignedOut(page, base);

    await loginAs(page, "Ben");
    await expect(page).toHaveURL(new RegExp(`${base}$`));
    await expectBalance(page, "Ben Balance", "-56,78 €");
    await expect(page.getByText("+7,66 €", { exact: true })).toHaveCount(0);
    await logout.click();
    await expectSignedOut(page, base);
    await page.goBack();
    await expectSignedOut(page, base);
  });
}

for (const [mode, base] of [
  ["private", "/kiosk/"],
  ["central", "/central/kiosk/"],
]) {
  test(`${mode} mobile kiosk keeps signed-in balance on Back navigation`, { tag: "@cross-browser" }, async ({ page }, testInfo) => {
    seedBalanceScenario(testInfo);
    await page.setViewportSize({ width: 390, height: 844 });
    await openKiosk(page, `${base}login/`);
    await loginAs(page, "Ada");
    await expect(page).toHaveURL(new RegExp(`${base}$`));
    await expectBalance(page, "Ada Balance", "+7,66 €");

    const shiftsResponse = await page.goto(`${base}shifts/`);
    expect(shiftsResponse?.status()).toBe(200);
    await expect(page).toHaveURL(new RegExp(`${base}shifts/$`));

    await page.goBack();
    await expect(page).toHaveURL(new RegExp(`${base}$`));
    await expectBalance(page, "Ada Balance", "+7,66 €");
  });
}
