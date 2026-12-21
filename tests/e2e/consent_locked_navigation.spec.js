const { existsSync } = require("node:fs");
const { execFileSync } = require("node:child_process");
const { e2eDatabaseUrl, expect, test } = require("./fixtures");
const { openKiosk } = require("./kioskAccess");
const { syntheticPdfBuffer } = require("./syntheticPdf");

test.use({ serviceWorkers: "block" });

for (const mode of ["private", "central"]) {
  test(`required rules remain reachable in the locked ${mode} kiosk`, { tag: "@cross-browser" }, async ({ page }, testInfo) => {
    const python = existsSync(".venv/bin/python") ? ".venv/bin/python" : "python";
    const ids = execFileSync(python, ["src/manage.py", "shell", "-v", "0", "-c", `
from base64 import b64decode
from billing.models import Camp, CampConsentDefinitionVersion, CampFeatureOverride, Participant, ParticipantPin
camp = Camp.objects.get(name="E2E-Lagerzugang")
if not camp.is_active:
    camp.is_active = True
    camp.save(update_fields=["is_active"])
CampFeatureOverride.objects.update_or_create(camp=camp, feature_id="consent", defaults={"enabled": True})
participant, _ = Participant.objects.get_or_create(camp=camp, first_name="Ada", last_name="Regeltest")
pin, _ = ParticipantPin.objects.get_or_create(participant=participant)
pin.set_pin("482173")
pin.save()
rule = CampConsentDefinitionVersion.objects.filter(camp=camp, key="lock-navigation").first()
if rule is None:
    rule = CampConsentDefinitionVersion.objects.create(
        camp=camp, key="lock-navigation", version=1, kind=CampConsentDefinitionVersion.Kind.RULE, title="Verbindliche Testregel", text="Synthetischer Regeltext.",
        pdf_data=b64decode("${syntheticPdfBuffer().toString("base64")}"),
    )
    rule.publish()
print(f"{participant.pk} {rule.pk}")
`], { encoding: "utf8", env: { ...process.env, DATABASE_URL: e2eDatabaseUrl(testInfo.workerIndex), DJANGO_DEBUG: "1", DJANGO_SECRET_KEY: "test_sk_playwright_local_only" } }).trim().split(/\s+/);
    const [participantId, ruleId] = ids;
    const prefix = mode === "central" ? "/central/kiosk" : "/kiosk";
    await openKiosk(page, `${prefix}/login/`);
    await expect(page.locator(".kiosk-consent-nav-link")).toHaveCount(0);
    await page.getByLabel("Teilnehmer").selectOption({ label: "Ada Regeltest" });
    await page.getByLabel("PIN:", { exact: true }).fill("482173");
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`${prefix}/consent/$`));
    await expect(page.getByText("Verbindliche Testregel", { exact: true })).toBeVisible();

    for (const viewport of [{ width: 1440, height: 900 }, { width: 390, height: 844 }]) {
      await page.setViewportSize(viewport);
      await page.goto(`${prefix}/profile/${participantId}/`);
      const consentLink = page.locator(".kiosk-consent-nav-link");
      await expect(consentLink).toBeVisible();
      await consentLink.click();
      await expect(page).toHaveURL(new RegExp(`${prefix}/consent/$`));
      await expect(page.getByRole("navigation", { name: "Mobile Navigation" })).toHaveCount(0);
      await expect(page.getByRole("link", { name: "Abmelden und zur Anmeldung" })).toBeVisible();
      await expect(page.getByRole("link", { name: "Impressum", exact: true })).toBeVisible();
      await expect(page.getByLabel("Darstellungseinstellungen", { exact: true })).toBeVisible();
      await page.getByRole("link", { name: "Datenschutz", exact: true }).click();
      await expect(page.getByRole("heading", { name: "Datenschutz", exact: true })).toBeVisible();
      await page.getByRole("link", { name: "Zurück zu Lagerregeln und Unterlagen" }).click();
      await expect(page).toHaveURL(new RegExp(`${prefix}/consent/$`));
      const pdfLink = page.getByRole("link", { name: /Lagerregeln als PDF lesen/ });
      await expect(pdfLink).toHaveAttribute("href", `${prefix}/consent/rules/${ruleId}/pdf/`);
      const pdf = await page.request.get(await pdfLink.getAttribute("href"));
      expect(pdf.status()).toBe(200);
      expect(pdf.headers()["content-type"]).toContain("application/pdf");
    }
    await page.goto(`${prefix}/`);
    await expect(page).toHaveURL(new RegExp(`${prefix}/consent/$`));
  });
}
