const http = require("node:http");
const { dragAcrossBackdrop, runDjangoShell, expect, expectContrast, expectEmptyCheckboxEdge, expectForcedDialogFocus, test: base, waitForPageFonts } = require("./fixtures");
const { KIOSK_ACCESS_PIN, openKiosk } = require("./kioskAccess");

// A service worker can follow a redirect before the browser emits a page response.
// Observe the actual Django statuses on loopback, without changing the HTML, CSP or cookies.
const test = base.extend({
  registrationServer: async ({ djangoServer }, use) => {
    const gate = { posts: [], holdLogin: false };
    const ready = new Promise(resolve => { gate.release = resolve; });
    const proxy = http.createServer((request, response) => {
      const upstream = http.request({
        hostname: "127.0.0.1", port: new URL(djangoServer).port, path: request.url,
        method: request.method, headers: request.headers,
      }, async source => {
        if (request.method === "POST" && request.url.endsWith("/register/")) gate.posts.push(source.statusCode);
        response.writeHead(source.statusCode, source.headers);
        if (!gate.holdLogin || !request.url.endsWith("/login/") || source.statusCode !== 200) {
          return source.pipe(response);
        }
        // Send the visible button first, hold back the shared dialog listeners.
        const chunks = [];
        for await (const chunk of source) chunks.push(chunk);
        const html = Buffer.concat(chunks);
        const split = html.indexOf('<dialog id="self-registration-dialog"');
        if (split < 0) return response.end(html);
        response.write(html.subarray(0, split));
        await ready;
        response.end(html.subarray(split));
      });
      upstream.on("error", () => response.destroy());
      request.pipe(upstream);
    });
    await new Promise(ready => proxy.listen(0, "127.0.0.1", ready));
    gate.origin = `http://localhost:${proxy.address().port}`;
    try {
      await use(gate);
    } finally {
      gate.release();
      proxy.close();
      proxy.closeAllConnections();
    }
  },
});

async function seedKioskLayoutCamp(testInfo) {
  runDjangoShell(testInfo.workerIndex, `
from datetime import timedelta
from django.utils import timezone
from billing.models import Camp, CampFeatureOverride, CampKioskAccess, Participant, ParticipantPin

today = timezone.localdate()
camp, _ = Camp.objects.get_or_create(name="E2E-Kiosk-Layout", year=today.year)
camp.starts_on = today - timedelta(days=1)
camp.ends_on = today + timedelta(days=2)
camp.is_active = True
camp.save()
access, _ = CampKioskAccess.objects.get_or_create(camp=camp)
access.set_pin("${KIOSK_ACCESS_PIN}")
access.save()
participant, _ = Participant.objects.get_or_create(camp=camp, first_name="Mira", last_name="Layout")
pin, _ = ParticipantPin.objects.get_or_create(participant=participant)
pin.set_pin("246810")
pin.save()
CampFeatureOverride.objects.update_or_create(
    camp=camp, feature_id="self_registration", defaults={"enabled": True}
)
`);
}

function bottom(box) {
  return box.y + box.height;
}

function right(box) {
  return box.x + box.width;
}

for (const [prefix, mode] of [["/kiosk", "private"], ["/central/kiosk", "central"]]) {
  test(`${mode} kiosk PIN login keeps registration by participant selection in portrait and landscape`, async ({ page }, testInfo) => {
    await seedKioskLayoutCamp(testInfo);
    for (const [width, height] of [[1280, 900], [844, 390], [740, 390], [390, 844]]) {
      await page.context().clearCookies();
      await page.setViewportSize({ width, height });
      const response = await page.goto(`${prefix}/`);
      expect(response.status(), "the layout fixture serves the camp access form").toBe(200);
      await expect(page.getByRole("heading", { name: "Lager-PIN eingeben" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Installieren" })).toHaveCount(0);
      const accessAppearance = page.locator(".appearance-popover > summary");
      await accessAppearance.press("Enter");
      const tracks = page.locator(".appearance-popover[open] .appearance-switch__track");
      await expect(tracks).toHaveCount(2);
      const positions = await tracks.evaluateAll(nodes => nodes.map(node => node.getBoundingClientRect().right));
      expect(Math.abs(positions[0] - positions[1])).toBeLessThanOrEqual(1);
      expect(Math.max(...positions)).toBeLessThanOrEqual(width);
      await accessAppearance.press("Enter");
      const pad = page.getByRole("group", { name: "PIN-Ziffernfeld" });
      await expect(pad.getByRole("button")).toHaveCount(12);
      const field = page.getByLabel("Lager-PIN");
      if (width === 1280 || width === 390) {
        for (const digit of KIOSK_ACCESS_PIN) {
          await pad.getByRole("button", { name: digit, exact: true }).click();
        }
        await expect(field).toHaveValue(KIOSK_ACCESS_PIN);
      } else {
        await field.fill(KIOSK_ACCESS_PIN);
      }
      await page.getByRole("button", { name: "Weiter", exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${prefix}/login/$`));

      await expect(page.getByRole("heading", { name: "Kiosk öffnen" })).toBeVisible();
      await expect(page.locator(".kiosk-login-card__hero p")).not.toContainText("Persönliche PIN");
      const registration = page.getByRole("button", { name: "Selbst registrieren", exact: true });
      const dialog = page.getByRole("dialog", { name: "Selbstregistrierung", exact: true });
      await expect(registration).toHaveCount(1);
      await expect(registration).toBeInViewport();
      await registration.click();
      const heading = dialog.getByRole("heading", { name: "Selbstregistrierung" });
      await expect(heading).toBeVisible();
      // The dialog sets its initial focus in the next animation frame.
      await expect(heading).toBeFocused();
      await dialog.getByRole("button", { name: "Abbrechen", exact: true }).press("Enter");
      await expect(dialog).toBeHidden();
      await expect(registration).toBeFocused();

      const participant = page.getByLabel("Teilnehmer");
      const pin = page.getByLabel("PIN:", { exact: true });
      const keypad = page.getByRole("group", { name: "PIN-Ziffernfeld" });
      const submit = page.getByRole("button", { name: "Anmelden", exact: true });
      await expect(keypad).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      const [participantBox, registerBox, pinBox, keypadBox, submitBox] = await Promise.all(
        [participant, registration, pin, keypad, submit].map(control => control.boundingBox())
      );
      expect(bottom(participantBox)).toBeLessThanOrEqual(registerBox.y);
      expect(registerBox.x).toBeGreaterThanOrEqual(participantBox.x - 2);
      expect(right(registerBox)).toBeLessThanOrEqual(right(participantBox) + 2);

      expect(keypadBox.y - bottom(pinBox)).toBeCloseTo(8, 0);
      expect(keypadBox.x).toBeCloseTo(pinBox.x, 0);
      expect(right(keypadBox)).toBeCloseTo(right(pinBox), 0);
      expect(bottom(keypadBox)).toBeLessThanOrEqual(submitBox.y);
      if (width > height) {
        expect(right(participantBox)).toBeLessThanOrEqual(pinBox.x);
        expect(Math.abs((submitBox.x + right(submitBox)) / 2 - width / 2)).toBeLessThanOrEqual(2);
        expect(submitBox.x).toBeLessThanOrEqual(participantBox.x + 2);
        expect(right(submitBox)).toBeGreaterThanOrEqual(right(keypadBox) - 2);
      } else {
        expect(bottom(registerBox)).toBeLessThanOrEqual(pinBox.y);
      }

      const keySizes = await keypad.getByRole("button").evaluateAll(keys => keys.map(key => {
        const { width, height } = key.getBoundingClientRect();
        return Math.min(width, height);
      }));
      expect(keySizes).toHaveLength(12);
      expect(Math.min(...keySizes)).toBeGreaterThanOrEqual(44);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
      await page.screenshot({ path: testInfo.outputPath(`kiosk-pin-${mode}-${width}x${height}.png`) });

      await expect(page.locator("[data-pwa-install]")).toHaveCount(0);
      const appearance = page.getByRole("contentinfo").getByLabel("Darstellungseinstellungen", { exact: true });
      const darkMode = page.getByRole("switch", { name: "Dunkles Farbschema" });
      await appearance.press("Enter");
      await expect(darkMode).toBeVisible();
      await expect(page.getByRole("switch", { name: "Hoher Kontrast" })).toBeVisible();
      await appearance.press("Enter");
      await expect(darkMode).toBeHidden();

      await participant.selectOption({ label: "Mira Layout" });
      await pin.fill("246810");
      await submit.click();
      await expect(page.getByRole("heading", { name: "Mira Layout", exact: true })).toBeVisible();
    }
  });
}

async function expectReadableRegistration(button) {
  const { foreground, background } = await button.evaluate(node => ({
    foreground: getComputedStyle(node).color,
    background: getComputedStyle(node).backgroundColor,
  }));
  expectContrast(foreground, background, 4.5);
}

async function expectFocusedTariff(box) {
  await expect(box).toBeFocused();
  await expect.poll(() => box.evaluate(input => {
    const rect = input.getBoundingClientRect();
    const label = input.closest("label").getBoundingClientRect();
    const footer = input.closest("form").querySelector(".wizard-footer").getBoundingClientRect();
    return label.top >= 0 && label.bottom <= footer.top && rect.bottom <= footer.top &&
      document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2) === input;
  })).toBe(true);
}

test.describe("self-registration at the camp gate", () => {
  test.use({ hasTouch: true, viewport: { width: 390, height: 844 } });

  test("rotating the kiosk keeps the focused tariff above the sticky actions", { tag: "@cross-browser" }, async ({ page }, info) => {
    await seedKioskLayoutCamp(info);
    await openKiosk(page, "/central/kiosk/");
    const trigger = page.getByRole("button", { name: "Selbst registrieren" });
    await trigger.tap();
    const dialog = page.locator("#self-registration-dialog:modal");
    await expect(dialog.locator("h2")).toBeFocused();
    await dialog.locator('[name="first_name"]').fill("Mira");
    await dialog.locator('[name="last_name"]').fill("Prüflager");
    const next = dialog.getByRole("button", { name: "Weiter" });
    await next.tap();
    await next.tap();
    await expect(dialog.getByRole("heading", { name: "Status & Ermäßigungen" })).toBeFocused();
    const first = dialog.getByRole("checkbox").first();
    await page.keyboard.press("Tab");
    await expectFocusedTariff(first);
    await page.setViewportSize({ width: 568, height: 320 });
    await expectFocusedTariff(first);
    await page.keyboard.press("Tab");
    await expectFocusedTariff(dialog.getByRole("checkbox").nth(1));
    await page.keyboard.press("Shift+Tab");
    await expectFocusedTariff(first);
    await expectForcedDialogFocus(first);
    await page.keyboard.press("Escape");
    await expect(trigger).toBeFocused();
  });

  for (const [prefix, mode] of [["/kiosk", "private"], ["/central/kiosk", "central"]]) {
    test(`${mode} registration handles the first tap while the login HTML is still loading`, { tag: "@cross-browser" }, async ({ page, registrationServer }, info) => {
      await seedKioskLayoutCamp(info);
      registrationServer.holdLogin = true;
      await page.goto(`${registrationServer.origin}${prefix}/`);
      await page.getByLabel("Lager-PIN").fill(KIOSK_ACCESS_PIN);
      const next = page.getByRole("button", { name: "Weiter" });
      await next.scrollIntoViewIfNeeded();
      const box = await next.boundingBox();
      // Let the resulting navigation remain in flight.
      await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2);
      const trigger = page.getByRole("button", { name: "Selbst registrieren", exact: true });
      await expect(trigger).toBeInViewport();
      expect(await page.evaluate(() => document.readyState === "loading" && !window.kioskDialogs)).toBe(true);
      await expect(page.locator("#self-registration-dialog")).toHaveCount(0);
      await trigger.tap();
      await expect(trigger).toHaveAttribute("aria-busy", "true");
      registrationServer.release();
      await page.waitForLoadState("load");
      await expect(page.locator("dialog:modal")).toHaveCount(1);
      await expect(page.getByRole("heading", { name: "Selbstregistrierung" })).toBeFocused();
      await expect(trigger).not.toHaveAttribute("aria-busy");
      await page.setViewportSize({ width: 1440, height: 960 });
      const firstName = page.locator('#self-registration-dialog:modal [name="first_name"]');
      await firstName.fill("Entwurf");
      await dragAcrossBackdrop(page, page.locator("#self-registration-dialog:modal"));
      await expect(firstName).toBeVisible();
      await expect(firstName).toHaveValue("Entwurf");
      await page.keyboard.press("Escape");
      await expect(trigger).toBeFocused();
      expect(registrationServer.posts).toEqual([]);
    });

    test(`${mode} registration responds to one tap on the first and cached login`, { tag: "@cross-browser" }, async ({ page }, info) => {
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      page.on("requestfailed", request => errors.push(request.failure().errorText));
      page.on("request", request => {
        if (request.url().endsWith("/register/")) errors.push("unexpected registration");
      });
      await seedKioskLayoutCamp(info);
      await page.emulateMedia({ colorScheme: "dark" });
      await openKiosk(page, `${prefix}/`);
      const start = page.getByRole("button", { name: "Selbst registrieren", exact: true });
      const dialog = page.locator("#self-registration-dialog:modal");
      for (const cached of [false, true]) {
        if (cached) {
          await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));
          const style = page.locator('link[rel="stylesheet"][href*="/billing/app-v8"]');
          expect(await style.evaluate(async link => (await caches.match(link.href))?.ok)).toBe(true);
          await page.reload();
          await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller?.scriptURL)).toContain(`${prefix}/service-worker.js`);
        }
        await start.tap();
        await expect(dialog.getByRole("heading", { name: "Selbstregistrierung" })).toBeFocused();
        await dialog.getByRole("button", { name: "Abbrechen" }).tap();
        await expect(start).toBeFocused();
      }
      for (const colorScheme of ["dark", "light"]) {
        await page.emulateMedia({ colorScheme });
        await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
        await page.mouse.move(1, 1);
        await page.getByLabel("Teilnehmer").focus();
        await expectReadableRegistration(start);
        await page.keyboard.press("Tab");
        await expect(start).toBeFocused();
        await expectReadableRegistration(start);
        await start.hover();
        await expectReadableRegistration(start);
        await page.mouse.down();
        await expect(start).toHaveCount(1);
        expect(await start.evaluate(button => button.matches(":active"))).toBe(true);
        await expectReadableRegistration(start);
        await page.mouse.up();
        await expect(dialog).toBeVisible();
        await page.keyboard.press("Escape");
        await expect(start).toBeFocused();
      }
      await expectForcedDialogFocus(start);
      expect(errors).toEqual([]);
    });

    test(`${mode} registration keeps the failed PIN step modal and submits only for approval`, { tag: "@cross-browser" }, async ({ page, registrationServer }, info) => {
      await seedKioskLayoutCamp(info);
      const { posts } = registrationServer;
      await openKiosk(page, `${registrationServer.origin}${prefix}/`);
      const start = page.getByRole("button", { name: "Selbst registrieren", exact: true });
      await start.press("Enter");
      const dialog = page.locator("#self-registration-dialog:modal");
      await expect(dialog.locator("h2")).toBeFocused();
      const field = name => dialog.locator(`[name="${name}"]`);
      const firstName = mode === "private" ? "Privat" : "Zentral";
      await field("first_name").fill(firstName);
      await field("last_name").fill("Prüflager");
      await field("email").fill("kiosk@example.invalid");
      await field("phone").fill("01234");
      const next = dialog.getByRole("button", { name: "Weiter", exact: true });
      const back = dialog.getByRole("button", { name: "Zurück", exact: true });
      const active = dialog.locator("[aria-current=step]");
      const step = async target => {
        await expect(active).toHaveAttribute("data-wizard-step-indicator", String(target));
        await expect(dialog.locator(".wizard-progress__step.is-completed")).toHaveCount(target - 1);
        await expect(dialog.locator(".wizard-step:visible")).toHaveAttribute("data-wizard-step", String(target));
        const title = dialog.locator(`[data-wizard-step="${target}"] h3`);
        await expect(title).toBeFocused();
        await expect(dialog.getByRole("status")).toHaveText(`Schritt ${target} von 4: ${await title.innerText()}`);
      };
      await next.press("Enter");
      await step(2);
      await back.press("Enter");
      await step(1);
      // Enter inside a text field must not send a partial registration.
      await field("last_name").press("Enter");
      await step(2);
      expect(posts).toEqual([]);
      await back.press("Enter");
      await next.press("Enter");
      await step(2);
      const arrival = await field("arrival_date").getAttribute("min");
      const departure = await field("departure_date").getAttribute("max");
      await field("arrival_date").fill(arrival);
      await field("departure_date").fill(departure);
      await expect(dialog.locator("#arrival-notice")).toBeVisible();
      await field("notes").fill("Aufbau");
      const note = await field("notes").boundingBox();
      expect(note.width).toBeGreaterThan(300);
      await next.tap();
      await step(3);
      const choice = dialog.locator(".kiosk-page-layout__registration-option").first();
      const row = await choice.boundingBox();
      expect(row.width).toBeCloseTo(note.width, 0);
      expect(row.height).toBeGreaterThanOrEqual(44);
      expect(await choice.getByRole("checkbox").boundingBox()).toMatchObject({ width: 18, height: 18 });
      await expectEmptyCheckboxEdge(choice.getByRole("checkbox"));
      await page.setViewportSize(mode === "private" ? { width: 320, height: 640 } : { width: 568, height: 320 });
      const checkboxes = dialog.getByRole("checkbox");
      await expect(checkboxes).toHaveCount(3);
      for (const box of await checkboxes.all()) {
        await page.keyboard.press("Tab");
        await expectFocusedTariff(box);
      }
      await page.setViewportSize({ width: 390, height: 844 });
      await dialog.getByText("Jugendgruppe", { exact: true }).tap();
      await expect(field("is_youth_group")).toBeChecked();
      await next.press("Enter");
      await step(4);
      await back.press("Enter");
      await step(3);
      await next.press("Enter");
      await step(4);
      await field("pin").fill("672954");
      await field("pin_repeat").fill("672945");
      const submit = dialog.getByRole("button", { name: "Registrierung absenden" });
      await waitForPageFonts(page, `**${prefix}/login/`);
      await submit.tap();
      await waitForPageFonts(page, `**${prefix}/register/`);
      expect(posts).toEqual([400]);
      await expect(active).toHaveAttribute("data-wizard-step-indicator", "4");
      await expect(dialog.getByRole("status")).toHaveText("Schritt 4 von 4: PIN festlegen");
      await expect(field("pin_repeat")).toBeFocused();
      await expect(field("pin_repeat")).toHaveAccessibleDescription("Die PINs stimmen nicht überein.");
      await expect(field("pin")).toHaveValue("");
      await expect(field("pin_repeat")).toHaveValue("");
      for (const [name, value] of Object.entries({
        first_name: firstName, last_name: "Prüflager", email: "kiosk@example.invalid", phone: "01234",
        arrival_date: arrival, departure_date: departure, notes: "Aufbau",
      })) await expect(field(name)).toHaveValue(value);
      await expect(field("is_youth_group")).toBeChecked();
      const applicants = () => JSON.parse(runDjangoShell(info.workerIndex, `
import json
from billing.models import Participant
print(json.dumps(list(Participant.objects.filter(camp__is_active=True, first_name="${firstName}", last_name="Prüflager")
    .values_list("status", "is_youth_group", "notes"))))
`));
      expect(applicants()).toEqual([]);
      for (const key of ["Tab", "Tab", "Tab", "Shift+Tab", "Shift+Tab"]) {
        await page.keyboard.press(key);
        await expect(page.locator("dialog:modal :focus")).toHaveCount(1);
      }
      if (mode === "private") await page.keyboard.press("Escape");
      else await dialog.getByRole("button", { name: "Abbrechen" }).tap();
      await expect(dialog).toHaveCount(0);
      await expect(start).toBeFocused();
      expect(posts).toEqual([400]);
      await start.tap();
      await expect(active).toHaveAttribute("data-wizard-step-indicator", "4");
      await field("pin").fill("672954");
      await field("pin_repeat").fill("672954");
      await submit.tap();
      await waitForPageFonts(page, `**${prefix}/login/`);
      await expect(page.getByText(/noch freigeben, bevor du dich anmelden kannst/)).toBeVisible();
      await expect(page.getByLabel("Teilnehmer")).not.toContainText("Prüflager");
      expect(posts).toEqual([400, 302]);
      expect(applicants()).toEqual([["pending_approval", true, "Aufbau"]]);
    });
  }
});
