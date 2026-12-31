const { expect, test: base, runDjangoShell } = require("./fixtures");
const { openCampGroup, openKiosk } = require("./kioskAccess");

// Keep the active kiosk camp and pending decisions in a dedicated worker database.
const test = base.extend({
  records: [async ({ djangoServer }, use, worker) => {
    const ids = JSON.parse(runDjangoShell(worker.workerIndex, `
import json
from billing.models import Camp, CampFeatureOverride, DailyShiftTemplate, Expense, Participant, ParticipantFamilyMember
from tests.factories import ExpenseFactory, GroupFactory, ParticipantFactory, UserFactory
user = UserFactory(username="pruefung", password="synthetic-demo-42")
user.groups.add(GroupFactory(name="Bearbeiter"))
camp = Camp.objects.get(name="E2E-Lagerzugang")
for feature in ("meals", "shifts", "expenses"):
    CampFeatureOverride.objects.create(camp=camp, feature_id=feature, enabled=False)
DailyShiftTemplate.objects.create(camp=camp, name="Platzdienst", required_slots=3)
person = ParticipantFactory(camp=camp, first_name="Ada", last_name="Beispiel")
member = ParticipantFamilyMember.objects.create(guardian=person, first_name="Luca", last_name="Beispiel",
                                                role=ParticipantFamilyMember.Role.COMPANION)
ExpenseFactory(participant=person, status=Expense.Status.PENDING, description="Bastelmaterial")
ExpenseFactory(participant=person, status=Expense.Status.PENDING, description="Farben")
first = ParticipantFactory(camp=camp, first_name="Erste", last_name="Anfrage", status=Participant.Status.PENDING_APPROVAL)
pending = ParticipantFactory(camp=camp, first_name="Ella", last_name="Beispiel", email="privat@example.test",
                             status=Participant.Status.PENDING_APPROVAL)
for p in (person, first, pending):
    p.pin.set_pin("2468")
    p.pin.save()
print(json.dumps(dict(camp=camp.pk, person=person.pk, member=member.pk, pending=pending.pk)))
`));
    await use(ids);
  }, { scope: "worker" }],
});

// Inspect actual POST responses including redirects, independent of the offline worker.
test.use({ serviceWorkers: "block", hasTouch: true });

async function loginEditor(page) {
  await page.goto("/login/");
  await page.locator("#id_username").fill("pruefung@example.test");
  await page.locator("#id_password").fill("synthetic-demo-42");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/$/);
}

async function editor(page, group, suffix) {
  await loginEditor(page);
  await page.getByRole("link", { name: "E2E-Lagerzugang", exact: true }).click();
  await openCampGroup(page, group);
  await page.locator(`#admin-sidebar-items [data-camp-nav-group="${group}"] a[href$="${suffix}"]`).click();
  const posts = [];
  page.on("response", response => {
    if (response.request().method() === "POST") posts.push(response.status());
  });
  // Before deferred handlers run, Enter can follow the full-page fallback instead of opening the dialog.
  await page.waitForLoadState("domcontentloaded");
  return posts;
}

async function mobile(page) {
  await page.setViewportSize({ width: 390, height: 884 });
  await page.emulateMedia({ colorScheme: "dark" });
}

async function touchTarget(locator) {
  await locator.evaluate(el => el.scrollIntoView({ block: "center", behavior: "instant" }));
  const target = await locator.evaluate(el => {
    const r = el.getBoundingClientRect();
    const hit = y => el.contains(document.elementFromPoint(r.left + r.width / 2, y));
    return { width: r.width, height: r.height, hits: [r.top + 2, r.top + r.height / 2, r.bottom - 2].map(hit) };
  });
  expect(target.width).toBeGreaterThanOrEqual(44);
  expect(target.height).toBeGreaterThanOrEqual(44);
  expect(target.hits).toEqual([true, true, true]);
  await locator.tap();
}

test("Dienstvorlagen halten Fehler, Eingaben und Ziel beim Anlegen und Bearbeiten", { tag: "@cross-browser" }, async ({ page, records }) => {
  await mobile(page);
  const posts = await editor(page, "shifts", "/shifts/");
  await page.getByRole("link", { name: "Vorlagen", exact: true }).click();
  for (const [action, name] of [["Vorlage anlegen", "Frühdienst"], ["Bearbeiten", "Abenddienst"]]) {
    const trigger = action === "Bearbeiten" ? page.locator("tr").filter({ hasText: "Platzdienst" }) : page;
    await trigger.getByRole("button", { name: action }).tap();
    const dialog = page.locator("#template-dialog:modal");
    await dialog.locator("[name=name]").fill("   ");
    await dialog.locator("[name=required_slots]").fill("2");
    await dialog.locator("[name=description]").fill("Material vorbereiten");
    await dialog.getByLabel("Startzeit").fill("08:00");
    await dialog.getByRole("button", { name: "Speichern" }).press("Enter");
    await expect(dialog.locator("[name=name]")).toBeFocused();
    await expect(dialog.locator(".errorlist")).toBeVisible();
    await expect(dialog.locator("[name=description]")).toHaveValue("Material vorbereiten");
    await expect(dialog.getByLabel("Startzeit")).toHaveValue("08:00");
    await dialog.locator("[name=name]").fill(name);
    await page.keyboard.press("Tab");
    await expect(dialog.locator("[name=required_slots]")).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.getByText(name, { exact: true })).toBeVisible();
  }
  expect(posts).toEqual([422, 302, 422, 302]);
  await page.reload();
  await expect(page.locator("tbody tr")).toHaveCount(2);
  await expect(page.getByText("Abenddienst", { exact: true })).toBeVisible();
  await expect(page.getByText("Frühdienst", { exact: true })).toBeVisible();
});

test("Auslage lehnt erst nach Korrektur ab und verwechselt keine Anträge", { tag: "@cross-browser" }, async ({ page, records }) => {
  await mobile(page);
  const posts = await editor(page, "finance", "/expenses/");
  const target = page.locator('[data-expense-desc="Bastelmaterial"]');
  const dialog = page.locator("#reject-dialog:modal");
  await target.tap();
  await dialog.getByLabel(/Begründung/).fill("   ");
  await dialog.getByRole("button", { name: "Antrag endgültig ablehnen" }).press("Enter");
  await expect(dialog.locator(".errorlist")).toHaveText("Bitte gib eine Begründung an.");
  await expect(dialog.getByLabel(/Begründung/)).toBeFocused();
  await expect(dialog).toContainText("Bastelmaterial");
  await page.keyboard.press("Escape");
  await expect(target).toBeFocused();
  await page.locator('[data-expense-desc="Farben"]').tap();
  await expect(dialog.locator(".errorlist")).toHaveCount(0);
  await expect(dialog.locator("textarea")).toHaveValue("");
  await page.keyboard.press("Escape");
  await target.tap();
  await dialog.getByLabel(/Begründung/).fill("Beleg fehlt");
  await touchTarget(dialog.getByRole("button", { name: "Antrag endgültig ablehnen" }));
  await expect(page.locator(".message.success")).toContainText("Bastelmaterial");
  await expect(target).toHaveCount(0);
  await expect(page.locator('[data-expense-desc="Farben"]')).toBeVisible();
  expect(posts).toEqual([422, 302]);
});

test("Freigabe öffnet dieselbe Anfrage mit Fördersatz und geprüften Merkmalen", { tag: "@cross-browser" }, async ({ page, records }) => {
  await mobile(page);
  const posts = await editor(page, "participants", "/registrations/");
  await page.getByRole("link", { name: "Prüfen · Ella Beispiel" }).press("Enter");
  const dialog = page.locator(`#review-${records.pending}:modal`);
  await dialog.getByLabel("Kind", { exact: true }).check();
  await dialog.getByLabel("Jugendgruppe").check();
  await dialog.getByLabel("Hilfssatz").fill("1.2");
  await dialog.getByLabel("Berufssatz").fill("0.375");
  await dialog.getByLabel("Preisrelevante Angaben geprüft").check();
  await dialog.locator("form[id^=approve]").evaluate(form => form.noValidate = true);
  await dialog.getByRole("button", { name: "Freigeben" }).press("Enter");
  await expect(dialog.locator(".errorlist")).toBeVisible();
  await expect(dialog.getByLabel("Hilfssatz")).toBeFocused();
  await expect(dialog.getByLabel("Kind", { exact: true })).toBeChecked();
  await expect(dialog.getByLabel("Preisrelevante Angaben geprüft")).toBeChecked();
  await expect(page.locator("body")).not.toContainText("privat@example.test");
  await dialog.getByLabel("Hilfssatz").fill("0.5");
  await page.keyboard.press("Tab");
  await expect(dialog.getByLabel("Berufssatz")).toBeFocused();
  await expect(dialog.getByLabel("Berufssatz")).toHaveValue("0.375");
  await touchTarget(dialog.getByRole("button", { name: "Freigeben" }));
  await expect(page.locator(".message.success")).toContainText("Ella Beispiel");
  await page.reload();
  await expect(page.getByRole("link", { name: "Prüfen · Ella Beispiel" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: /Prüfen · Erste/ })).toBeVisible();
  expect(posts).toEqual([422, 302]);
});

test("Freigabe verdeckt den fehlerhaften Satz auch auf kleinen Geräten nicht", { tag: "@cross-browser" }, async ({ page, records }) => {
  await page.setViewportSize({ width: 320, height: 568 });
  const posts = await editor(page, "participants", "/registrations/");
  const trigger = page.getByRole("link", { name: "Prüfen · Erste Anfrage" });
  await trigger.press("Enter");
  const dialog = page.locator("dialog.registration-review:modal");
  await dialog.getByLabel("Jugendgruppe").check();
  const rate = dialog.getByLabel("Hilfssatz");
  await rate.fill("1.2");
  await dialog.getByLabel("Preisrelevante Angaben geprüft").check();
  await dialog.locator("form[id^=approve]").evaluate(form => form.noValidate = true);
  await dialog.getByRole("button", { name: "Freigeben" }).press("Enter");
  await expect(rate).toHaveAttribute("aria-invalid", "true");
  await expect(rate).toBeFocused();
  await expect(rate).toBeInViewport({ ratio: 1 });
  const centerHit = await rate.evaluate(el => {
    const r = el.getBoundingClientRect();
    return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) === el;
  });
  expect(centerHit).toBe(true);
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  expect(posts).toEqual([422]);
});

test("Position behält die Kennung und erklärt die Menge am Feld", { tag: "@cross-browser" }, async ({ page, records }, testInfo) => {
  const posts = await editor(page, "participants", "?bereich=teilnehmende");
  await page.locator(`a[href="/participants/${records.person}/"]`).first().click();
  // The participant detail page installs its own deferred dialog listener.
  await page.waitForLoadState("domcontentloaded");
  await page.locator(".participant-heading").getByRole("link", { name: "Position buchen" }).press("Enter");
  const dialog = page.locator("#contextual-dialog:modal");
  const token = await dialog.locator("[name=entry_token]").inputValue();
  await dialog.locator("[name=kind]").selectOption("other");
  await dialog.locator("[name=description]").fill("Material");
  await dialog.getByLabel("Einzelpreis").fill("5.00");
  await dialog.getByLabel("Menge").fill("0");
  await dialog.locator("form").evaluate(form => form.noValidate = true);
  await dialog.getByRole("button", { name: "Speichern" }).press("Enter");
  await expect(dialog.getByLabel("Menge")).toBeFocused();
  await expect(dialog).not.toContainText("charge_quantity_positive");
  await expect(dialog.locator(".errorlist")).toHaveText("Die Menge muss größer als 0 sein.");
  await expect(dialog.locator("[data-contextual-status]")).toHaveClass(/error/);
  await expect(dialog.getByRole("alert")).toHaveText("Bitte prüfe die markierten Felder.");
  await expect(dialog.getByLabel("Menge")).toHaveAccessibleDescription("Die Menge muss größer als 0 sein.");
  expect(await dialog.getByLabel("Menge").evaluate(field => field.getBoundingClientRect().height)).toBeGreaterThanOrEqual(44);
  expect(await dialog.locator("[name=entry_token]").inputValue() === token).toBe(true);
  await dialog.getByLabel("Menge").fill("0.25");
  await page.keyboard.press("Tab");
  await expect(dialog.getByLabel("Einzelpreis")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator(".message.success")).toContainText("Kostenposition wurde gespeichert.");
  expect(posts).toEqual([422, 200]);
  expect(runDjangoShell(testInfo.workerIndex, `
from billing.models import Charge
print(Charge.objects.get(participant_id=${records.person}, description="Material").quantity)
`).trim()).toBe("0.25");
});

test.describe("Ohne JavaScript", () => {
  test.use({ javaScriptEnabled: false });

  test("Mengenfehler auf der Vollseite führt zum Feld und behält die Kennung", { tag: "@cross-browser" }, async ({ page, records }, testInfo) => {
    await mobile(page);
    await loginEditor(page);
    await page.goto(`/participants/${records.person}/`);
    await page.locator(".participant-heading").getByRole("link", { name: "Position buchen" }).press("Enter");
    const form = page.locator(".participant-entry form");
    const token = await form.locator("[name=entry_token]").inputValue();
    const quantity = form.getByLabel("Menge");
    const posts = [];
    page.on("response", r => { if (r.request().method() === "POST") posts.push(r.status()); });
    await form.locator("[name=kind]").selectOption("other");
    await form.locator("[name=description]").fill("Vollseite");
    await form.getByLabel("Einzelpreis").fill("5.00");
    await quantity.fill("0");
    // Simulate a submission that bypasses the browser's minimum, without the app's JS.
    await form.evaluate(element => element.noValidate = true);
    await form.getByRole("button", { name: "Speichern" }).press("Enter");
    await expect(form.locator(".errorlist")).toHaveText("Die Menge muss größer als 0 sein.");
    await expect(quantity).toBeFocused();
    await expect(quantity).toBeInViewport({ ratio: 1 });
    expect(await form.locator("[name=entry_token]").inputValue() === token).toBe(true);
    await quantity.fill("0.50");
    await page.keyboard.press("Tab");
    await expect(form.getByLabel("Einzelpreis")).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.locator(".message.success")).toContainText("Kostenposition wurde gespeichert.");
    expect(posts).toEqual([200, 302]);
    expect(runDjangoShell(testInfo.workerIndex, `
from billing.models import Charge
print(Charge.objects.get(participant_id=${records.person}, description="Vollseite").quantity)
`).trim()).toBe("0.50");
  });
});

test("Import zeigt null und gemischte Zeilen und übernimmt nur die gültige Zeile", { tag: "@cross-browser" }, async ({ page, records }, testInfo) => {
  await mobile(page);
  const posts = await editor(page, "participants", "/import/");
  await expect(page.getByText("Vorname, Nachname, Anreise, Abreise, Hilfssatz, Berufssatz")).toBeVisible();
  const csv = "Vorname,Nachname,Anreise,Abreise,Hilfssatz,Berufssatz\nKai,Ohne,,,,\n";
  const preview = async contents => {
    await page.getByLabel("Importdatei").setInputFiles({ name: "Liste.csv", mimeType: "text/csv", buffer: Buffer.from(contents) });
    await page.getByRole("button", { name: "Vorschau", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Importvorschau" })).toBeFocused();
  };
  await preview(csv);
  await expect(page.getByRole("alert")).toContainText("0 gültige Zeilen · 1 fehlerhafte Zeile.");
  await expect(page.locator("[name=rows], [name=confirm]")).toHaveCount(0);
  await preview(csv + "Eva,Import,01.07.2026,10.07.2026,0.5,0.25\n");
  await expect(page.locator(".message.warning")).toContainText("1 gültige Zeile · 1 fehlerhafte Zeile.");
  await touchTarget(page.getByRole("button", { name: "Gültige Zeilen importieren" }));
  await expect(page.locator(".message.success")).toHaveText("1 Teilnehmer wurde importiert.");
  expect(posts).toEqual([200, 200, 302]);
  expect(runDjangoShell(testInfo.workerIndex, `
from billing.models import Participant
print(list(Participant.objects.filter(camp_id=${records.camp}, last_name__in=["Ohne","Import"]).values_list("first_name", flat=True)))
`).trim()).toBe("['Eva']");
});

test("Import zeigt bei gleichem Namen die letzte gültige Zeile und zählt Personen", { tag: "@cross-browser" }, async ({ page, records }, testInfo) => {
  await mobile(page);
  const posts = await editor(page, "participants", "/import/");
  const csv = [
    "Vorname;Nachname;Anreise;Abreise;Hilfssatz;Berufssatz;E-Mail;Notizen",
    "Lea;Übung;01.07.2026;08.07.2026;0,25;1;lea@example.test;Rot",
    "",
    "Lea;Übung;30.06.2026;09.07.2026;0,5;1;zweite@example.test;Blau",
    "Lea;Übung;01.07.2026;08.07.2026;2;1;;Grün",
  ].join("\r\n");
  await page.getByLabel("Importdatei").setInputFiles({
    name: "Sommer.csv", mimeType: "text/csv", buffer: Buffer.from(csv),
  });
  await page.getByRole("button", { name: "Vorschau", exact: true }).press("Enter");
  await expect(page.getByRole("heading", { name: "Importvorschau" })).toBeFocused();
  const summary = page.locator(".participant-import .message.warning");
  await expect(summary).toContainText("2 gültige Zeilen · 1 fehlerhafte Zeile");
  await expect(summary).toContainText("1 Person.");
  await expect(summary).toContainText("Nur Admins können E-Mail");
  const rows = page.getByRole("region", { name: "Teilnehmerimport-Vorschau" }).locator("tbody tr");
  await expect(rows.nth(0)).toContainText("Gleicher Name in Zeile 4");
  await expect(rows.nth(1)).toContainText("In Ordnung · Neu");
  await expect(rows.nth(1)).toContainText("30.06.2026 – 09.07.2026");
  await expect(rows.nth(2)).toContainText("Hilfssatz: Wert muss zwischen 0 und 1 liegen");
  await page.getByLabel("Sortieren").selectOption({ label: "Zeitraum (aufsteigend)" });
  await expect(rows.first()).toContainText("30.06.2026 – 09.07.2026");
  const imported = () => runDjangoShell(testInfo.workerIndex, `
from billing.models import Participant
print(list(Participant.objects.filter(camp_id=${records.camp}, first_name="Lea", last_name="Übung").values_list("notes", "email")))
`).trim();
  expect(imported()).toBe("[]");
  await touchTarget(page.getByRole("button", { name: "Gültige Zeilen importieren (1 Person)", exact: true }));
  await expect(page.locator(".message.success")).toHaveText("1 Teilnehmer wurde importiert.");
  expect(posts).toEqual([200, 302]);
  expect(imported()).toBe("[('Blau', '')]");
  await page.locator('[data-kpi="people"]').click();
  const list = page.getByRole("region", { name: "Teilnehmerliste" });
  await expect(list.getByRole("link", { name: "Lea Übung", exact: true })).toBeVisible();
  await expect(list.locator("tr").filter({ hasText: "Lea Übung" })).toContainText("Angemeldet");
});

test("Erneute Anmeldung im zweiten Tab sperrt den alten Speicherversuch", { tag: "@cross-browser" }, async ({ page, records }, testInfo) => {
  const posts = await editor(page, "shifts", "/shifts/");
  await page.getByRole("link", { name: "Vorlagen", exact: true }).click();
  await page.getByRole("button", { name: "Vorlage anlegen" }).click();
  const dialog = page.locator("#template-dialog:modal");
  await dialog.locator("[name=name]").fill("Überholte Vorlage");

  const tab = await page.context().newPage();
  await tab.goto("/camps/");
  const menu = tab.locator(".admin-profile-menu");
  await menu.locator("summary").click();
  await menu.getByRole("button", { name: "Abmelden" }).click();
  await expect(tab).toHaveURL(/\/login\//);
  await loginEditor(tab);
  await tab.close();

  await dialog.getByRole("button", { name: "Speichern" }).press("Enter");
  await expect(page.getByRole("heading", { name: "Formular erneut öffnen" })).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("Die Anfrage wurde nicht ausgeführt.");
  await expect(page.locator("body")).not.toContainText(/CSRF|Überholte Vorlage/);
  await page.getByRole("link", { name: "Zur Lagerübersicht" }).press("Enter");
  await expect(page).toHaveURL(/\/camps\/$/);
  expect(posts).toEqual([403]);
  expect(runDjangoShell(testInfo.workerIndex, `
from billing.models import DailyShiftTemplate
print(DailyShiftTemplate.objects.filter(camp_id=${records.camp}, name="Überholte Vorlage").count())
`).trim()).toBe("0");
});

for (const prefix of ["/kiosk/", "/central/kiosk/"]) {
  test(`${prefix} erklärt gesperrte Direktziele und bleibt im selben Kiosk`, { tag: "@cross-browser" }, async ({ page, records }, testInfo) => {
    if (prefix === "/kiosk/") await mobile(page);
    await openKiosk(page, prefix + "shifts/");
    await expect(page).toHaveURL(new RegExp(prefix + "login/$"));
    await page.locator("[name=participant]").selectOption({ label: "Ada Beispiel" });
    await page.locator("[name=pin]").first().fill("2468");
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
    await expect(page).toHaveURL(new RegExp(prefix + "$"));
    const warning = page.locator("[data-meal-calendar-unavailable]");
    await expect(warning).toBeHidden();
    for (const suffix of ["#essen", "#meal-calendar", "?dialog=meal-calendar"]) {
      await page.goto(prefix + suffix);
      await expect(warning).toBeVisible();
      await expect(warning).toContainText("Essenskalender");
      await expect(page.locator("dialog[open]")).toHaveCount(0);
      await page.goto(prefix);
      await expect(warning).toBeHidden();
    }
    for (const path of ["shifts/", "shared-expenses/request/", `family-members/${records.member}/profile/`]) {
      expect((await page.goto(prefix + path)).status()).toBe(403);
      await expect(page.getByRole("button", { name: "Abmelden", exact: true })).toBeVisible();
      const back = page.getByRole("link", { name: "Zurück zum Kiosk" });
      await expect(back).toHaveAttribute("href", prefix);
      await touchTarget(back);
      await expect(page).toHaveURL(new RegExp(prefix + "$"));
    }
    const meals = enabled => runDjangoShell(testInfo.workerIndex, `
from billing.models import CampFeatureOverride
assert CampFeatureOverride.objects.filter(camp_id=${records.camp}, feature_id="meals").update(enabled=${enabled ? "True" : "False"}) == 1
`);
    meals(true);
    try {
      await page.goto(prefix + "?dialog=meal-calendar");
      await expect(page.locator("#meal-calendar-dialog:modal")).toBeVisible();
      await expect(warning).toHaveCount(0);
      await page.keyboard.press("Escape");
      await expect(page.locator("#meal-calendar-dialog")).toBeHidden();
    } finally {
      meals(false);
    }
    await page.goto(prefix + "shifts/");
    await page.getByRole("button", { name: "Abmelden", exact: true }).press("Enter");
    await expect(page).toHaveURL(new RegExp(prefix + "login/$"));
    await page.goto(prefix + "shifts/");
    await expect(page).toHaveURL(new RegExp(prefix + "login/$"));
  });
}
