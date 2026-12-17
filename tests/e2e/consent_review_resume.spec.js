const { execFileSync } = require("node:child_process");
const { existsSync } = require("node:fs");
const { e2eDatabaseUrl, expect, test } = require("./fixtures");

test("reviewing ten submissions keeps the filter and advances keyboard focus", async ({ page }, testInfo) => {
  await page.goto("/setup/");
  await page.locator("#id_username").fill("review-demo");
  await page.locator("#id_email").fill("review-demo@example.test");
  await page.locator("#id_password1").fill("synthetic-demo-42");
  await page.locator("#id_password2").fill("synthetic-demo-42");
  await page.getByRole("button", { name: "Admin anlegen" }).click();
  await expect(page).toHaveURL(/\/camps\/$/);

  const python = existsSync(".venv/bin/python") ? ".venv/bin/python" : "python";
  const campId = execFileSync(python, ["src/manage.py", "shell", "-v", "0", "-c", `
from billing.models import Camp, CampConsentDefinitionVersion, ConsentProfile, ConsentSubmission, Participant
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
`], { encoding: "utf8", env: { ...process.env, DATABASE_URL: e2eDatabaseUrl(testInfo.workerIndex), DJANGO_DEBUG: "1", DJANGO_SECRET_KEY: "test_sk_playwright_local_only" } }).trim();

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
  }
  await page.screenshot({ path: testInfo.outputPath("review-mobile.png") });
});
