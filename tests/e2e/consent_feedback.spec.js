const { runDjangoShell, expect, test: base } = require("./fixtures");
const { openKiosk } = require("./kioskAccess");
const { syntheticPdfBuffer } = require("./syntheticPdf");

// Each identity belongs to its own active camp. Leave the standard first-run camp alone.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});

for (const mode of ["private", "central"]) {
  for (const family of [false, true]) {
    const actor = family ? "Noa" : "Ada";
    test(`second-card feedback in the ${mode} kiosk for ${family ? "a family member" : "the participant"}`,
      { tag: "@cross-browser" }, async ({ page }, info) => {
        const prefix = mode === "private" ? "/kiosk/" : "/central/kiosk/";
        const definitionId = runDjangoShell(info.workerIndex, `
from datetime import timedelta
from django.utils import timezone
from billing.models import (
    Camp, CampKioskAccess, CampFeatureOverride, Participant, ParticipantPin,
    ParticipantFamilyMember, ParticipantFamilyMemberPin, ConsentProfile, ConsentSubmission,
    CampConsentDefinitionVersion,
)
from tests.factories import SuperUserActorFactory
today = timezone.localdate()
camp = Camp.objects.create(name="Unterlagen ${mode} ${actor}", year=today.year, is_active=True,
                           starts_on=today, ends_on=today + timedelta(days=6))
access = CampKioskAccess(camp=camp)
access.set_pin("864208")
access.save()
for feature in ("consent", "family"):
    CampFeatureOverride.objects.create(camp=camp, feature_id=feature, enabled=True)
person = Participant.objects.create(camp=camp, first_name="Ada", last_name="Beispiel")
if "${actor}" == "Noa":
    member = ParticipantFamilyMember.objects.create(
        guardian=person, first_name="Noa", last_name="Beispiel", role="companion")
    profile = ConsentProfile.objects.create(family_member=member)
    pin = ParticipantFamilyMemberPin.objects.get_or_create(family_member=member)[0]
else:
    profile = ConsentProfile.objects.create(participant=person)
    pin = ParticipantPin.objects.get_or_create(participant=person)[0]
pin.set_pin("246810")
pin.save()
CampConsentDefinitionVersion.objects.create(camp=camp, key="arrival", title="Anreise", version=1,
    text="Bei Ankunft am Tor warten. " * 25, kind="rule").publish()
declaration = CampConsentDefinitionVersion.objects.create(
    camp=camp, key="return", version=1, title="Rückreise", kind="declaration", text="Abholung",
    input_mode="either", form_schema=[
        {"key": "name", "type": "text", "label": "Kontaktname", "required": True},
        {"key": "note", "type": "textarea", "label": "Hinweis", "required": False},
    ])
declaration.publish()
ConsentSubmission.objects.create(
    profile=profile, definition=declaration, revision=1, answers={"name":"Mira"}, status="rejected",
    reviewed_by=SuperUserActorFactory(username="leitung_${mode}_${actor}"), reviewed_at=timezone.now(),
    rejection_reason="Bitte den vollständigen Namen ergänzen.")
print(declaration.pk)
`).trim();

        await page.setViewportSize({ width: 390, height: 844 });
        const start = new Date();
        if (mode === "central") await page.clock.install({ time: start });
        await openKiosk(page, prefix + "login/");
        await page.getByLabel("Teilnehmer").selectOption({ label: actor + " Beispiel" });
        await page.getByLabel("PIN:", { exact: true }).fill("246810");
        await page.getByRole("button", { name: "Anmelden", exact: true }).click();
        await expect(page).toHaveURL(prefix + "consent/");
        const cards = page.locator(".kiosk-consent-card");
        await expect(cards).toHaveCount(2);
        const card = cards.nth(1);
        await expect(card.locator(".message.warning")).toContainText("Bitte den vollständigen Namen ergänzen.");
        const contact = card.getByLabel(/Kontaktname/);
        const note = card.getByLabel("Hinweis", { exact: true });
        const attachment = card.locator('input[type="file"]');
        const submit = card.getByRole("button", { name: "Antworten oder Unterlage einreichen" });
        const check = card.getByRole("checkbox");
        const summary = card.getByRole("region", { name: /Bitte prüfe deine Angaben/ });

        for (const upload of [false, true]) {
          await contact.fill(" ");
          await note.fill(upload ? "" : "Vormittags");
          if (upload) {
            await attachment.setInputFiles({ name: "probe.txt", mimeType: "text/plain", buffer: Buffer.from("Probe") });
          }
          await expect(check).not.toBeChecked();
          await check.check();
          const response = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith(prefix + "consent/"));
          // Freeze before navigation so the returned error page starts at a known deadline.
          if (mode === "central" && !upload) await page.clock.pauseAt(new Date(start.getTime() + 60_000));
          await submit.press("Enter");
          expect((await response).status()).toBe(400);
          await expect(summary).toBeFocused();
          await expect(summary).toBeInViewport({ ratio: 1 });
          await expect(cards.first().locator('[aria-invalid="true"]')).toHaveCount(0);
          const clock = page.locator("[data-kiosk-countdown]");
          if (mode === "central") {
            await expect(clock).toBeInViewport();
            for (const [elapsed, seconds] of [[90_000, 30], [20_000, 10]]) {
              await page.clock.fastForward(elapsed);
              await expect(clock).toHaveText("00:" + seconds);
              await expect(page.locator("[data-kiosk-countdown-announcer]")).toContainText(`in ${seconds} Sekunden`);
              await expect(clock).toBeInViewport({ ratio: 1 });
              await expect(summary).toBeInViewport({ ratio: 1 });
              await expect(summary).toBeFocused();
            }
          }
          const target = upload ? attachment : contact;
          await expect(target).toHaveAttribute("aria-invalid", "true");
          await expect(attachment).toHaveValue("");
          if (!upload) await expect(note).toHaveValue("Vormittags");
          await summary.getByRole("link").press("Enter");
          await expect(target).toBeFocused();
          await expect(target).toBeInViewport();
          if (mode === "central") await expect(clock).toHaveText("02:00");
        }

        await contact.fill("Mira Beispiel");
        await check.check();
        await submit.press("Enter");
        await expect(card.getByRole("status")).toHaveText("In Prüfung");
        const revisions = runDjangoShell(info.workerIndex, `
from billing.models import ConsentSubmission
rows = list(ConsentSubmission.objects.filter(definition_id=${definitionId}).order_by("revision"))
assert len(rows) == 2 and rows[0].profile_id == rows[1].profile_id
assert rows[0].status == "rejected" and rows[0].answers == {"name": "Mira"}
assert rows[1].status == "submitted" and rows[1].answers["name"] == "Mira Beispiel"
assert rows[1].attachment_data is None
print(rows[0].revision, rows[1].revision)
`);
        expect(revisions.trim()).toBe("1 2");
      });
  }
}

test.describe("leadership paper workflow", () => {
  test.use({ javaScriptEnabled: false });
  test("retains the selected person and version after consecutive errors without scripts",
    { tag: "@cross-browser" }, async ({ page }, info) => {
      const [camp, person, version] = runDjangoShell(info.workerIndex, `
from billing.models import Camp, CampFeatureOverride, Participant, CampConsentDefinitionVersion
from tests.factories import SuperUserFactory
SuperUserFactory(username="scan-review", email="scan-review@example.test", password="synthetic-test-42")
camp = Camp.objects.get(name="E2E-Lagerzugang")
CampFeatureOverride.objects.update_or_create(camp=camp, feature_id="consent", defaults={"enabled": True})
person = Participant.objects.create(camp=camp, first_name="Mira", last_name="Beispiel")
form = CampConsentDefinitionVersion.objects.create(
    camp=camp, key="scan", title="Rückfahrt", text="Abholung", kind="declaration", input_mode="upload", version=1)
form.publish()
print(camp.pk, person.pk, form.pk)
`).trim().split(/\s+/);
      await page.goto("/login/");
      await page.getByLabel("Benutzername oder E-Mail:").fill("scan-review@example.test");
      await page.getByLabel("Passwort:").fill("synthetic-test-42");
      await page.getByRole("button", { name: "Anmelden", exact: true }).press("Enter");
      await expect(page).toHaveURL(/\/camps\/$/);
      await page.setViewportSize({ width: 390, height: 844 });
      await page.goto(`/camps/${camp}/consent/submissions/`);
      await page.getByRole("link", { name: "Papiernachweis erfassen" }).press("Enter");
      await expect(page.getByRole("main")).toHaveCount(1);
      await expect(page.locator(".consent-paper")).toHaveCSS("row-gap", "24px");
      await expect(page.locator(".consent-paper .consent-group").first()).toHaveCSS("row-gap", "16px");
      const subject = page.locator("#subject");
      const definition = page.locator("#definition");
      const role = page.locator("#declarant_role");
      const file = page.locator("#attachment");
      const submit = page.getByRole("button", { name: "Papiernachweis zur Prüfung erfassen" });
      await subject.selectOption("participant:" + person);
      await definition.selectOption(version);
      await role.selectOption("guardian");
      for (const field of [role, file]) {
        await file.setInputFiles({ name: "probe.txt", mimeType: "text/plain", buffer: Buffer.from("Probe") });
        const post = page.waitForResponse(r => r.request().method() === "POST");
        await submit.press("Enter");
        expect((await post).status()).toBe(field === role ? 400 : 422);
        const alert = page.getByRole("alert");
        await expect(alert).toBeFocused();
        await expect(alert).toBeInViewport();
        await expect(subject).toHaveValue("participant:" + person);
        await expect(definition).toHaveValue(version);
        await expect(file).toHaveValue("");
        await alert.getByRole("link").press("Enter");
        await expect(field).toBeFocused();
        await expect(field).toHaveAttribute("aria-invalid", "true");
        if (field === role) await role.selectOption("self");
      }
      await file.setInputFiles({ name: "scan.pdf", mimeType: "application/pdf", buffer: syntheticPdfBuffer() });
      await submit.press("Enter");
      await expect(page).toHaveURL(`/camps/${camp}/consent/submissions/`);
      const item = page.locator(".consent-review-item").filter({ hasText: "Rückfahrt" });
      await expect(item).toContainText("In Prüfung");
      await expect(item).toContainText("Mira Beispiel");
      expect(runDjangoShell(info.workerIndex, `
from billing.models import ConsentSubmission
item = ConsentSubmission.objects.get(definition_id=${version})
assert item.profile.participant_id == ${person} and item.status == "submitted"
assert item.revision == 1 and item.paper_declarant_role == "self"
print(item.attachment_content_type)
`).trim()).toBe("application/pdf");
    });
});
