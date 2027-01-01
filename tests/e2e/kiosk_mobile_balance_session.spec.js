const { runDjangoShell, expect, expectForcedDialogFocus, test, waitForPageFonts } = require("./fixtures");
const { KIOSK_ACCESS_PIN, openKiosk } = require("./kioskAccess");

const participantPin = "246810";

function seedBalanceScenario(testInfo, { disableShifts = false } = {}) {
  runDjangoShell(testInfo.workerIndex, `
import os
from datetime import timedelta
from decimal import Decimal
from django.utils import timezone
from billing.models import Camp, CampFeatureOverride, CampKioskAccess, Charge, Participant, ParticipantPin, Payment

today = timezone.localdate()
camp = Camp.objects.create(name=os.environ["E2E_CAMP_NAME"], year=today.year,
                           starts_on=today, ends_on=today + timedelta(days=2), is_active=True)
if os.environ["E2E_DISABLE_SHIFTS"] == "1":
    CampFeatureOverride.objects.create(camp=camp, feature_id="shifts", enabled=False)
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
    E2E_DISABLE_SHIFTS: disableShifts ? "1" : "0",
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

// Observe the original logout POST status before the navigation worker follows its redirect.
const directPostTest = test.extend({ serviceWorkers: "block" });

directPostTest("central kiosk denial cannot restart logout after an identity change in another tab", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  seedBalanceScenario(testInfo, { disableShifts: true });
  const base = "/central/kiosk/";
  const start = new Date();
  await page.clock.install({ time: start });
  await openKiosk(page, base + "login/");
  await loginAs(page, "Ada");
  await expectBalance(page, "Ada Balance", "+7,66 €");
  await page.clock.pauseAt(new Date(start.getTime() + 60_000));
  expect((await page.goto(base + "shifts/")).status()).toBe(403);
  const countdown = page.locator("[data-kiosk-countdown]");
  await expect(countdown).toHaveText("02:00");
  const posts = [];
  page.on("response", response => {
    if (response.request().method() === "POST") posts.push([new URL(response.url()).pathname, response.status()]);
  });

  const current = await page.context().newPage();
  await current.goto(base);
  await expectBalance(current, "Ada Balance", "+7,66 €");
  await current.getByRole("button", { name: "Abmelden", exact: true }).click();
  await expectSignedOut(current, base);
  await loginAs(current, "Ben");
  await expectBalance(current, "Ben Balance", "-56,78 €");

  // Both tabs share the clock. Keep Ben active while Ada's original timer expires.
  const activeMinute = async () => {
    await current.keyboard.press("Tab");
    await page.clock.fastForward(60_000);
    await expect(current.locator("[data-kiosk-countdown]")).toHaveText("01:00");
  };
  await activeMinute();
  await expect(countdown).toHaveText("01:00");
  await activeMinute();
  await expect(page.getByRole("heading", { name: "Formular erneut öffnen" })).toBeVisible();
  await page.waitForLoadState("load");
  expect(posts).toEqual([[base + "logout/", 403]]);

  // A second full interval must not submit a fresh token from the 403 response.
  await activeMinute();
  await activeMinute();
  await current.reload();
  expect(posts).toEqual([[base + "logout/", 403]]);
  await expectBalance(current, "Ben Balance", "-56,78 €");
  await expect(countdown).toHaveCount(0);
  await expect(page.locator("#kiosk-logout-form")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Abmelden", exact: true })).toHaveCount(0);
  await current.close();
  const back = page.getByRole("link", { name: "Zurück zum Kiosk" });
  await expect(back).toHaveAttribute("href", base);
  await back.click();
  await expectBalance(page, "Ben Balance", "-56,78 €");

  // A fresh denial must still time out the current kiosk identity at 120 seconds.
  expect((await page.goto(base + "shifts/")).status()).toBe(403);
  await page.clock.fastForward(119_000);
  await expect(countdown).toHaveText("00:01");
  await page.clock.fastForward(1_000);
  await expectSignedOut(page, base);
  expect(posts).toEqual([[base + "logout/", 403], [base + "logout/", 302]]);
});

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

function seedLinkedKiosk(info, nights = 4) {
  return JSON.parse(runDjangoShell(info.workerIndex, `
import json, os
from datetime import timedelta
from decimal import Decimal
from django.utils import timezone
from billing.models import (Camp, CampKioskAccess, Charge, KioskActionAuditLog, MealSignup, Participant,
                            ParticipantBookingLink, ParticipantFamilyMember, ParticipantPin, Payment)
from billing.services import create_kiosk_action_audit_log, kiosk_charge_audit_snapshot
today = timezone.localdate()
camp = Camp.objects.create(name=f"Sommerlager am Sonnenufer {Camp.objects.count()}", year=today.year, starts_on=today,
                           ends_on=today + timedelta(days=int(os.environ["E2E_NIGHTS"])),
                           is_active=True, show_kiosk_invoices=True)
access = CampKioskAccess(camp=camp)
access.set_pin(os.environ["E2E_ACCESS_PIN"])
access.save()
actor = Participant.objects.create(camp=camp, first_name="Ada", last_name="Sonnenwiesenhausen")
partner = Participant.objects.create(camp=camp, first_name="Nico", last_name="Wiesenhafenbeispiel")
child = ParticipantFamilyMember.objects.create(guardian=partner, first_name="Leni",
                                                 last_name="Wiesenhafenbeispiel", role="child")
link = ParticipantBookingLink.objects.create(inviter=actor, invitee=partner, status=ParticipantBookingLink.Status.ACCEPTED)
pin, _ = ParticipantPin.objects.get_or_create(participant=actor)
pin.set_pin(os.environ["E2E_PERSON_PIN"])
pin.save()
day = today + timedelta(days=1)
MealSignup.objects.create(participant=partner, family_member=child, meal=MealSignup.Meal.DINNER,
                          variant=MealSignup.Variant.VEGAN_CHILD, meal_date=day)
for person, member in ((actor, None), (partner, child)):
    charge = Charge.objects.create(participant=person, family_member=member, kiosk_booked_by=actor,
                          description="Apfelschorle (Kiosk)" + (" für " + child.full_name if member else ""),
                          position_report_description="Apfelschorle (Kiosk)", kind=Charge.Kind.DRINK,
                          unit_price=Decimal("1.50"), quantity=2, occurred_on=today)
    if member:
        create_kiosk_action_audit_log(
            camp=camp, actor_participant=actor, target_participant=person, target_family_member=child,
            booking_link=link, charge=charge, action=KioskActionAuditLog.Action.QUICK_BOOKED,
            description="Schnellbuchung erstellt.", after=kiosk_charge_audit_snapshot(charge))
Payment.objects.create(participant=actor, amount=Decimal("10.00"), paid_on=today, method="synthetisch")
print(json.dumps(dict(camp=camp.pk, actor=actor.full_name, partner=partner.full_name,
                      child=child.full_name, day=day.isoformat())))
`, { E2E_NIGHTS: String(nights), E2E_ACCESS_PIN: KIOSK_ACCESS_PIN, E2E_PERSON_PIN: participantPin }));
}

async function signInToLinkedKiosk(page, base, records) {
  await openKiosk(page, base + "login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: records.actor });
  await page.getByLabel("PIN:", { exact: true }).fill(participantPin);
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page.locator(".kiosk-live-header__identity h1")).toHaveText(records.actor);
  await waitForPageFonts(page, base);
}

function checkLinkedBalances(info, records, cancelled) {
  runDjangoShell(info.workerIndex, `
import os
from decimal import Decimal
from billing.models import Charge, KioskActionAuditLog, Participant
from billing.services import participant_kiosk_summary
people = Participant.objects.filter(camp_id=os.environ["E2E_CAMP"])
actor, partner = people.get(first_name="Ada"), people.get(first_name="Nico")
charges = Charge.objects.filter(participant__in=people)
own, linked = charges.get(participant=actor), charges.get(participant=partner)
cancelled = os.environ["E2E_CANCELLED"] == "yes"
assert charges.count() == 2 and own.deleted_at is None
assert (linked.deleted_at is not None) == cancelled
assert participant_kiosk_summary(actor)["balance"] == Decimal("-7.00")
assert participant_kiosk_summary(partner)["balance"] == Decimal("0.00" if cancelled else "3.00")
logs = KioskActionAuditLog.objects.filter(camp=actor.camp)
booking = logs.get(action=KioskActionAuditLog.Action.QUICK_BOOKED)
assert booking.charge == linked and booking.target_family_member == linked.family_member
assert logs.count() == 1 + int(cancelled)
if cancelled:
    log = logs.get(action=KioskActionAuditLog.Action.QUICK_CANCELLED)
    assert log.charge == linked and log.actor_participant == actor and log.target_participant == partner
    assert log.target_family_member == linked.family_member and log.booking_link == booking.booking_link
    assert log.before["deleted_at"] is None and log.after["deleted_at"] is not None
`, { E2E_CAMP: String(records.camp), E2E_CANCELLED: cancelled ? "yes" : "no" });
}

async function expectTouchTargets(dialog) {
  const sizes = await dialog.locator("button:visible").evaluateAll(buttons => buttons.map(button => {
    const rect = button.getBoundingClientRect();
    return Math.min(rect.width, rect.height);
  }));
  expect(sizes.length).toBeGreaterThan(0);
  expect(Math.min(...sizes)).toBeGreaterThanOrEqual(44);
}

async function expectReadableRows(dialog) {
  await expect(dialog.getByRole("button", { name: "Schließen" }).locator("svg")).toBeVisible();
  await expectTouchTargets(dialog);
  const rows = dialog.locator(".quick-booking-row__meta");
  await expect(rows).toHaveCount(2);
  for (const row of await rows.all()) {
    await expect(row.locator("dt")).toHaveText(["Konto", "Menge", "Einzelpreis", "Summe"]);
    expect(await row.evaluate(dl => {
      const cells = [...dl.children];
      const [account, ...numbers] = cells.map(cell => cell.getBoundingClientRect());
      return numbers.every(box => box.top >= account.bottom) &&
        [...dl.querySelectorAll("dt, dd")].every(field => field.scrollWidth <= field.clientWidth + 1);
    })).toBe(true);
  }
}

test.describe("linked accounts", () => {
  test.use({ hasTouch: true });

  for (const base of ["/kiosk/", "/central/kiosk/"]) {
    test(`${base} playful category icons supplement readable labels and retain touch targets`, { tag: "@cross-browser" }, async ({ page }, info) => {
      const records = seedLinkedKiosk(info);
      await page.setViewportSize({ width: 390, height: 844 });
      await signInToLinkedKiosk(page, base, records);
      for (const [category, label] of [["food", "Verpflegung buchen"], ["drinks", "Getränk buchen"]]) {
        const card = page.locator(`[data-kiosk-card="${category}"]`);
        await expect(card.getByRole("heading", { name: label, exact: true })).toBeVisible();
        await expect(card.locator('.kiosk-emoji[aria-hidden="true"]')).toHaveText(/\p{Extended_Pictographic}/u);
      }
      const nav = page.locator(".kiosk-mobile-bottom-nav");
      const privateMode = base === "/kiosk/";
      await expect(nav).toHaveCount(privateMode ? 1 : 0);
      const opener = privateMode ? nav.getByRole("link", { name: "Mehr", exact: true }) : page.locator("[data-open-kiosk-menu]");
      if (privateMode) {
        await expect(nav.getByRole("link", { name: "Kiosk", exact: true })).toHaveAttribute("aria-current", "page");
        await expect(nav.getByRole("link", { name: "Essen", exact: true }).locator(".kiosk-emoji")).toBeVisible();
      }
      await opener.tap();
      const menu = page.locator("#kiosk-menu-dialog:modal");
      const activity = menu.getByRole("link", { name: /^Partner & Aktivitäten/ });
      await expect(activity.locator('.kiosk-emoji[aria-hidden="true"]')).toBeVisible();
      await expectTouchTargets(menu);
      await page.keyboard.press("Escape");
      await expect(opener).toBeFocused();
    });

    test(`${base} meal status and quick cancellation identify the child and paying account`, { tag: "@cross-browser" }, async ({ page }, info) => {
      const records = seedLinkedKiosk(info);
      await page.setViewportSize({ width: 390, height: 844 });
      await signInToLinkedKiosk(page, base, records);
      await page.locator('[data-dialog-target="meal-calendar-dialog"]:visible').first().tap();
      const day = page.locator("#meal-day-detail-" + records.day + ":modal");
      const dayButton = page.locator('[data-open-meal-day-detail="meal-day-detail-' + records.day + '"]');
      await dayButton.tap();
      await expect(day.locator("h2")).toBeFocused();
      await expect(day.locator(".dialog-heading")).toContainText(/Eigenes Konto.*Ungebucht/s);
      await expect(day.locator(".dialog-heading")).toContainText(/Verknüpft.*1 Buchung/s);
      await expect(day).toContainText(records.child);
      await expectTouchTargets(day);
      await page.setViewportSize({ width: 1024, height: 768 });
      await expectTouchTargets(day);
      await page.setViewportSize({ width: 390, height: 844 });
      await page.keyboard.press("Escape");
      await expect(page.locator("#meal-calendar-dialog:modal")).toBeVisible();
      await expect(dayButton).toBeFocused();
      await page.keyboard.press("Escape");
      await page.locator('[data-open-kiosk-menu]:visible,a[href$="#menu"]:visible').first().tap();
      await page.locator('#kiosk-menu-dialog [data-dialog-target="quick-bookings-dialog"]').tap();
      const list = page.locator("#quick-bookings-dialog");
      await expect(list).toBeVisible();
      await expect(list.locator("h2")).toBeFocused();
      await page.keyboard.press("Tab");
      const close = list.getByRole("button", { name: "Schließen" });
      await expect(close).toBeFocused();
      await expect(close).toHaveCSS("outline-style", "solid");
      for (const width of [1280, 1024, 390, 369, 368, 320]) {
        await page.setViewportSize({ width, height: width === 1024 ? 768 : 884 });
        await expectReadableRows(list);
      }

      const cancelOn = name => list.locator(".quick-booking-row").filter({ hasText: name })
        .getByRole("button", { name: "Stornieren" });
      const confirm = page.getByRole("dialog", { name: "Schnellbuchung stornieren" });
      checkLinkedBalances(info, records, false);
      for (const [target, account] of [[records.actor, records.actor], [records.child, records.partner]]) {
        await expect(cancelOn(account)).toHaveAccessibleDescription(new RegExp(account));
        await cancelOn(account).tap();
        await expect(confirm.locator("dt")).toHaveText(["Gebucht für", "Zahlungskonto", "Artikel", "Menge", "Betrag"]);
        await expect(confirm.locator("dd")).toHaveText([target, account, "Apfelschorle (Kiosk)", "2", "3,00 €"]);
        await expect(confirm).toContainText("aus der Abrechnung von " + account + " entfernt");
        await expectTouchTargets(confirm);
        await page.setViewportSize({ width: 1024, height: 768 });
        await expectTouchTargets(confirm);
        await page.setViewportSize({ width: 320, height: 884 });
        await confirm.getByRole("button", { name: "Abbrechen" }).tap();
        await expect(cancelOn(account)).toBeFocused();
      }
      checkLinkedBalances(info, records, false);
      await cancelOn(records.partner).press("Enter");
      await expect(confirm.locator("dd").first()).toHaveText(records.child);
      await confirm.getByRole("button", { name: "Jetzt stornieren" }).tap();
      await expect(page.getByText("Buchung wurde storniert.")).toBeVisible();
      checkLinkedBalances(info, records, true);
    });
  }
  test("Mehr returns to the visible navigation after changing pages and scrolling", { tag: "@cross-browser" }, async ({ page }, info) => {
    await page.setViewportSize({ width: 568, height: 320 });
    await signInToLinkedKiosk(page, "/kiosk/", seedLinkedKiosk(info));
    const nav = page.getByRole("navigation", { name: "Mobile Navigation" });
    await nav.getByRole("link", { name: "Dienste" }).tap();
    await waitForPageFonts(page, "**/kiosk/shifts/");
    const more = nav.getByRole("link", { name: "Mehr" });
    await more.press("Enter");
    const menu = page.locator("#kiosk-menu-dialog:modal");
    await expect(menu.getByRole("heading", { name: "Weitere Bereiche" })).toBeFocused();
    const close = menu.getByRole("button", { name: "Schließen" });
    await page.keyboard.press("Tab");
    await expectForcedDialogFocus(close);
    const start = await close.boundingBox();
    const list = menu.locator(".kiosk-menu");
    await list.locator(".kiosk-menu__item:visible").last().scrollIntoViewIfNeeded();
    expect(await list.evaluate(element => element.scrollTop)).toBeGreaterThan(0);
    expect(await close.boundingBox()).toEqual(start);
    await close.tap();
    await expect(more).toBeFocused();
    await expect(page).not.toHaveURL(/#menu$/);
    await more.tap();
    await expect(menu).toBeVisible();
    expect(await list.evaluate(element => element.scrollTop)).toBe(0);
    await page.keyboard.press("Escape");
    await expect(more).toBeFocused();
  });

  test("donation dialog keeps a compact width and accessible actions without booking", { tag: "@cross-browser" }, async ({ page }, info) => {
    const records = seedLinkedKiosk(info);
    await signInToLinkedKiosk(page, "/kiosk/", records);
    const posts = [];
    page.on("request", request => {
      if (request.method() === "POST") posts.push(new URL(request.url()).pathname);
    });
    const trigger = page.getByRole("button", { name: "Spenden", exact: true });
    const dialog = page.locator("#donate-dialog:modal");
    for (const [width, height, reducedMotion, dismiss] of [
      [1440, 960, "no-preference", "Schließen"],
      [390, 844, "reduce", "Abbrechen"],
    ]) {
      await page.setViewportSize({ width, height });
      await page.emulateMedia({ reducedMotion });
      await trigger.tap();
      await expect(dialog.getByRole("heading", { name: "Spenden", exact: true })).toBeFocused();
      expect((await dialog.boundingBox()).width).toBeLessThanOrEqual(560);
      for (const label of ["Schließen", "Abbrechen", "Spenden eintragen"]) {
        const target = await dialog.getByRole("button", { name: label, exact: true }).boundingBox();
        expect(target.width).toBeGreaterThanOrEqual(44);
        expect(target.height).toBeGreaterThanOrEqual(44);
      }
      await dialog.getByRole("button", { name: dismiss, exact: true }).tap();
      await expect(dialog).toHaveCount(0);
      await expect(trigger).toBeFocused();
    }
    expect(posts).toEqual([]);
    checkLinkedBalances(info, records, false);
  });

  for (const base of ["/kiosk/", "/central/kiosk/"]) {
    test(`${base} dinner calendar and step headings stay in reach`, { tag: "@cross-browser" }, async ({ page }, info) => {
      const records = seedLinkedKiosk(info, 14);
      runDjangoShell(info.workerIndex, `
from billing.forms import MealStandardPricesForm
from billing.models import Camp, MealSignup, Participant
from django.utils import timezone
camp = Camp.objects.get(pk=${records.camp})
prices = MealStandardPricesForm({"breakfast_adult_price": "5.00", "dinner_adult_price": "7.00"}, camp=camp)
assert prices.is_valid()
prices.save()
MealSignup.objects.create(participant=Participant.objects.get(camp=camp, first_name="Ada"), meal=MealSignup.Meal.DINNER,
                          variant=MealSignup.Variant.NORMAL, meal_date="${records.day}",
                          status=MealSignup.Status.RETRACTED, retracted_at=timezone.now())
`);
      await page.setViewportSize({ width: 390, height: 844 });
      await signInToLinkedKiosk(page, base, records);
      const calendar = page.locator("#meal-calendar-dialog:modal");
      const nav = page.locator(".kiosk-mobile-bottom-nav");
      if (base === "/kiosk/") {
        // The same calendar can be opened from a card or the bottom bar.
        const dinnerLink = nav.locator('a[href$="#essen"]');
        await dinnerLink.tap();
        await expect(calendar.locator("h2")).toBeFocused();
        const box = await dinnerLink.boundingBox();
        const bounds = await calendar.boundingBox();
        expect(bounds.y + bounds.height).toBeLessThanOrEqual(box.y);
        // The visible navigation is behind the native backdrop.
        await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2);
        await expect(calendar).toBeHidden();
        await expect(dinnerLink).toBeFocused();
        await expect(page).not.toHaveURL(/#essen$/);
      }
      await page.locator('[data-dialog-target="meal-calendar-dialog"]:visible').first().tap();
      await expect(calendar.locator("h2")).toBeFocused();
      const frame = await calendar.boundingBox();
      expect(frame.y).toBeGreaterThanOrEqual(8);
      const bottom = base === "/kiosk/" ? (await nav.boundingBox()).y : 844;
      expect(frame.y + frame.height).toBeLessThanOrEqual(bottom);
      const days = calendar.locator("[data-open-meal-day-detail]");
      await expect(days).toHaveCount(15);
      const status = days.nth(1).locator(".meal-status-day__state");
      await expect(status).toContainText("Zurückgenommen");
      expect(await status.evaluate(node => {
        const range = document.createRange();
        range.setStart(node.firstChild, node.firstChild.textContent.indexOf("Zurückgenommen"));
        range.setEnd(node.firstChild, node.firstChild.length);
        return range.getClientRects().length;
      })).toBe(1);
      const close = calendar.getByRole("button", { name: "Schließen" });
      await page.keyboard.press("Tab");
      await expectForcedDialogFocus(close);
      const first = await close.boundingBox();
      for (const item of [days.first(), days.last()]) {
        await item.scrollIntoViewIfNeeded();
        await expect(item).toBeInViewport({ ratio: 1 });
        expect(await close.boundingBox()).toEqual(first);
      }
      await calendar.getByRole("button", { name: "Essen buchen" }).click();
      const meal = page.locator("#meal-dialog:modal");
      await meal.locator("[data-meal-date-checkbox]:enabled").last().check();
      await meal.getByRole("button", { name: "Weiter" }).click();
      const body = meal.locator(".kiosk-edit-dialog__body");
      await expect(meal.locator("#meal-persons-title")).toBeFocused();
      expect(await body.evaluate(panel => panel.scrollTop)).toBe(0);
      await meal.getByRole("button", { name: "Zurück" }).click();
      await expect(meal.locator("#meal-dialog-title")).toBeFocused();
      expect(await body.evaluate(panel => panel.scrollTop)).toBe(0);
      await expect(meal.locator("[data-meal-date-checkbox]:checked")).toHaveCount(1);
    });
  }

});

test.describe("central kiosk in a long dialog", () => {
  test.use({ hasTouch: true, viewport: { width: 1024, height: 768 } });

  test("the clock leaves the PIN editor heading and scroll area reachable in landscape", { tag: "@cross-browser" }, async ({ page }, info) => {
    await signInToLinkedKiosk(page, "/central/kiosk/", seedLinkedKiosk(info));
    await page.setViewportSize({ width: 844, height: 390 });
    await page.locator("[data-open-kiosk-menu]:visible").tap();
    await page.locator('#kiosk-menu-dialog [data-dialog-target="pin-change-dialog"]').tap();
    const editor = page.locator("#pin-change-dialog:modal");
    const timer = editor.locator("[data-kiosk-countdown-root]");
    await expect(timer).toBeInViewport({ ratio: 1 });
    await expectTouchTargets(editor);
    const heading = await editor.locator(".dialog-heading__meta").boundingBox();
    const body = await editor.locator(".kiosk-edit-dialog__body").boundingBox();
    expect(body.y).toBeGreaterThanOrEqual(heading.y + heading.height);
    const save = editor.locator('button[type="submit"]');
    await save.scrollIntoViewIfNeeded();
    await expect(save).toBeInViewport({ ratio: 1 });
    await expect(timer).toBeInViewport({ ratio: 1 });
    await page.setViewportSize({ width: 1280, height: 1024 });
    await expectTouchTargets(editor);
    await page.keyboard.press("Escape");
    await expect(page.locator("#kiosk-menu-dialog:modal [data-kiosk-countdown-root]")).toBeVisible();
  });

  test("real input resets the deadline, dialog movement and clock updates do not", { tag: "@cross-browser" }, async ({ page }, info) => {
    const records = seedLinkedKiosk(info, 11);
    const base = "/central/kiosk/";
    const start = new Date();
    await page.clock.install({ time: start });
    await signInToLinkedKiosk(page, base, records);
    await page.clock.pauseAt(new Date(start.getTime() + 60_000));
    await page.locator("[data-open-checkin-dialog]").tap();
    await page.clock.runFor(50);
    const checkin = page.locator("#checkin-dialog");
    await expect(checkin).toBeVisible();
    const clock = page.locator("[data-kiosk-countdown]");
    await expectTouchTargets(checkin);
    const live = page.locator("[data-kiosk-countdown-announcer]");
    await expect(live).toHaveCount(1);
    await live.evaluate(node => {
      window.warnings = [];
      new MutationObserver(() => {
        if (node.textContent) window.warnings.push(node.textContent);
      }).observe(node, { childList: true });
    });
    const rect = await checkin.boundingBox();
    await page.mouse.move(rect.x + rect.width / 2, rect.y + rect.height / 2);
    await page.clock.fastForward(90_000);
    const warning = checkin.locator("[data-kiosk-countdown-root].is-urgent");
    await expect(warning).toContainText("Abmeldung in 00:30");
    await expect(checkin.getByRole("status")).toContainText("in 30 Sekunden");
    await page.mouse.wheel(0, 250);
    const content = checkin.locator(".dialog-body");
    await expect.poll(() => content.evaluate(body => body.scrollTop)).toBeGreaterThan(0);
    expect(await checkin.evaluate(dialog => dialog.scrollTop)).toBe(0);
    await expect(clock).toHaveText("02:00");
    await expect(warning).toBeHidden();
    await expect(checkin.locator("[data-kiosk-countdown-root]")).toContainText("Abmeldung in 02:00");
    await expect(live).toBeEmpty();
    await page.clock.fastForward(110_000);
    await expect(warning).toBeInViewport({ ratio: 1 });
    await expect(warning).toContainText("Abmeldung in 00:10");
    await page.touchscreen.tap(rect.x + 8, rect.y + 100);
    await expect(clock).toHaveText("02:00");
    await page.clock.fastForward(92_000);
    await page.keyboard.press("Tab");
    await expect(clock).toHaveText("02:00");

    await page.clock.fastForward(90_000);
    await expect(warning).toBeInViewport({ ratio: 1 });
    await content.evaluate(body => {
      body.querySelector('form[method="post"] button[type="submit"]').focus();
      body.scrollTop = body.scrollHeight;
      body.dispatchEvent(new WheelEvent("wheel", { deltaY: 2, bubbles: true }));
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.clock.fastForward(5_000);
    await expect(clock).toHaveText("00:25");
    await expect(checkin.getByRole("button", { name: "Schließen" })).toBeInViewport({ ratio: 1 });
    await expect(warning).toBeInViewport({ ratio: 1 });
    // Move to a second native modal without user input between warning levels.
    await checkin.evaluate(dialog => new Promise(resolve => {
      // Native close queues the transition frame independently of the paused clock.
      dialog.addEventListener("close", () => resolve(), { once: true });
      window.kioskDialogs.open(document.getElementById("summary-dialog"), dialog.querySelector("button"));
    }));
    await page.clock.runFor(100);
    const bill = page.locator("#summary-dialog:modal");
    await expect(bill.locator("[data-kiosk-countdown-root].is-urgent")).toContainText("00:25");
    await page.clock.fastForward(14_900);
    await expect(bill.getByRole("status")).toContainText("in 10 Sekunden");
    await expect(bill.locator("[data-kiosk-countdown-root].is-critical")).toBeInViewport({ ratio: 1 });
    await page.clock.fastForward(9_000);
    await expect(clock).toHaveText("00:01");
    expect(await page.evaluate(() => window.warnings.map(text => text.match(/\d+/)[0]))).toEqual(["30", "10", "28", "30", "10"]);
    await page.clock.fastForward(1_000);
    await expectSignedOut(page, base);
    await page.goBack();
    await expectSignedOut(page, base);
    await expect(page.locator("#checkin-dialog, #summary-dialog")).toHaveCount(0);
  });
});

for (const base of ["/kiosk/", "/central/kiosk/"]) {
  test(`${base} long account header and invoice keep names and amounts together`, { tag: "@cross-browser" }, async ({ page }, info) => {
    const records = seedLinkedKiosk(info);
    runDjangoShell(info.workerIndex, `
import os
from decimal import Decimal
from django.utils import timezone
from billing.models import Charge, Participant, Payment
actor = Participant.objects.get(camp_id=os.environ["E2E_CAMP"], first_name="Ada")
amount = Decimal("24691.34")
Charge.objects.create(participant=actor, kind=Charge.Kind.OTHER, description="Ausflug " + "Eichenwald" * 12,
                      unit_price=amount, occurred_on=timezone.localdate())
Payment.objects.create(participant=actor, amount=amount, paid_on=timezone.localdate(), method="synthetisch")
`, { E2E_CAMP: String(records.camp) });
    await signInToLinkedKiosk(page, base, records);
    await expect(page.locator(".kiosk-live-home__balance-state")).toHaveText("Guthaben");
    await expect(page.locator(".kiosk-summary-card__value")).toHaveText("+7,00 €");
    const header = page.locator(".kiosk-live-header");
    let previousHeight = Infinity;
    for (const [width, height] of [
      [320, 720], [368, 720], [369, 720], [390, 844], [550, 720], [551, 720],
      [844, 390], [1024, 768], [1280, 1024],
    ]) {
      await page.setViewportSize({ width, height });
      const layout = await header.evaluate(node => {
        const controls = [...node.querySelectorAll("button")].filter(el => el.offsetWidth > 0);
        return {
          height: node.getBoundingClientRect().height,
          overflow: document.documentElement.scrollWidth - innerWidth,
          readable: [...node.querySelectorAll("h1, small")].every(el => el.scrollWidth <= el.clientWidth + 1),
          targets: controls.every(el => {
            const b = el.getBoundingClientRect();
            return b.width >= 44 && b.height >= 44 && el.contains(document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2));
          }),
        };
      });
      expect(layout.overflow, String(width)).toBeLessThanOrEqual(1);
      expect(layout.readable && layout.targets, String(width)).toBe(true);
      expect(layout.height, String(width)).toBeLessThanOrEqual(previousHeight + 1);
      previousHeight = layout.height;
    }
    await page.locator("[data-open-summary-dialog]").click();
    const bill = page.locator("#summary-dialog");
    await expect(bill.locator(".kiosk-dialog-summary__row--total")).toHaveText(/Guthaben\s*\+7,00 €/);
    await expect(bill.locator(".kiosk-dialog-summary__row--separator")).toContainText("24.694,34 €");
    await bill.getByText("Einzelpositionen anzeigen").click();
    await expect(bill.getByRole("row").filter({ hasText: "Eichenwald" }).getByRole("cell").last()).toContainText("24.691,34 €");
    const row = bill.locator("tbody tr").filter({ hasText: "Apfelschorle" });
    await expect(row.locator("td").last()).toContainText("3,00 €");
    for (const width of [1280, 1024, 390, 320]) {
      await page.setViewportSize({ width, height: 768 });
      await expect(bill.getByRole("columnheader")).toHaveCount(5);
      await expect(row.getByRole("cell")).toHaveCount(5);
      expect(await bill.locator(".kiosk-dialog-summary__row > *, tbody td").evaluateAll(
        fields => fields.every(field => field.scrollWidth <= field.clientWidth + 1),
      ), String(width)).toBe(true);
      if (width <= 390) {
        await expect(row.locator("td > span:first-child:visible")).toHaveText(["Menge", "Brutto", "Förderung", "Summe"]);
      }
      await row.locator("td").last().scrollIntoViewIfNeeded();
      expect(await row.evaluate(tr => {
        const table = tr.closest("table");
        table.parentElement.scrollLeft = table.parentElement.scrollWidth;
        table.scrollLeft = table.scrollWidth;
        const dialog = tr.closest("dialog").getBoundingClientRect();
        return [...tr.cells].every(cell => {
          const b = cell.getBoundingClientRect();
          return b.left >= dialog.left && b.right <= dialog.right && cell.scrollWidth <= cell.clientWidth + 1;
        });
      }), String(width)).toBe(true);
    }
  });
}
