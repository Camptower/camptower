const { runDjangoShell, expect, test: base, waitForPageFonts } = require("./fixtures");

// The review history requires its own superuser. Keep first-run setup intact for other specs.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});

async function expectFocusContrast(target) {
  const focusContrast = await target.evaluate(input => {
    const panel = getComputedStyle(input.closest(".panel, .login-card")).backgroundColor;
    const style = getComputedStyle(input);
    if (style.outlineStyle === "none" || !parseFloat(style.outlineWidth)) return 0;
    const ctx = document.createElement("canvas").getContext("2d");
    const paint = color => {
      ctx.fillStyle = color;
      ctx.fillRect(0, 0, 1, 1);
      const rgb = [...ctx.getImageData(0, 0, 1, 1).data].slice(0, 3).map(n => n / 255);
      const [r, g, b] = rgb.map(n => n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4);
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const bg = paint(panel);
    const ring = paint(style.outlineColor);
    return (Math.max(bg, ring) + 0.05) / (Math.min(bg, ring) + 0.05);
  });
  expect(focusContrast).toBeGreaterThanOrEqual(3);
}

test("the guardian can correct an invalid resubmission without re-entering other values", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  const [ticket, code, version] = runDjangoShell(testInfo.workerIndex, `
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
print(issued.ticket_id, issued.email_code, definition.pk)
`).trim().split(/\s+/);

  await page.goto("/guardian/access/code/");
  await page.getByLabel("Einladung:").fill(ticket);
  await page.getByLabel("Einmalcode:").fill(code);
  await page.getByRole("button", { name: "Einmalcode prüfen" }).click();
  await expect(page.getByText("Bitte den Namen ergänzen.")).toBeVisible();
  const status = page.getByRole("region", { name: "Deine Einreichung" });
  await expect(status.locator(".message.warning")).toContainText("Bitte den Namen ergänzen.");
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
  await expectFocusContrast(name);
  await name.fill("Mira Beispiel");
  const file = form.locator("#guardian-attachment");
  await file.setInputFiles({ name: "probe.txt", mimeType: "text/plain", buffer: Buffer.from("Test") });
  await submit.press("Enter");
  await expect(errors).toBeFocused();
  await expect(name).toHaveValue("Mira Beispiel");
  await expect(page.getByLabel("Hinweis", { exact: true })).toHaveValue("Synthetischer Hinweis bleibt erhalten.");
  await errors.getByRole("link", { name: /entweder/ }).press("Enter");
  await expect(file).toBeFocused();
  await expect(file).toHaveValue("");
  await expect(file).toHaveAccessibleDescription(/erneut/);

  const stale = await page.context().newPage();
  await stale.emulateMedia({ colorScheme: "dark" });
  await stale.goto("/guardian/portal/");
  await waitForPageFonts(stale, "/guardian/portal/");
  await stale.getByLabel(/Kontaktname/).fill("Überholter Stand");
  await stale.getByRole("checkbox").check();
  await submit.press("Enter");
  await expect(page.getByText("Status: In Prüfung")).toBeVisible();
  await expect(page.getByText("Die Lagerleitung prüft deine Einreichung.")).toBeVisible();
  // The old tab may inspect the current state, never submit a second revision.
  const conflict = stale.waitForResponse(r => r.request().method() === "POST");
  await stale.getByRole("button", { name: "Erklärung einreichen", exact: true }).press("Enter");
  expect((await conflict).status()).toBe(409);
  const back = stale.getByRole("link", { name: "Aktuellen Stand öffnen" });
  await expect(back).toHaveAttribute("href", "/guardian/portal/");
  await expect(stale.locator("body")).not.toContainText("Überholter Stand");
  await back.focus();
  await expect(back).toBeFocused();
  await expectFocusContrast(back);
  const methods = [];
  stale.on("request", req => { if (req.isNavigationRequest()) methods.push(req.method()); });
  await back.press("Enter");
  await expect(stale.getByText("Status: In Prüfung")).toBeVisible();
  await waitForPageFonts(stale, "/guardian/portal/");
  expect(methods).toEqual(["GET"]);
  await stale.close();
  expect(runDjangoShell(testInfo.workerIndex, `
from billing.models import ConsentSubmission
entries = ConsentSubmission.objects.filter(definition_id=${version})
assert entries.count() == 2
previous = entries.get(revision=1)
assert previous.status == "rejected" and previous.rejection_reason == "Bitte den Namen ergänzen."
current = entries.get(revision=2)
assert current.status == "submitted" and current.reviewed_by_id is None and current.attachment_data is None
assert current.guardian_contact_id == previous.guardian_contact_id
assert current.answers["contact_name"] == "Mira Beispiel"
print(current.answers["note"])
`).trim()).toBe("Synthetischer Hinweis bleibt erhalten.");
});
