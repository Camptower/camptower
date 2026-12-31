const { randomUUID } = require("node:crypto");
const { expect, test, runDjangoShell, waitForPageFonts } = require("./fixtures");
const { openCampGroup, openCampNavigation } = require("./kioskAccess");

// The synthetic mail configuration and device registrations belong to this worker only.
const pushOrigin = "https://push.example.test";
test.use({ pushOrigins: pushOrigin });

// The worker handles navigation POSTs. Only tests that inspect the original
// redirect or hold a POST with page.route need a direct network connection.
const directPostTest = test.extend({ serviceWorkers: "block" });

async function waitForCampFonts(page, url, js) {
  if (js) return waitForPageFonts(page, url);
  // With scripts disabled Firefox does not settle the in-page fonts.ready promise.
  await page.waitForURL(url, { waitUntil: "load" });
  await expect.poll(() => page.evaluate(() => {
    document.body.getBoundingClientRect();
    return document.fonts.status;
  })).toBe("loaded");
}

async function openComposer(page, worker, {
  invoice = false, role = "Admin", size = 1, js = true, shared = false, requireWorker = false,
} = {}) {
  const name = "Versand " + randomUUID().slice(0, 8);
  const fixture = JSON.parse(runDjangoShell(worker, `
import json
from django.conf import settings
from billing.models import EmailConfiguration, PushSubscription
from billing.services import create_settlement_run
from tests.factories import CampFactory, ChargeFactory, GroupFactory, ParticipantFactory, UserFactory
assert not settings.WEB_PUSH_ENABLED
user = UserFactory(username="${name}", password="synthetic-test-42")
user.groups.add(GroupFactory(name="${role}"))
camp = CampFactory(name="${name}", year=2026)
config = EmailConfiguration.load()
config.enabled = True
config.host = "smtp.example.test"
config.from_email = "camp@example.test"
config.save()
for i in range(${size}):
    email = f"kontakt{i}@example.test" if i != 1 else ""
    if ${shared ? "True" : "False"} and i == 2:
        email = "KONTAKT0@example.test"
    person = ParticipantFactory(camp=camp, first_name=f"Person {i:02}", last_name="Muster",
                                email=email)
    if i == 1:
        PushSubscription.objects.create(participant=person, endpoint=f"${pushOrigin}/{camp.pk}",
                                        p256dh="key", auth="auth")
    if ${invoice ? "True" : "False"}:
        ChargeFactory(participant=person)
run = create_settlement_run(camp, user) if ${invoice ? "True" : "False"} else None
print(json.dumps({"camp": camp.pk, "run": run.pk if run else None}))
`, { WEB_PUSH_ALLOWED_ORIGINS: pushOrigin }));
  const path = invoice ? `/settlements/runs/${fixture.run}/email/` : `/camps/${fixture.camp}/emails/information/`;
  const posts = [];
  const submitters = [];
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error") errors.push(message.text());
    if (message.text().startsWith("submitter:")) submitters.push(message.text().slice(10));
  });
  page.on("requestfailed", request => errors.push(`${request.method()} ${request.url()} ${request.failure().errorText}`));
  page.on("response", response => {
    const request = response.request();
    if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`);
    if (request.method() === "POST" && new URL(request.url()).pathname === path) {
      posts.push([new URLSearchParams(request.postData()).get("action"), response.status()]);
    }
  });
  if (js) {
    await page.addInitScript(() => document.addEventListener("submit", event => {
      if (event.submitter?.name === "action") console.info("submitter:" + event.submitter.value);
    }, true));
  }
  await page.goto("/login/");
  if (requireWorker) {
    // A navigation committed during clients.claim() can miss the first controller.
    await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller?.state)).toBe("activated");
  }
  await page.locator("#id_username").fill(name);
  await page.locator("#id_password").fill("synthetic-test-42");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  // Leaving either camp page early can cancel font requests, even with page scripts disabled.
  await waitForCampFonts(page, "/camps/", js);
  await page.getByRole("link", { name, exact: true }).click();
  await waitForCampFonts(page, page.url(), js);
  if (invoice) {
    if (js) await openCampGroup(page, "finance");
    else await page.locator('[data-camp-nav-group="finance"] > summary').click();
    await page.getByRole("link", { name: "Abrechnungsläufe & Kostenstellen" }).click();
    await page.getByRole("link", { name: "V1", exact: true }).click();
    await page.getByRole("link", { name: "Rechnungen versenden" }).click();
  } else {
    if (js && role !== "Huebers") await openCampNavigation(page);
    await page.getByRole("link", { name: role === "Huebers" ? "Benachrichtigung senden" : "Information versenden" }).click();
  }
  await expect(page).toHaveURL(new RegExp(path + "$"));
  const stored = () => JSON.parse(runDjangoShell(worker, `
import json
from billing.models import CampAnnouncement, EmailBatch, EmailDelivery, PushMessage
camp_id = ${fixture.camp}
print(json.dumps([
    EmailBatch.objects.filter(camp_id=camp_id).count(),
    list(EmailDelivery.objects.filter(batch__camp_id=camp_id).values_list("recipient_email", "status", "subject")),
    list(PushMessage.objects.filter(camp_id=camp_id).values_list("subscription__participant__first_name", "status")),
    CampAnnouncement.objects.filter(camp_id=camp_id).count(),
]))
`));
  return { posts, submitters, errors, stored, run: fixture.run };
}

async function checkHitTarget(locator) {
  const hit = await locator.evaluate(el => {
    const { left, top, width, height } = el.getBoundingClientRect();
    return width >= 44 && height >= 44 && el.contains(document.elementFromPoint(left + width / 2, top + height / 2));
  });
  expect(hit).toBe(true);
}

async function checkTargets(page) {
  const dimensions = await page.locator(".email-recipient-form").evaluate(form => {
    const labels = [...form.querySelectorAll("label:has(input:is([type=checkbox],[type=radio]))")];
    return {
      overflow: document.documentElement.scrollWidth - innerWidth,
      undersized: labels.filter(label => {
        const rect = label.getBoundingClientRect();
        return rect.width < 44 || rect.height < 44;
      }).length,
      oversized: labels.filter(label => label.querySelector("input").getBoundingClientRect().width > 20).length,
    };
  });
  expect(dimensions).toEqual({ overflow: 0, undersized: 0, oversized: 0 });
}

for (const js of [true, false]) {
  for (const invoice of [false, true]) {
    for (const mobile of [false, true]) {
      const mode = mobile ? "mobile" : "desktop";
      const scheme = invoice === mobile ? "dark" : "light";
      test.describe(`${invoice ? "Invoices" : "Information"} · ${mode} · ${js ? "JS" : "no JS"}`, () => {
        test.use({
          javaScriptEnabled: js,
          viewport: mobile ? { width: 390, height: 884 } : { width: 1280, height: 1024 },
          colorScheme: scheme,
          hasTouch: mobile,
        });
        directPostTest("Enter in the subject only previews a deliberate selection", { tag: "@cross-browser" }, async ({ page }, info) => {
          const size = invoice ? 1 : 36;
          const { posts, submitters, errors, stored } = await openComposer(page, info.workerIndex, { invoice, js, size });
          const choices = page.locator(`input[name="${invoice ? "settlements" : "participants"}"]`);
          const selected = choices.and(page.locator(":checked"));
          const subject = page.getByRole("textbox", { name: "Betreff" });
          const confirm = page.getByRole("button", { name: "Versand verbindlich bestätigen" });
          const back = page.getByRole("button", { name: "Zurück zur Auswahl" });
          await expect(choices).toHaveCount(size);
          await expect(selected).toHaveCount(0);
          await expect(page.locator('input[name="channels"]:checked')).toHaveCount(0);
          await expect(confirm).toHaveCount(0);
          await checkTargets(page);
          if (!invoice) {
            await page.getByRole("radio", { name: "Nur E-Mail" }).check();
            await page.getByLabel("Nachricht").fill("Treffpunkt an der Halle.");
          }
          await page.getByRole("button", { name: invoice ? /Alle Rechnungen/ : /Alle Personen/ }).click();
          await expect(selected).toHaveCount(size);
          await subject.press("Enter");
          await expect(page.getByRole("heading", { name: "Versandvorschau" })).toBeVisible();
          await expect(subject).toHaveCount(0);
          await expect(confirm).toBeEnabled();
          await expect(page.locator(".admin-content tbody tr")).toHaveCount(invoice ? 1 : 35);
          if (js) {
            const filter = page.locator(".email-preview .table-tools input");
            await expect(filter).toHaveCSS("min-height", "44px");
            await expect(filter).toHaveCSS("border-radius", "8px");
            await filter.fill("kontakt0");
            await filter.press("Enter");
            await expect(page.locator(".email-preview tbody tr:visible")).toHaveCount(1);
            expect(posts).toEqual([["select_all", 200], ["preview", 200]]);
          }
          await back.click();
          await expect(selected).toHaveCount(size);
          await expect(confirm).toHaveCount(0);
          if (!invoice) {
            await expect(page.getByRole("radio", { name: "Nur E-Mail" })).toBeChecked();
            await expect(page.getByLabel("Nachricht")).toHaveValue("Treffpunkt an der Halle.");
          }
          await page.getByRole("button", { name: "Auswahl aufheben" }).click();
          await expect(selected).toHaveCount(0);
          await choices.first().check();
          await subject.fill("Neuer Treffpunkt");
          await subject.press("Enter");
          await expect(confirm).toBeEnabled();
          await expect(page.locator(".admin-content")).toContainText("Neuer Treffpunkt");
          await expect(page.getByText("kontakt0@example.test", { exact: true })).toBeVisible();
          await expect(page.locator(".admin-content tbody tr")).toHaveCount(1);
          expect(posts).toEqual([["select_all", 200], ["preview", 200], ["edit", 200], ["clear", 200], ["preview", 200]]);
          expect(stored()).toEqual([0, [], [], 0]);
          await checkTargets(page);
          await back.focus();
          await page.keyboard.press("Tab");
          await expect(confirm).toBeFocused();
          await expect(confirm).toBeInViewport();
          await checkHitTarget(confirm);
          if (mobile) await confirm.tap();
          else await page.keyboard.press("Enter");
          await expect(page.getByRole("heading", { name: /· Versandauftrag/ })).toBeVisible();
          expect(posts.filter(([action]) => action === "confirm")).toEqual([["confirm", 302]]);
          if (js) expect(submitters).toEqual(posts.map(([action]) => action));
          expect(stored()).toEqual([1, [["kontakt0@example.test", "pending", "Neuer Treffpunkt"]], [], 0]);
          expect(errors).toEqual([]);
        });
      });
    }
  }
}

for (const role of ["Bearbeiter", "Huebers"]) {
  test.describe(`${role} · limited addresses`, () => {
    test.use({ viewport: { width: 390, height: 884 }, hasTouch: true, colorScheme: "dark" });
    test("Only authorized address data and a reachable confirmation result", { tag: "@cross-browser" }, async ({ page }, info) => {
      const { stored, errors } = await openComposer(page, info.workerIndex, { role });
      await expect(page.locator(".admin-content")).toContainText("E-Mail hinterlegt");
      expect(await page.content()).not.toContain("kontakt0@example.test");
      await page.getByLabel("Nachricht").fill("Treffpunkt an der Halle.");
      await page.getByRole("radio", { name: "Nur E-Mail" }).check();
      await page.getByRole("checkbox", { name: /Person 00/ }).check();
      const preview = page.getByRole("button", { name: "Versandvorschau anzeigen" });
      await page.keyboard.press("Tab");
      await expect(preview).toBeFocused();
      await checkHitTarget(preview);
      await preview.tap();
      await expect(page.getByText("E-Mail-Adresse geschützt")).toBeVisible();
      expect(await page.content()).not.toContain("kontakt0@example.test");
      await page.getByRole("button", { name: "Versand verbindlich bestätigen" }).tap();
      await expect(page.locator(".message")).toContainText("Versand vorgemerkt");
      expect(await page.content()).not.toContain("kontakt0@example.test");
      expect(stored()).toEqual([1, [["kontakt0@example.test", "pending", expect.stringContaining("Information")]], [], 0]);
      expect(errors).toEqual([]);
    });
  });
}

for (const js of [true, false]) {
  test.describe(`Push only · ${js ? "JS" : "no JS"}`, () => {
    test.use({ javaScriptEnabled: js, viewport: { width: 390, height: 884 }, hasTouch: true });
    test("A registered device without email can be reviewed and queued", { tag: "@cross-browser" }, async ({ page }, info) => {
      const { stored, errors } = await openComposer(page, info.workerIndex, { js, size: 2 });
      await page.getByRole("radio", { name: "Nur Push" }).check();
      await page.getByLabel("Nachricht").fill("Treffpunkt an der Halle.");
      const unavailable = page.getByRole("checkbox", { name: /Person 00/ });
      await unavailable.check();
      await page.getByRole("button", { name: "Versandvorschau anzeigen" }).tap();
      await expect(page.getByText(/Kein aktives Gerät/)).toBeVisible();
      await expect(page.locator(".email-selection > .errorlist")).toHaveCSS("margin-bottom", "0px");
      const confirm = page.getByRole("button", { name: "Versand verbindlich bestätigen" });
      await expect(confirm).toHaveCount(0);
      await unavailable.uncheck();
      await page.getByRole("checkbox", { name: /Person 01.*Keine E-Mail/ }).check();
      await page.getByRole("button", { name: "Versandvorschau anzeigen" }).tap();
      await expect(page.getByRole("heading", { name: "Versandvorschau" })).toBeVisible();
      await expect(page.locator(".admin-content")).toContainText("1 Gerät");
      expect(await page.content()).not.toContain("push.example.test");
      expect(stored()).toEqual([0, [], [], 0]);
      await confirm.tap();
      await expect(page.locator(".message")).toContainText("Versand vorgemerkt");
      expect(stored()).toEqual([0, [], [["Person 01", "pending"]], 0]);
      expect(errors).toEqual([]);
    });
  });
}

for (const invoice of [false, true]) {
  test(`The service worker preserves ${invoice ? "invoice" : "information"} preview and a single confirmation`, { tag: "@cross-browser" }, async ({ page }, info) => {
    const { stored, submitters, errors } = await openComposer(page, info.workerIndex, { invoice, requireWorker: true });
    await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBeTruthy();
    if (!invoice) {
      await page.getByRole("radio", { name: "Nur E-Mail" }).check();
      await page.getByLabel("Nachricht").fill("Treffpunkt an der Halle.");
    }
    await page.getByRole("checkbox", { name: /Person 00/ }).check();
    const subject = page.getByLabel("Betreff");
    await subject.fill("Neuer Treffpunkt");
    await subject.press("Enter");
    await expect(page.getByRole("heading", { name: "Versandvorschau" })).toBeVisible();
    expect(submitters).toEqual(["preview"]);
    expect(stored()).toEqual([0, [], [], 0]);

    await page.getByRole("button", { name: "Versand verbindlich bestätigen" }).click();
    await expect(page).toHaveURL(/\/emails\/batches\/\d+\/$/);
    await page.reload();
    await expect(page.getByRole("heading", { name: /· Versandauftrag/ })).toBeVisible();
    expect(submitters).toEqual(["preview", "confirm"]);
    expect(stored()).toEqual([1, [["kontakt0@example.test", "pending", "Neuer Treffpunkt"]], [], 0]);
    expect(errors).toEqual([]);
  });

  test(`Empty ${invoice ? "invoice" : "information"} selection cannot be confirmed`, { tag: "@cross-browser" }, async ({ page }, info) => {
    const { stored, errors, posts } = await openComposer(page, info.workerIndex, { size: 0, invoice });
    await expect(page.getByText(invoice ? /Keine Rechnungen mit gültiger/ : /Keine Personen/)).toBeVisible();
    await expect(page.getByRole("button", { name: /Alle Personen|Alle Rechnungen|verbindlich bestätigen/ })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Versandvorschau anzeigen" })).toBeDisabled();
    await page.getByLabel("Betreff").press("Enter");
    expect(posts).toEqual([]);
    expect(stored()).toEqual([0, [], [], 0]);
    expect(errors).toEqual([]);
  });
}

directPostTest("Shared email, push and a camp-wide announcement stay separate through confirmation", { tag: "@cross-browser" }, async ({ page }, info) => {
  const { stored, errors, posts } = await openComposer(page, info.workerIndex, { size: 3, shared: true });
  const body = page.getByLabel("Nachricht");
  await body.fill("Briefing");
  await body.press("Enter");
  await body.pressSequentially("Um 9 Uhr.");
  await expect(body).toHaveValue("Briefing\nUm 9 Uhr.");
  await page.getByRole("button", { name: /Alle Personen \(3\)/ }).click();
  await expect(page.locator('input[name="channels"]:checked')).toHaveCount(0);
  await page.getByLabel("Betreff").press("Enter");
  await expect(page.locator('input[name="channels"]:invalid')).toHaveCount(3);
  expect(posts).toEqual([["select_all", 200]]);
  await page.getByRole("radio", { name: "E-Mail & Push" }).check();
  const kiosk = page.getByRole("checkbox", { name: /gesamte Lager/ });
  await expect(kiosk).not.toBeChecked();
  await kiosk.check();
  await page.getByRole("button", { name: "Versandvorschau anzeigen" }).click();
  await expect(page.locator(".email-preview tbody tr")).toHaveCount(1);
  await expect(page.locator(".email-preview tbody")).toContainText("Person 00 Muster, Person 02 Muster");
  const action = page.locator(".email-recipient-form");
  await expect(action).toContainText("3 Personen ausgewählt");
  await expect(action).toContainText("1 E-Mail-Adresse und 1 Gerät");
  await expect(action).toContainText("im Kiosk für das gesamte Lager");
  await expect(action.locator(".message.warning")).toHaveCSS("background-color", "rgb(255, 247, 237)");
  await page.locator(".email-preview .table-tools input").press("Enter");
  await page.getByRole("button", { name: "Zurück zur Auswahl" }).click();
  await expect(body).toHaveValue("Briefing\nUm 9 Uhr.");
  await expect(kiosk).toBeChecked();
  await expect(page.getByRole("radio", { name: "E-Mail & Push" })).toBeChecked();
  await page.getByLabel("Betreff").press("Enter");
  const confirm = page.getByRole("button", { name: "Versand verbindlich bestätigen" });
  await expect(confirm).toBeEnabled();
  expect(posts).toEqual([["select_all", 200], ["preview", 200], ["edit", 200], ["preview", 200]]);

  // Observe the old document at submit. Playwright waits for navigation on later DOM queries.
  await page.evaluate(() => document.addEventListener("submit", () => {
    queueMicrotask(() => console.info("success-at-submit:" + document.querySelectorAll(".message.success").length));
  }, { once: true }));
  const atSubmit = page.waitForEvent("console", message => message.text().startsWith("success-at-submit:"));
  let pending;
  await page.route("**/emails/information/", async route => {
    pending = [new URLSearchParams(route.request().postData()).get("action"), stored()];
    await route.continue();
  }, { times: 1 });
  await confirm.click();
  expect((await atSubmit).text()).toBe("success-at-submit:0");
  expect(pending).toEqual(["confirm", [0, [], [], 0]]);
  await expect(page.getByRole("heading", { name: "Information · Versandauftrag" })).toBeVisible();
  expect(posts.filter(([action]) => action === "confirm")).toEqual([["confirm", 302]]);
  expect(stored()).toEqual([1, [["kontakt0@example.test", "pending", expect.stringContaining("Information")]], [["Person 01", "pending"]], 1]);
  expect(errors).toEqual([]);
});

directPostTest("A queued invoice blocks the batch and a resend needs its own decision", { tag: "@cross-browser" }, async ({ page }, info) => {
  await page.emulateMedia({ colorScheme: "dark" });
  const { stored, errors, posts, run } = await openComposer(page, info.workerIndex, { size: 3, shared: true, invoice: true });
  runDjangoShell(info.workerIndex, `
from billing.models import EmailDelivery, SettlementRun
from billing.email_delivery import queue_settlement_email_batch
from django.utils import timezone
run = SettlementRun.objects.get(pk=${run})
first, _, last = run.settlements.order_by("participant_name")
batch = queue_settlement_email_batch(run=run, settlement_ids=[first.pk, last.pk], created_by=run.calculated_by,
                                     subject="Früherer Lauf", body="Test")
batch.deliveries.filter(settlement=last).update(status=EmailDelivery.Status.SENT, sent_at=timezone.now())
`);
  const preview = page.getByRole("button", { name: "Versandvorschau anzeigen" });
  const confirm = page.getByRole("button", { name: "Versand verbindlich bestätigen" });
  const resend = page.getByRole("checkbox", { name: "Bereits versendete Rechnungen erneut senden" });
  await expect(page.getByText(/Vom Versand ausgeschlossen/)).toContainText("Person 01");
  await page.getByRole("button", { name: /Alle Rechnungen \(2\)/ }).click();
  await preview.click();
  await expect(page.locator(".email-recipient-form")).toContainText("2 Rechnungen als PDF an 1 E-Mail-Adresse");
  await expect(confirm).toBeDisabled();
  await expect(resend).toHaveCount(0);
  await expect(page.getByText(/bereits zum Versand vorgemerkt und kann/)).toBeVisible();
  await expect(page.locator(".email-preview .message.warning")).toHaveCSS("background-color", "rgb(59, 45, 23)");
  await page.getByRole("button", { name: "Zurück zur Auswahl" }).click();
  await page.getByRole("checkbox", { name: /Person 00/ }).uncheck();
  await preview.click();
  await expect(resend).not.toBeChecked();
  await confirm.click();
  await expect(resend).toBeFocused();
  expect(posts.some(([action]) => action === "confirm")).toBe(false);
  expect(stored()[1]).toHaveLength(2);
  await resend.check();
  await confirm.click();
  await expect(page.getByRole("heading", { name: "Rechnung · Versandauftrag" })).toBeVisible();
  expect(posts.filter(([action]) => action === "confirm")).toEqual([["confirm", 302]]);
  const [batches, deliveries, pushes, announcements] = stored();
  expect([batches, deliveries.length, pushes, announcements]).toEqual([2, 3, [], 0]);
  expect(deliveries).toContainEqual(["kontakt0@example.test", "pending", expect.stringContaining("Abrechnung")]);
  expect(errors).toEqual([]);
});
