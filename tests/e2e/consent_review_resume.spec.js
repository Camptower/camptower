const { runDjangoShell, expect, test: base } = require("./fixtures");

// The review account would otherwise prevent first-admin setup in later specs.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});

test("reviewing ten submissions keeps the filter and advances keyboard focus", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  const campId = runDjangoShell(testInfo.workerIndex, `
from django.contrib.auth import get_user_model
from billing.models import Camp, CampConsentDefinitionVersion, ConsentProfile, ConsentSubmission, Participant
get_user_model().objects.create_superuser(
    username="review-demo", email="review-demo@example.test", password="synthetic-demo-42",
)
camp = Camp.objects.get(name="E2E-Lagerzugang")
definition = CampConsentDefinitionVersion.objects.create(
    camp=camp, key="review-resume", version=1, kind=CampConsentDefinitionVersion.Kind.RULE,
    title="Synthetischer Prüfnachweis", text="Regeltext für den Browsertest.",
)
definition.publish()
for index in range(12):
    participant = Participant.objects.create(camp=camp, first_name="Person", last_name=f"Beispiel {index + 1}")
    profile = ConsentProfile.objects.create(participant=participant)
    ConsentSubmission.objects.create(profile=profile, definition=definition, revision=1)
print(camp.pk)
`).trim();

  await page.goto("/login/");
  await page.getByLabel("Benutzername oder E-Mail:").fill("review-demo@example.test");
  await page.getByLabel("Passwort:").fill("synthetic-demo-42");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/$/);
  await page.goto(`/camps/${campId}/consent/submissions/?status=submitted`);
  const cards = page.locator(".consent-review-item");
  await expect(cards).toHaveCount(12);
  await page.screenshot({ path: testInfo.outputPath("review-desktop.png") });
  await page.setViewportSize({ width: 390, height: 844 });

  for (let remaining = 12; remaining > 2; remaining--) {
    const active = cards.nth(1);
    const nextId = await cards.nth(2).getAttribute("id");
    await active.locator("summary").press("Enter");
    await active.getByRole("button", { name: "Freigeben", exact: true }).press("Enter");
    await expect(page.getByLabel("Prüfstatus")).toHaveValue("submitted");
    await expect(cards).toHaveCount(remaining - 1);
    await expect(page.locator(`[id="${nextId}"]`)).toBeFocused();
    const message = page.getByText("Prüfentscheidung gespeichert.", { exact: true });
    await expect(message).toHaveCount(1);
    await expect(message).toBeInViewport({ ratio: 1 });
    await expect(cards.nth(1).locator("summary")).toBeInViewport();
  }
  await page.screenshot({ path: testInfo.outputPath("review-mobile.png") });
  const last = cards.last();
  await last.locator("summary").press("Space");
  await last.getByRole("button", { name: "Mit Begründung zurückgeben" }).press("Enter");
  const reason = page.getByLabel("Begründung bei Rückgabe");
  await expect(reason).toBeFocused();
  await expect(reason).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByRole("button", { name: "Freigeben", exact: true })).toHaveCount(0);
  await reason.fill("Bitte die Abholung ergänzen.");
  await reason.press("Tab");
  await expect(page.getByRole("button", { name: "Mit Begründung zurückgeben" })).toBeFocused();
  await page.getByRole("button", { name: "Mit Begründung zurückgeben" }).press("Enter");
  await expect(cards).toHaveCount(1);
  await expect(cards).toBeFocused();
  await cards.locator("summary").press("Enter");
  await cards.getByRole("button", { name: "Freigeben", exact: true }).press("Enter");
  await expect(cards).toHaveCount(0);
  const empty = page.locator("[data-consent-review-resume]");
  await expect(empty).toBeFocused();
  await expect(empty).toContainText("keine Einreichungen");
  await expect(empty.getByText("Prüfentscheidung gespeichert.")).toBeInViewport();
  await expect(page.getByLabel("Prüfstatus")).toHaveValue("submitted");
  expect(runDjangoShell(testInfo.workerIndex, `
from billing.models import ConsentSubmission
items = ConsentSubmission.objects.filter(definition__camp_id=${campId}, definition__key="review-resume")
assert items.count() == 12 and items.filter(status="approved").count() == 11
assert not items.filter(reviewed_at=None).exists()
print(items.get(status="rejected").rejection_reason)
`).trim()).toBe("Bitte die Abholung ergänzen.");
});
