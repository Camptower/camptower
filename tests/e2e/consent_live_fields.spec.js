const { runDjangoShell, expect, test: base } = require("./fixtures");
const { openCampNavigation } = require("./kioskAccess");

// Extra camps and users must not affect other tests' first-run and navigation state.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});

async function login(page, testInfo, scenario) {
  const campId = runDjangoShell(testInfo.workerIndex, `
from django.contrib.auth import get_user_model
from billing.models import Camp
get_user_model().objects.create_superuser(
    username="consent-${scenario}", email="consent-${scenario}@example.test", password="synthetic-demo-42",
)
print(Camp.objects.create(name="E2E-Unterlagen ${scenario}", year=2027, is_active=False).pk)
`).trim();

  await page.goto("/login/");
  await page.getByLabel("Benutzername oder E-Mail:").fill(`consent-${scenario}@example.test`);
  await page.getByLabel("Passwort:").fill("synthetic-demo-42");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/$/);
  return campId;
}

test("the mobile rules entry opens the right switch and leaves it off on cancel", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  const campId = await login(page, testInfo, "activation");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/camps/${campId}/`);
  await openCampNavigation(page);
  await page.locator('#admin-sidebar-items [data-camp-nav-consent] a[href$="/rules/"]').press("Enter");
  const activate = page.getByRole("link", { name: /Regeln aktivieren/ });
  await expect(activate).toHaveAttribute("href", `/camps/${campId}/features/`);
  await activate.press("Enter");
  await expect(page).toHaveURL(`/camps/${campId}/features/`);
  const consentSwitch = page.getByRole("switch", { name: "Lagerregeln und Unterlagen", exact: true });
  await expect(consentSwitch).toHaveAttribute("aria-checked", "false");
  await consentSwitch.press("Enter");
  const confirmation = page.locator("#camp-switch-confirm-dialog");
  await expect(confirmation).toBeVisible();
  await expect(confirmation.locator("[data-switch-confirmation-copy]")).toContainText("Pflicht-Erklärungen");
  await page.keyboard.press("Escape");
  await expect(confirmation).toBeHidden();
  await expect(consentSwitch).toBeFocused();
  await expect(consentSwitch).toHaveAttribute("aria-checked", "false");
  expect(runDjangoShell(testInfo.workerIndex, `
from billing.models import CampConsentDefinitionVersion, CampFeatureOverride
assert not CampFeatureOverride.objects.filter(camp_id=${campId}, feature_id="consent").exists()
print(CampConsentDefinitionVersion.objects.filter(camp_id=${campId}).count())
`).trim()).toBe("0");
});

test("changing the count edits actual draft fields without submitting", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  const campId = await login(page, testInfo, "fields");
  await page.goto(`/camps/${campId}/features/`);
  const consentSwitch = page.getByRole("switch", { name: "Lagerregeln und Unterlagen", exact: true });
  await expect(consentSwitch).toHaveAttribute("aria-checked", "false");
  await consentSwitch.press("Enter");
  const confirmation = page.locator("#camp-switch-confirm-dialog");
  await expect(confirmation).toBeVisible();
  await expect(confirmation.locator("[data-switch-confirmation-copy]")).toContainText("Pflicht-Erklärungen");
  await confirmation.getByRole("button", { name: "Bestätigen", exact: true }).press("Enter");
  await expect(confirmation).toBeHidden();
  await expect(consentSwitch).toHaveAttribute("aria-checked", "true");
  await expect(page.locator("[data-camp-switch-status]")).toContainText("Gespeichert.");
  await page.goto(`/camps/${campId}/consent/rules/`);
  const spacing = await page.locator("[data-consent-online-fields]").evaluate(editor => {
    const [first, second] = editor.querySelectorAll(".consent-group");
    const [field, next] = first.querySelectorAll(".consent-field");
    const label = field.querySelector("label");
    const gap = (a, b) => Math.round(b.getBoundingClientRect().top - a.getBoundingClientRect().bottom);
    return [gap(label, label.nextElementSibling), gap(field, next), gap(first, second)];
  });
  expect(spacing).toEqual([4, 16, 24]);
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
  await expect(page.getByRole("group", { name: "Online-Felder", exact: true })).toBeVisible();
  await expect(page.locator("label[for=id_field_1_label]")).toHaveCount(1);
  await count.fill("20");
  const last = page.getByLabel("Feld 20 · Beschriftung");
  await expect(last).toBeVisible();
  await last.fill("Letztes Feld");
  await count.fill("2");
  await expect(last).toBeHidden();
  await expect(last).toBeDisabled();
  await count.fill("20");
  await expect(last).toHaveValue("Letztes Feld");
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

  const saved = runDjangoShell(testInfo.workerIndex, `
from billing.models import CampConsentDefinitionVersion
draft = CampConsentDefinitionVersion.objects.get(camp_id=${campId})
assert draft.status == "draft" and draft.version == 1
print([field["key"] for field in draft.form_schema])
`);
  expect(saved.trim()).toBe("['erstes_feld']");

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
      await expect(page.getByRole("main")).toHaveCount(1);
      if (name === "settings") {
        await expect(page.getByLabel("Anzahl Online-Felder")).toHaveValue("1");
        await expect(page.getByLabel("Feld 1 · Beschriftung")).toHaveValue("Synthetischer Name");
      }
      await page.screenshot({ path: testInfo.outputPath(`${name}-${size}.png`), fullPage: true });
    }
  }
});
