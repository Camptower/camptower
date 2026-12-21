const { execFileSync } = require("node:child_process");
const { existsSync } = require("node:fs");
const { e2eDatabaseUrl, expect, test } = require("./fixtures");

test("changing the count edits actual draft fields without submitting", async ({ page }, testInfo) => {
  const python = existsSync(".venv/bin/python") ? ".venv/bin/python" : "python";
  const campId = execFileSync(python, ["src/manage.py", "shell", "-v", "0", "-c", `
from django.contrib.auth import get_user_model
from billing.models import Camp
get_user_model().objects.create_superuser(
    username="consent-fields-demo", email="consent-fields@example.test", password="synthetic-demo-42",
)
print(Camp.objects.get(name="E2E-Lagerzugang").pk)
`], { encoding: "utf8", env: { ...process.env, DATABASE_URL: e2eDatabaseUrl(testInfo.workerIndex), DJANGO_DEBUG: "1", DJANGO_SECRET_KEY: "test_sk_playwright_local_only" } }).trim();

  await page.goto("/login/");
  await page.getByLabel("Benutzername oder E-Mail:").fill("consent-fields@example.test");
  await page.getByLabel("Passwort:").fill("synthetic-demo-42");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/$/);
  await page.goto(`/camps/${campId}/features/`);
  const consentSwitch = page.getByRole("switch", { name: "Lagerregeln und Unterlagen", exact: true });
  await consentSwitch.press("Enter");
  const confirmation = page.locator("#camp-switch-confirm-dialog");
  await expect(confirmation).toBeVisible();
  await expect(confirmation.locator("[data-switch-confirmation-copy]")).toContainText("Pflicht-Erklärungen");
  await confirmation.getByRole("button", { name: "Bestätigen", exact: true }).press("Enter");
  await expect(confirmation).toBeHidden();
  await expect(consentSwitch).toHaveAttribute("aria-checked", "true");
  await expect(page.locator("[data-camp-switch-status]")).toContainText("Gespeichert.");
  await page.goto(`/camps/${campId}/consent/rules/`);
  const count = page.getByLabel("Anzahl Online-Felder");
  await count.fill("2");
  const second = page.getByLabel("Feld 2 · Beschriftung");
  await expect(second).toBeVisible();
  await second.fill("Synthetische Beschriftung");
  await count.fill("0");
  await expect(second).toBeHidden();
  await expect(page.locator("#id_field_1_label")).toBeDisabled();
  await count.fill("2");
  await expect(second).toHaveValue("Synthetische Beschriftung");
  await page.getByLabel("Art der Fassung").selectOption("declaration");
  await page.getByLabel("Bezeichnung für diese Erklärung").fill("synthetische_erklaerung");
  await page.locator("#id_title").fill("Synthetische Erklärung");
  await page.locator("#id_text").fill("Dies sind ausschließlich Testdaten.");
  await page.getByLabel("Feld 1 · Schlüssel").fill("erstes_feld");
  await page.getByLabel("Feld 1 · Beschriftung").fill("Synthetischer Name");
  await page.getByLabel("Feld 2 · Schlüssel").fill("zweites_feld");
  await count.fill("1");
  expect(await page.locator('form').filter({ has: count }).evaluate(
    (form) => new FormData(form).has("field_1_label"),
  )).toBe(false);
  await page.getByRole("button", { name: "Als Entwurf speichern" }).click();
  await expect(page.getByText("Entwurf gespeichert. Bitte vor der Veröffentlichung prüfen.")).toBeVisible();
  await page.getByRole("link", { name: "Entwurf bearbeiten" }).click();
  await expect(count).toHaveValue("1");
  await expect(page.getByLabel("Feld 1 · Beschriftung")).toHaveValue("Synthetischer Name");

  const settings = page.url();
  const review = `/camps/${campId}/consent/submissions/`;
  const guardians = `/camps/${campId}/consent/guardians/`;
  for (const [size, viewport] of [
    ["desktop", { width: 1440, height: 900 }],
    ["mobile", { width: 390, height: 844 }],
  ]) {
    await page.setViewportSize(viewport);
    for (const [name, url, heading] of [
      ["settings", settings, "Regeln einstellen"],
      ["review", review, "Einreichungen kontrollieren"],
      ["guardians", guardians, "Elternkontakte zuordnen"],
    ]) {
      await page.goto(url);
      await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
      await page.screenshot({ path: testInfo.outputPath(`${name}-${size}.png`), fullPage: true });
    }
  }

});
