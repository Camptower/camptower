const { randomUUID } = require("node:crypto");
const { expect, expectForcedDialogFocus, test: base, runDjangoShell, waitForPageFonts } = require("./fixtures");
const { openCampGroup } = require("./kioskAccess");

// Each worker has its own disposable camp database and admin group.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});

async function openContacts(page, info, { js = true, campName = "Birkenwiese" } = {}) {
  const worker = info.workerIndex;
  const user = "contact-" + randomUUID().slice(0, 8);
  const camp = Number(runDjangoShell(worker, `
from datetime import date, timedelta
from django.utils import timezone
from billing.consent_guardian_access import issue_guardian_access
from billing.models import CampConsentDefinitionVersion, CampFeatureOverride, ConsentGuardianContact, ConsentProfile
from tests.factories import CampFactory, GroupFactory, ParticipantFactory, ParticipantFamilyMemberFactory, UserFactory
admin = UserFactory(username="${user}", password="synthetic-test-42")
admin.groups.add(GroupFactory(name="Admin"))
camp = CampFactory(name="${campName}", year=2026, starts_on=date(2026, 7, 1))
CampFeatureOverride.objects.update_or_create(camp=camp, feature_id="consent", defaults={"enabled": True})
child = ParticipantFactory(camp=camp, first_name="Mika", last_name="Beispiel", birth_date=date(2014, 1, 1))
for name in ["Noa", "Toni"]:
    guardian = ParticipantFactory(camp=camp, first_name=name, last_name="Muster")
    ParticipantFamilyMemberFactory(guardian=guardian, first_name="Mika", last_name="Beispiel")
profile = ConsentProfile.objects.create(participant=child)
contact = ConsentGuardianContact.objects.create(
    profile=profile, name="Kim Probe", email="kim@example.test", status="verified",
    verification_basis="Nachweis geprüft", verified_by=admin, verified_at=timezone.now(),
)
ConsentGuardianContact.objects.create(profile=profile, name="Rene Probe", email="rene@example.test")
definition = CampConsentDefinitionVersion.objects.create(
    camp=camp, key="activity", version=1, kind="declaration", title="Ausflug", text="Nur Testinhalt.",
    target_group="minors", declarant_role="guardian",
)
definition.publish()
issue_guardian_access(contact, definition, expires_at=timezone.now() + timedelta(hours=1))
print(camp.pk)
`));
  const path = `/camps/${camp}/consent/guardians/`;
  await page.goto("/login/");
  await page.locator("#id_username").fill(user);
  await page.locator("#id_password").fill("synthetic-test-42");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await waitForPageFonts(page, "/camps/", js);
  await page.getByRole("link", { name: campName, exact: true }).click();
  await waitForPageFonts(page, `/camps/${camp}/`, js);
  if (js) await openCampGroup(page, "consent");
  else await page.locator('[data-camp-nav-group="consent"] > summary').click();
  await page.getByRole("link", { name: /Elternkontakte zuordnen/ }).click();
  await waitForPageFonts(page, path, js);
  return { camp, path };
}

function stored(info, camp) {
  return JSON.parse(runDjangoShell(info.workerIndex, `
import json
from billing.models import ConsentGuardianContact, ConsentGuardianInvite
from django.db.models import Q
contacts = ConsentGuardianContact.objects.filter(
    Q(profile__participant__camp_id=${camp}) | Q(profile__family_member__guardian__camp_id=${camp})
)
tickets = ConsentGuardianInvite.objects.filter(contact__in=contacts)
print(json.dumps({
    "contacts": list(contacts.values_list("name", "status", "profile__family_member__guardian__first_name")),
    "tickets": [[bool(t.invalidated_at), bool(t.revoked_at)] for t in tickets],
}))
`));
}

const first = ["Kim Probe", "verified", null];
const pending = ["Rene Probe", "pending", null];
const initial = { contacts: [first, pending], tickets: [[false, false]] };
const singleDone = { contacts: [first, pending], tickets: [[true, true]] };
const bothDone = { contacts: [["Kim Probe", "revoked", null], pending], tickets: [[true, true]] };
const kim = page => page.getByRole("article").filter({ hasText: "Kim Probe" });
const ticketButton = page => kim(page).getByRole("button", { name: "Zugang widerrufen", exact: true });
const contactButton = page => kim(page).getByRole("button", { name: "Zuordnung widerrufen", exact: true });

async function target(control) {
  await control.evaluate(el => el.scrollIntoView({ block: "center", behavior: "instant" }));
  const dimensions = await control.evaluate(el => {
    const { left, top, width, height } = el.getBoundingClientRect();
    return [width >= 44, height >= 44, el.contains(document.elementFromPoint(left + width / 2, top + height / 2))];
  });
  expect(dimensions).toEqual([true, true, true]);
}

async function evidence(page, info, name) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
  if (process.env.CAMPTOWER_UI_EVIDENCE) await page.screenshot({ path: info.outputPath(name + ".png") });
}

// Observe the original POST before the navigation worker follows its redirect.
const directPostTest = test.extend({ serviceWorkers: "block" });

directPostTest("name choices are scoped, announced, cleared on edit and selected by keyboard", { tag: "@cross-browser" }, async ({ page }, info) => {
  await page.setViewportSize({ width: 1280, height: 1024 });
  const { camp, path } = await openContacts(page, info);
  const combo = page.getByRole("combobox", { name: "Kind", exact: true });
  const list = page.getByRole("listbox");
  const selected = page.locator("select[name=subject]");
  const posts = [];
  page.on("request", r => {
    if (r.method() === "POST" && r.url().endsWith(path)) posts.push(new URLSearchParams(r.postData()).get("action"));
  });
  await expect(combo).toHaveAttribute("aria-autocomplete", "list");
  await expect(combo).toHaveAttribute("aria-expanded", "false");
  await combo.fill("Mika");
  await expect(combo).toHaveAttribute("aria-expanded", "true");
  await expect(combo).toHaveAttribute("aria-controls", await list.getAttribute("id"));
  await expect(list.getByRole("option")).toHaveCount(3);
  await combo.press("ArrowDown");
  await expect(list.getByRole("option", { selected: true })).toContainText("Teilnehmende Person");
  await combo.press("ArrowDown");
  const current = list.getByRole("option", { selected: true });
  await expect(current).toContainText("Noa Muster");
  await expect(combo).toHaveAttribute("aria-activedescendant", await current.getAttribute("id"));
  await evidence(page, info, "choices-desktop");
  await combo.press("Enter");
  await expect(combo).toHaveValue(/Mika Beispiel.*Noa Muster/);
  await expect(selected).toHaveValue(/^family_member:/);
  await combo.fill("Erfundener Name");
  await expect(selected).toHaveValue("");
  await expect(page.getByRole("status").filter({ hasText: "Keine Treffer" })).toBeVisible();
  await combo.press("Enter");
  await combo.press("Escape");
  await expect(combo).toBeFocused();
  await expect(combo).toHaveAttribute("aria-expanded", "false");
  await expect(combo).not.toHaveAttribute("aria-activedescendant");
  await combo.fill("Mika");
  await combo.press("ArrowUp");
  await combo.press("Enter");
  await expect(combo).toHaveValue(/Toni Muster/);
  await combo.press("Tab");
  await expect(page.getByLabel("Name der Kontaktperson")).toBeFocused();
  expect(posts).toEqual([]);
  await page.getByLabel("Name der Kontaktperson").fill("Sam Test");
  await page.getByRole("button", { name: "Kontakt ungeprüft speichern" }).press("Enter");
  await expect(page.getByRole("article").filter({ hasText: "Sam Test" })).toContainText("Ungeprüft");
  expect(posts).toEqual(["create"]);
  expect(stored(info, camp)).toEqual({ ...initial, contacts: [first, pending, ["Sam Test", "pending", "Toni"]] });
});

test.describe("Mobile guardian contacts", () => {
  test.use({ viewport: { width: 390, height: 884 }, hasTouch: true, colorScheme: "dark" });

  test("touch search, deliberate ticket action and separate assignment action", { tag: "@cross-browser" }, async ({ page }, info) => {
    const { camp, path } = await openContacts(page, info, { campName: "Kiefernwald" });
    const combo = page.getByRole("combobox", { name: "Kind", exact: true });
    await evidence(page, info, "contacts-mobile-dark");
    const open = page.getByRole("button", { name: "Namensliste öffnen" });
    await target(open);
    await open.tap();
    const option = page.getByRole("option", { name: /Mika Beispiel.*Noa Muster/ });
    await target(option);
    await option.tap();
    await expect(combo).toHaveValue(/Noa Muster/);
    const dialog = page.getByRole("dialog");
    const cancel = dialog.getByRole("button", { name: "Abbrechen" });
    const ticket = ticketButton(page);
    const assignment = contactButton(page);
    await target(ticket);
    await evidence(page, info, "actions-mobile-dark");
    await ticket.tap();
    await expect(cancel).toBeFocused();
    await expect(dialog).toContainText("Kim Probe");
    await expect(dialog).toContainText("Mika Beispiel");
    await expect(dialog).toContainText("Ausflug · Version 1");
    await expect(dialog).toContainText("Kiefernwald");
    expect(await dialog.evaluate(el => el.matches(":modal"))).toBe(true);
    await evidence(page, info, "ticket-mobile-dark");
    await dialog.getByRole("button", { name: "Schließen" }).tap();
    await expect(ticket).toBeFocused();
    await assignment.press("Enter");
    await expect(cancel).toBeFocused();
    await expect(dialog).toContainText("Alle Zugänge");
    await page.keyboard.press("Escape");
    await expect(assignment).toBeFocused();
    expect(stored(info, camp)).toEqual(initial);
    await ticket.press("Enter");
    await expect(cancel).toBeFocused();
    const confirm = dialog.getByRole("button", { name: "Zugang jetzt widerrufen" });
    await cancel.press("Tab");
    await expectForcedDialogFocus(confirm);
    await confirm.press("Shift+Tab");
    await expect(cancel).toBeFocused();
    await cancel.press("Enter");
    await expect(ticket).toBeFocused();
    await ticket.tap();
    await target(confirm);
    await confirm.tap();
    await expect(ticket).toHaveCount(0);
    await expect(kim(page)).toContainText("Einmalzugang widerrufen");
    expect(stored(info, camp)).toEqual(singleDone);
    await waitForPageFonts(page, new RegExp(path));
    await target(assignment);
    await assignment.tap();
    await expect(cancel).toBeFocused();
    await evidence(page, info, "assignment-mobile-dark");
    await dialog.getByRole("button", { name: "Zuordnung jetzt widerrufen" }).press("Enter");
    await expect(kim(page)).toContainText("Widerrufen");
    expect(stored(info, camp)).toEqual(bothDone);
  });

  test("a blank review basis keeps the correct card, focus and error together", { tag: "@cross-browser" }, async ({ page }, info) => {
    const { camp, path } = await openContacts(page, info, { campName: "Lindenhain" });
    const card = page.getByRole("article").filter({ hasText: "Rene Probe" });
    const basis = card.getByRole("textbox", { name: "Prüfgrundlage" });
    const verify = card.getByRole("button", { name: "Vertretung bestätigen" });
    await basis.fill("  ");
    const failure = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith(path));
    await verify.press("Enter");
    expect((await failure).status()).toBe(400);
    await expect(basis).toBeFocused();
    await expect(basis).toHaveAccessibleDescription(/Prüfgrundlage ist erforderlich/);
    await expect(basis).toHaveAttribute("aria-invalid", "true");
    await expect(card.getByText(/Prüfgrundlage ist erforderlich/)).toBeInViewport();
    await evidence(page, info, "basis-mobile-dark");
    expect(stored(info, camp)).toEqual(initial);
    await basis.fill("Papierbeleg geprüft");
    await verify.tap();
    await expect(card).toContainText("Papierbeleg geprüft");
    expect(stored(info, camp)).toEqual({ ...initial, contacts: [first, ["Rene Probe", "verified", null]] });
  });
});

test.describe("Guardian contacts without scripts", () => {
  test.use({ javaScriptEnabled: false, viewport: { width: 1280, height: 1024 } });
  test("native list and both separate confirmation steps work without JavaScript", { tag: "@cross-browser" }, async ({ page }, info) => {
    const { camp } = await openContacts(page, info, { js: false, campName: "Tannenwiese" });
    const native = page.getByRole("combobox", { name: "Kind", exact: true });
    await expect(native).toHaveValue("");
    const child = native.getByRole("option", { name: /Mika Beispiel.*Noa Muster/ });
    await native.selectOption({ value: await child.getAttribute("value") });
    await page.getByLabel("Name der Kontaktperson").fill("Sam Test");
    await page.getByLabel("E-Mail-Adresse").fill("sam@example.test");
    await page.getByRole("button", { name: "Kontakt ungeprüft speichern" }).press("Enter");
    await expect(page.getByRole("article").filter({ hasText: "Sam Test" })).toContainText("Ungeprüft");
    const contacts = [first, pending, ["Sam Test", "pending", "Noa"]];
    for (const [trigger, action, before, after] of [
      [ticketButton(page), "Zugang", initial, singleDone],
      [contactButton(page), "Zuordnung", singleDone, bothDone],
    ]) {
      await trigger.press("Enter");
      const cancel = page.getByRole("link", { name: "Abbrechen" });
      await expect(cancel).toBeFocused();
      await expect(page.getByRole("main")).toContainText("Kim Probe");
      await expect(page.getByRole("main")).toContainText("Mika Beispiel");
      await evidence(page, info, "standalone-" + action);
      await cancel.press("Enter");
      await expect(trigger).toBeVisible();
      expect(stored(info, camp)).toEqual({ ...before, contacts });
      await trigger.press("Enter");
      await page.getByRole("button", { name: action + " jetzt widerrufen", exact: true }).press("Enter");
      await expect(trigger).toHaveCount(0);
      expect(stored(info, camp)).toEqual({ ...after, contacts: [after.contacts[0], ...contacts.slice(1)] });
    }
  });
});

test("a renamed child requires a fresh choice and keeps the contact inputs", { tag: "@cross-browser" }, async ({ page }, info) => {
  await page.setViewportSize({ width: 320, height: 568 });
  const { camp, path } = await openContacts(page, info, { campName: "Holunderwiese" });
  const combo = page.getByRole("combobox", { name: "Kind", exact: true });
  const name = page.getByLabel("Name der Kontaktperson");
  const email = page.getByLabel("E-Mail-Adresse");
  await combo.fill("Mika");
  await combo.press("ArrowDown");
  await combo.press("ArrowDown");
  const option = page.getByRole("option", { selected: true });
  await expect(option).toContainText("Noa Muster");
  await expect.poll(() => option.evaluate(el => {
    const { left, width, top, bottom } = el.getBoundingClientRect();
    return [top + 2, bottom - 2].every(y => el.contains(document.elementFromPoint(left + width / 2, y)));
  })).toBe(true);
  await combo.press("ArrowUp");
  await combo.press("Enter");
  await expect(combo).toHaveValue(/Teilnehmende Person/);
  await name.fill("Sam Test");
  await email.fill("sam@example.test");
  runDjangoShell(info.workerIndex, `
from billing.models import Participant
assert Participant.objects.filter(camp_id=${camp}, first_name="Mika").update(first_name="Mira") == 1
`);
  const response = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith(path));
  await page.getByRole("button", { name: "Kontakt ungeprüft speichern" }).click();
  expect((await response).status()).toBe(400);
  await expect(combo).toBeFocused();
  await expect(combo).toHaveAccessibleDescription(/Kind erneut auswählen/);
  await expect(combo).toHaveValue("");
  await expect(name).toHaveValue("Sam Test");
  await expect(email).toHaveValue("sam@example.test");
  await evidence(page, info, "selection-invalid-320");
  await page.setViewportSize({ width: 561, height: 768 });
  const gap = await kim(page).locator("header").evaluate(el =>
    el.getBoundingClientRect().bottom - el.querySelector("p:last-of-type").getBoundingClientRect().bottom
  );
  expect(gap).toBeLessThanOrEqual(16);
  expect(stored(info, camp)).toEqual(initial);

  // Complete the correction through normal service-worker navigation as well.
  await combo.fill("Mira");
  await combo.press("ArrowDown");
  await combo.press("Enter");
  await expect(combo).toHaveValue(/Mira Beispiel.*Teilnehmende Person/);
  await page.getByRole("button", { name: "Kontakt ungeprüft speichern" }).press("Enter");
  await expect(page.getByRole("article").filter({ hasText: "Sam Test" })).toContainText("Mira Beispiel");
  expect(stored(info, camp)).toEqual({ ...initial, contacts: [first, pending, ["Sam Test", "pending", null]] });
});

test("an open assignment decision cannot silently include a different ticket state", { tag: "@cross-browser" }, async ({ page, context }, info) => {
  const { camp, path } = await openContacts(page, info, { campName: "Auenwiese" });
  await contactButton(page).press("Enter");
  await expect(page.getByRole("button", { name: "Abbrechen" })).toBeFocused();
  const other = await context.newPage();
  await other.goto(path);
  await waitForPageFonts(other, path);
  await ticketButton(other).press("Enter");
  await other.getByRole("button", { name: "Zugang jetzt widerrufen" }).press("Enter");
  await expect(kim(other)).toContainText("Einmalzugang widerrufen");
  await waitForPageFonts(other, path);
  await other.close();
  const response = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith(path));
  await page.getByRole("button", { name: "Zuordnung jetzt widerrufen" }).press("Enter");
  expect((await response).status()).toBe(409);
  const reload = page.getByRole("link", { name: "Aktuellen Stand laden" });
  await expect(reload).toBeFocused();
  await evidence(page, info, "assignment-conflict");
  await waitForPageFonts(page, path);
  await reload.press("Enter");
  await expect(kim(page)).toContainText("Einmalzugang widerrufen");
  await expect(kim(page)).toContainText("Bestätigt");
  expect(stored(info, camp)).toEqual(singleDone);
});
