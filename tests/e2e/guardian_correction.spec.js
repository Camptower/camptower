const { execFileSync } = require("node:child_process");
const { existsSync } = require("node:fs");
const { e2eDatabaseUrl, expect, test: base } = require("./fixtures");

// The review history requires its own superuser. Keep first-run setup intact for other specs.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});

test("the guardian can correct an invalid resubmission without re-entering other values", async ({ page }, testInfo) => {
  const python = existsSync(".venv/bin/python") ? ".venv/bin/python" : "python";
  const [ticket, code] = execFileSync(python, ["src/manage.py", "shell", "-v", "0", "-c", `
from datetime import timedelta
import sys
from django.utils import timezone
from billing.models import ConsentSubmission
from billing.consent_guardian_access import issue_guardian_access
sys.path.insert(0, ".")
from tests.factories import SuperUserFactory
from tests.test_consent_guardian_submissions import _guardian_setup
_, _, profile, contact, definition = _guardian_setup(input_mode="either", form_schema=[
    {"key": "contact_name", "type": "text", "label": "Kontaktname", "required": True},
    {"key": "note", "type": "textarea", "label": "Hinweis", "required": False},
])
ConsentSubmission.objects.create(
    profile=profile, definition=definition, revision=1, guardian_contact=contact,
    answers={"contact_name": "Mira Beispiel"}, status=ConsentSubmission.Status.REJECTED,
    reviewed_by=SuperUserFactory(), reviewed_at=timezone.now(), rejection_reason="Bitte den Namen ergänzen.",
)
issued = issue_guardian_access(contact, definition, expires_at=timezone.now() + timedelta(hours=1))
print(issued.ticket_id, issued.email_code)
`], { encoding: "utf8", env: { ...process.env, DATABASE_URL: e2eDatabaseUrl(testInfo.workerIndex), DJANGO_DEBUG: "1", DJANGO_SECRET_KEY: "test_sk_playwright_local_only" } }).trim().split(/\s+/);

  await page.goto("/guardian/access/code/");
  await page.getByLabel("Einladung:").fill(ticket);
  await page.getByLabel("Einmalcode:").fill(code);
  await page.getByRole("button", { name: "Einmalcode prüfen" }).click();
  await expect(page.getByText("Bitte den Namen ergänzen.")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("guardian-correction-desktop.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: testInfo.outputPath("guardian-entry-mobile.png"), fullPage: true });

  const form = page.getByRole("region", { name: "Erklärung einreichen" });
  const submit = form.getByRole("button", { name: "Erklärung einreichen", exact: true });
  const hint = form.getByText("Reiche entweder deine Antworten oder eine Datei ein.");
  await expect(hint).toBeVisible();
  expect(await hint.evaluate(element => Boolean(
    element.compareDocumentPosition(document.getElementById("guardian-answer-contact_name")) & Node.DOCUMENT_POSITION_FOLLOWING
  ))).toBe(true);
  await expect(submit).toBeVisible();

  const name = page.getByLabel(/Kontaktname/);
  await name.fill(" ");
  await page.getByLabel("Hinweis", { exact: true }).fill("Synthetischer Hinweis bleibt erhalten.");
  await expect(page.getByRole("checkbox")).not.toBeChecked();
  await page.getByRole("checkbox").check();
  await submit.press("Enter");
  const errors = page.getByRole("region", { name: "Bitte prüfe deine Angaben" });
  await expect(errors).toBeFocused();
  await expect(name).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByLabel("Hinweis", { exact: true })).toHaveValue("Synthetischer Hinweis bleibt erhalten.");
  await page.screenshot({ path: testInfo.outputPath("guardian-correction-mobile.png"), fullPage: true });
  await errors.getByRole("link", { name: /Kontaktname/ }).press("Enter");
  await expect(name).toBeFocused();
  await name.fill("Mira Beispiel");
  await submit.press("Enter");
  await expect(page.getByText("Status: In Prüfung")).toBeVisible();
  await expect(page.getByText("Die Lagerleitung prüft deine Einreichung.")).toBeVisible();
});
