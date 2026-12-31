const { expect, test: base, openAdmin, runDjangoShell, waitForPageFonts } = require("./fixtures");
const { openCampGroup, openKiosk } = require("./kioskAccess");

// Required declarations would block unrelated kiosk tests on the worker's active camp.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});
test.use({
  serviceWorkers: "block",
  hasTouch: true,
  isMobile: async ({ browserName }, use) => use(browserName === "chromium"),
});

async function openDeclaration(page, testInfo, prefix, javaScriptEnabled = true) {
  const [camp, person, version, number] = runDjangoShell(testInfo.workerIndex, `
from django.utils import timezone
from billing.models import Camp, CampConsentDefinitionVersion, CampFeatureOverride, ConsentProfile, ConsentSubmission, Participant, ParticipantPin
camp = Camp.objects.get(name="E2E-Lagerzugang")
CampFeatureOverride.objects.update_or_create(camp=camp, feature_id="consent", defaults={"enabled": True})
number = Participant.objects.count()
person = Participant.objects.create(camp=camp, first_name="Test", last_name=f"Konto {number}")
pin, _ = ParticipantPin.objects.get_or_create(participant=person)
pin.set_pin("482173")
pin.save()
rule, created = CampConsentDefinitionVersion.objects.get_or_create(
    camp=camp, key="signature", version=1,
    defaults={"kind": "rule", "title": "Testregel", "text": "Die Wege freihalten."},
)
if created:
    rule.publish()
ConsentSubmission.objects.create(
    profile=ConsentProfile.objects.create(participant=person), definition=rule,
    status="rejected", reviewed_at=timezone.now(), rejection_reason="Bitte erneut bestätigen.", signature_strokes=[[[50, 50], [150, 50]]],
)
print(camp.pk, person.pk, rule.pk, number)
`).trim().split(/\s+/);
  await openKiosk(page, prefix + "/login/");
  await page.getByLabel("Teilnehmer").selectOption("participant-" + person);
  await page.getByLabel("PIN:", { exact: true }).fill("482173");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await waitForPageFonts(page, prefix + "/consent/", javaScriptEnabled);
  await page.getByRole("link", { name: "Leseeinstellungen öffnen" }).click();
  await waitForPageFonts(page, prefix + "/consent/settings/", javaScriptEnabled);
  const summary = page.locator("summary").filter({ hasText: "Testregel" });
  await summary.press("Enter");
  await expect(summary).toBeFocused();
  const posts = [];
  page.on("request", request => {
    const path = new URL(request.url()).pathname;
    if (request.method() === "POST" && path.startsWith(prefix + "/consent/")) posts.push(path);
  });
  const revisions = () => JSON.parse(runDjangoShell(testInfo.workerIndex, `
import json
from billing.models import ConsentSubmission
entries = ConsentSubmission.objects.filter(profile__participant_id=${person}, definition_id=${version}).order_by("revision")
print(json.dumps(list(entries.values_list("revision", "status", "signature_strokes"))))
`));
  const alternative = page.getByRole("link", { name: "Ohne Zeichnen per Checkbox bestätigen" });
  return { summary, alternative, posts, camp, version, revisions, name: "Test Konto " + number };
}

const original = [1, "rejected", [[[50, 50], [150, 50]]]];

for (const central of [false, true]) {
  const prefix = central ? "/central/kiosk" : "/kiosk";
  test(`A signature in ${prefix} requires a stroke and an explicit check, then matches its review`,
    { tag: "@cross-browser" }, async ({ page, browserName }, testInfo) => {
      const phone = { width: 390, height: 844 };
      const desktop = { width: 1440, height: 900 };
      await page.setViewportSize(central ? desktop : phone);
      await page.emulateMedia({ colorScheme: central ? "dark" : "light" });
      const { summary, alternative, posts, camp, revisions, name } = await openDeclaration(page, testInfo, prefix);
      const form = page.locator("[data-consent-sign]");
      const check = form.getByRole("checkbox");
      const save = form.getByRole("button", { name: "Unterschrieben einreichen" });
      const clear = form.getByRole("button", { name: "Unterschrift zurücksetzen" });
      const canvas = form.locator("canvas");
      const signature = form.locator("[name=signature]");
      // The dark ink is part of the bitmap, so its paper must stay white even in forced colors.
      if (browserName === "chromium" && central) {
        await page.emulateMedia({ forcedColors: "active" });
        expect(await page.evaluate(() => matchMedia("(forced-colors: active)").matches)).toBe(true);
        await expect(canvas).toHaveCSS("background-color", "rgb(255, 255, 255)");
        await page.emulateMedia({ forcedColors: "none" });
      }
      await expect(check).not.toBeChecked();
      await expect(save).toBeDisabled();
      for (const target of [summary, alternative, clear, save, form.locator("label")]) {
        const box = await target.boundingBox();
        expect(Math.min(box.width, box.height)).toBeGreaterThanOrEqual(44);
      }
      const button = await save.boundingBox();
      expect((await alternative.boundingBox()).y - button.y - button.height).toBeGreaterThanOrEqual(8);
      await expect(save).toHaveAccessibleDescription(/unterschreib.*bestätig/i);
      await expect(form.getByRole("status")).toBeVisible();
      await expect(save).toHaveCSS("cursor", "not-allowed");
      const locked = await save.evaluate(element => getComputedStyle(element).backgroundColor);
      await save.hover();
      await expect(save).toHaveCSS("background-color", locked);
      const target = await save.boundingBox();
      await page.touchscreen.tap(target.x + target.width / 2, target.y + target.height / 2);
      await check.press("Space");
      await expect(check).toBeChecked();
      await check.press("Enter");
      await expect(save).toBeDisabled();
      await canvas.tap();
      await expect(save).toBeDisabled();
      await expect(signature).toHaveValue("[]");
      await expect(save).toHaveAccessibleDescription(/unterschreib/i);
      await check.press("Space");

      // Trace a synthetic, asymmetric line. Its shape on 600×180 paper must match the pointer path.
      async function draw(touch = false) {
        await canvas.evaluate(pad => pad.scrollIntoView({ block: "center" }));
        const { x, y, width, height } = await canvas.boundingBox();
        expect(height).toBeGreaterThanOrEqual(160);
        const line = [[12, 12], [width / 2, height / 2], [width - 12, 12], [width - 12, height - 12], [12, height - 12]];
        if (touch) {
          // Playwright's touchscreen only supports taps. Chromium also exposes actual touch drags.
          const cdp = await page.context().newCDPSession(page);
          for (const [index, [dx, dy]] of line.entries()) {
            await cdp.send("Input.dispatchTouchEvent", {
              type: index ? "touchMove" : "touchStart", touchPoints: [{ x: x + dx, y: y + dy }],
            });
          }
          await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
          await cdp.detach();
        } else {
          for (const [index, [dx, dy]] of line.entries()) {
            await page.mouse.move(x + dx, y + dy);
            if (index === 0) await page.mouse.down();
          }
          await page.mouse.up();
        }
        await expect(signature).not.toHaveValue("[]");
        const [path] = JSON.parse(await signature.inputValue());
        const scale = height / 180;
        expect(Math.abs((path[3][0] - path[0][0]) * .6 * scale - (width - 24))).toBeLessThan(2);
        expect(Math.abs((path[3][1] - path[0][1]) * .18 * scale - (height - 24))).toBeLessThan(2);
        return [path];
      }
      await draw(browserName === "chromium");
      await expect(save).toHaveAccessibleDescription(/bestätig/i);
      await expect(save).toBeDisabled();
      await check.tap();
      await expect(check).toBeChecked();
      await expect(save).toBeEnabled();
      await expect(save).not.toHaveCSS("background-color", locked);
      await clear.tap();
      await expect(signature).toHaveValue("[]");
      await expect(save).toBeDisabled();
      await expect(save).toHaveCSS("background-color", locked);
      await summary.press("Space");
      await expect(form).toBeHidden();
      await summary.tap();
      await expect(save).toBeDisabled();
      expect(posts).toEqual([]);
      expect(revisions()).toEqual([original]);

      const drawing = await draw();
      await check.check();
      const bitmap = await canvas.evaluate(pad => pad.toDataURL());
      const initial = await canvas.boundingBox();
      await page.setViewportSize(central ? phone : desktop);
      const rotated = await canvas.boundingBox();
      expect(rotated.width / rotated.height).toBeCloseTo(initial.width / initial.height, 2);
      expect(await canvas.evaluate(pad => pad.toDataURL()) === bitmap).toBe(true);
      await save.press("Enter");
      await waitForPageFonts(page, prefix + "/consent/");
      expect(posts).toEqual([prefix + "/consent/settings/"]);
      expect(revisions()).toEqual([original, [2, "submitted", drawing]]);

      await openAdmin(page);
      await page.goto(`/camps/${camp}/`);
      await openCampGroup(page, "consent");
      await page.locator("[data-camp-nav-group=consent]").getByRole("link", { name: /Einreichungen kontrollieren/ }).click();
      const card = page.locator(".consent-review-item").filter({ has: page.getByRole("heading", { name, exact: true }) });
      await card.locator("summary").first().press("Enter");
      const preview = card.locator("canvas[data-signature-source]");
      await expect(preview).toBeVisible();
      expect(await preview.evaluate(pad => pad.toDataURL()) === bitmap).toBe(true);
      if (browserName === "chromium" && central) {
        await page.emulateMedia({ forcedColors: "active" });
        await expect(preview).toHaveCSS("background-color", "rgb(255, 255, 255)");
      }
    });
}

for (const javaScriptEnabled of [true, false]) {
  test.describe(`Checkbox alternative (JavaScript ${javaScriptEnabled})`, () => {
    test.use({ javaScriptEnabled, viewport: { width: 320, height: 640 } });
    test("only the explicitly selected declaration is submitted", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
      const { alternative, version, posts, revisions } = await openDeclaration(page, testInfo, "/kiosk", javaScriptEnabled);
      if (!javaScriptEnabled) await expect(page.locator("[data-consent-sign]")).toBeHidden();
      await alternative.press("Enter");
      await expect(page).toHaveURL(`/kiosk/consent/#consent-title-${version}`);
      const card = page.locator(`article[aria-labelledby="consent-title-${version}"]`);
      const check = card.getByRole("checkbox");
      await expect(check).not.toBeChecked();
      expect(posts).toEqual([]);
      await check.press("Space");
      await card.getByRole("button", { name: "Bestätigung einreichen" }).tap();
      await expect(page.getByText("Deine Bestätigung wurde eingereicht.")).toBeVisible();
      expect(posts).toEqual(["/kiosk/consent/"]);
      expect(revisions()).toEqual([original, [2, "submitted", []]]);
    });
  });
}
