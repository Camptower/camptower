const { readFileSync } = require("node:fs");
const { dragAcrossBackdrop, openAdmin, runDjangoShell, expect, test: base } = require("./fixtures");
const { openKiosk } = require("./kioskAccess");
const { createHash } = require("node:crypto");

// Other suites can switch the active camp. The offline check needs its own kiosk and PIN.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});

const INSTALL_GUIDE_ACCESS_PIN = "593172";

async function expectStandardKioskBrand(page, manifest) {
  await expect(page.locator('link[rel="icon"]')).toHaveAttribute("href", "/static/billing/camptower-logo.svg");
  await expect(page.locator('link[rel="apple-touch-icon"]')).toHaveAttribute(
    "href",
    "/static/billing/icons/camptower-icon-192.png",
  );
  for (const icon of manifest.icons) {
    expect(icon.src).toBe(`/static/billing/icons/camptower-icon-${icon.sizes.split("x")[0]}.png`);
    const response = await page.request.get(icon.src);
    expect(response.ok()).toBeTruthy();
    expect(response.headers()["content-type"]).toMatch(/^image\/png/);
    expect(await response.body()).toEqual(readFileSync(`src${icon.src}`));
  }
  const tabIcon = await page.request.get("/static/billing/camptower-logo.svg");
  expect(tabIcon.ok()).toBeTruthy();
  expect(tabIcon.headers()["content-type"]).toMatch(/^image\/svg\+xml/);
  expect(await tabIcon.body()).toEqual(readFileSync("src/static/billing/camptower-logo.svg"));
}

async function expectInstallGuide(browser, baseURL, userAgent, expectedInstructions) {
  const context = await browser.newContext({ baseURL, userAgent });
  const page = await context.newPage();

  await openKiosk(page, "/kiosk/login/", INSTALL_GUIDE_ACCESS_PIN);
  await expect(page.getByRole("heading", { name: "Kiosk öffnen" })).toBeVisible();
  await expect(page.locator("[data-pwa-install]")).toHaveCount(0);

  await page.getByLabel("Teilnehmer").selectOption({ label: "Mira Installation" });
  await page.getByLabel("PIN:", { exact: true }).fill("246813");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/kiosk\/$/);
  await page.getByRole("button", { name: "Weitere Bereiche öffnen" }).click();
  await page.getByRole("button", { name: "Installieren", exact: true }).click();
  await expectInstallDialog(page, userAgent, expectedInstructions);
  await expect(page.locator("#kiosk-menu-dialog:modal")).toBeVisible();
  await context.close();
}

async function expectInstallDialog(page, userAgent, expectedInstructions) {
  const dialog = page.getByRole("dialog", { name: "App installieren" });
  await expect(dialog).toBeVisible();
  await expect(page.locator("dialog:modal")).toHaveCount(1);
  await expect(dialog.locator("[data-pwa-install-platform]:visible")).toHaveCount(1);
  await expect(dialog.locator("[data-pwa-install-platform]:visible")).toContainText(expectedInstructions);
  const close = dialog.getByRole("button", { name: "Schließen", exact: true });
  const guide = dialog.locator(".pwa-install-dialog__content");
  await expect(close.locator("svg")).toBeVisible();
  // The three Android steps fit at 320px. The shorter visual viewport forces scrolling on both platforms.
  for (const height of [320, 224]) {
    await page.setViewportSize({ width: 568, height });
    await expect(close).toBeInViewport({ ratio: 1 });
    const start = await close.boundingBox();
    expect(start).toMatchObject({ width: 44, height: 44 });
    const offset = await guide.evaluate(body => {
      body.scrollTop = body.scrollHeight;
      return body.scrollTop;
    });
    if (height === 224 || userAgent.includes("iPhone")) expect(offset).toBeGreaterThan(0);
    await expect(guide.locator("[data-pwa-install-platform]:visible li").last()).toBeInViewport();
    expect(await close.boundingBox()).toEqual(start);
    expect(await dialog.evaluate(frame => frame.scrollTop)).toBe(0);
  }
  await close.click();
  await expect(dialog).toBeHidden();
  const install = page.getByRole("button", { name: "Installieren", exact: true });
  await expect(install).toBeFocused();
  await install.press("Enter");
  await expect(guide).toBeVisible();
  await expect(page.locator("dialog:modal")).toHaveCount(1);
  expect(await guide.evaluate(body => body.scrollTop)).toBe(0);
  await page.keyboard.press("Escape");
  await expect(install).toBeFocused();
}

test("Private kiosk installs its scoped PWA and serves the offline fallback", { tag: "@cross-browser" }, async ({
  browserName,
  context,
  page,
  request,
}) => {
  const manifestResponse = await request.get("/kiosk/manifest.webmanifest");
  expect(manifestResponse.ok()).toBeTruthy();
  const manifest = await manifestResponse.json();
  expect(manifest.scope).toBe("/kiosk/");
  expect(manifest.start_url).toBe("/kiosk/");
  expect(manifest.icons.map((icon) => icon.sizes)).toEqual(expect.arrayContaining(["192x192", "512x512"]));

  await openKiosk(page, "/kiosk/login/");
  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute("href", "/kiosk/manifest.webmanifest");
  await expectStandardKioskBrand(page, manifest);
  // The worker must also install on a host without a distribution MIME database.
  const font = await request.get("/static/billing/fonts/lato-400-latin.woff2");
  expect(font.status()).toBe(200);
  expect(font.headers()["content-type"].split(";")[0]).toBe("font/woff2");
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBeTruthy();

  const registrations = await page.evaluate(async () => {
    const values = await navigator.serviceWorker.getRegistrations();
    return values.map((registration) => new URL(registration.scope).pathname);
  });
  expect(registrations).toContain("/kiosk/");

  if (browserName === "chromium") {
    await context.setOffline(true);
    await page.goto("/kiosk/login/?offline-check=1");
    await expect(page.getByRole("heading", { name: "Keine Internetverbindung" })).toBeVisible();
    await context.setOffline(false);
  }
});

test("Central kiosk exposes a distinct scope without a public login timer", { tag: "@cross-browser" }, async ({ page, request }) => {
  const manifestResponse = await request.get("/central/kiosk/manifest.webmanifest");
  expect(manifestResponse.ok()).toBeTruthy();
  const manifest = await manifestResponse.json();
  expect(manifest.scope).toBe("/central/kiosk/");
  expect(manifest.start_url).toBe("/central/kiosk/");

  await openKiosk(page, "/central/kiosk/login/");
  await expect(page).toHaveURL(/\/central\/kiosk\/login\/$/);
  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute(
    "href",
    "/central/kiosk/manifest.webmanifest",
  );
  await expect(page.locator("[data-pwa-install]")).toHaveCount(0);
  await expectStandardKioskBrand(page, manifest);
  await expect(page.locator("[data-kiosk-countdown-root]")).toHaveCount(0);
  expect((await request.get("/central/kiosk/notifications/")).status()).toBe(404);
});

function seedInstallGuideParticipant(testInfo) {
  runDjangoShell(testInfo.workerIndex, `
from datetime import timedelta
from django.utils import timezone
from billing.models import Camp, CampKioskAccess, Participant, ParticipantPin

today = timezone.localdate()
camp, _ = Camp.objects.update_or_create(
    name="E2E-Kiosk-Installation", year=today.year,
    defaults={"is_active": True, "starts_on": today - timedelta(days=1), "ends_on": today + timedelta(days=2)},
)
access, _ = CampKioskAccess.objects.get_or_create(camp=camp)
access.set_pin("${INSTALL_GUIDE_ACCESS_PIN}")
access.save()
participant, _ = Participant.objects.get_or_create(camp=camp, first_name="Mira", last_name="Installation")
pin, _ = ParticipantPin.objects.get_or_create(participant=participant)
pin.set_pin("246813")
pin.save()
`);
}

const installGuidePlatforms = [
  {
    platform: "iOS",
    userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
    instructions: "Zum Home-Bildschirm",
  },
  {
    platform: "Android",
    userAgent: "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 Chrome/136.0.0.0 Mobile Safari/537.36",
    instructions: "Browsermenü",
  },
];

for (const { platform, userAgent, instructions } of installGuidePlatforms) {
  test(`Install guide adapts to ${platform}`, { tag: "@cross-browser" }, async ({ baseURL, browser }, testInfo) => {
    seedInstallGuideParticipant(testInfo);
    await expectInstallGuide(browser, baseURL, userAgent, instructions);
  });
}

test.describe("Install help from a guardian invitation", () => {
  const { userAgent, instructions } = installGuidePlatforms.find(entry => entry.platform === "iOS");
  test.use({ userAgent, hasTouch: true, viewport: { width: 568, height: 320 } });

  test("keeps the close button within reach without submitting the code", { tag: "@cross-browser" }, async ({ page }) => {
    const posts = [];
    page.on("request", request => {
      if (request.method() === "POST") posts.push(new URL(request.url()).pathname);
    });
    await page.goto("/guardian/access/code/");
    await page.getByRole("button", { name: "Installieren", exact: true }).tap();
    await expectInstallDialog(page, userAgent, instructions);
    await expect(page.getByLabel("Einmalcode:", { exact: true })).toHaveValue("");
    expect(posts).toEqual([]);
  });
});

test("Notification enrollment updates the current page without reload", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setContent(`
    <section
      data-notification-settings
      data-public-key="AQ"
      data-subscribe-url="/notifications/subscriptions/"
      data-subscription-base-url="/notifications/subscriptions/"
    >
      <span data-notification-status>Wird geprüft</span>
      <form data-notification-subscribe-form>
        <input name="csrfmiddlewaretoken" value="test-csrf">
        <input name="device_name" value="Mein Smartphone">
        <label><input type="checkbox" name="category" value="shifts" checked>Dienste</label>
        <label><input type="checkbox" name="category" value="meal_deadlines">Essensfristen</label>
        <button type="submit" data-notification-submit>Benachrichtigungen aktivieren</button>
      </form>
      <template data-device-dialog-close>
        <button type="button" aria-label="Schließen" data-close-dialog></button>
      </template>
      <ul data-notification-device-list>
        <li data-notification-empty>Noch kein Gerät registriert.</li>
      </ul>
      <p data-notification-error hidden></p>
    </section>
  `);
  await page.evaluate(() => {
    const subscription = {
      endpoint: "https://push.example.test/browser-device",
      toJSON: () => ({
        endpoint: "https://push.example.test/browser-device",
        keys: { p256dh: "browser-key", auth: "browser-secret" },
      }),
      unsubscribe: async () => true,
    };
    let currentSubscription = null;
    Object.defineProperty(window, "Notification", {
      configurable: true,
      value: {
        permission: "default",
        requestPermission: async () => {
          window.Notification.permission = "granted";
          return "granted";
        },
      },
    });
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: {
        ready: Promise.resolve({
          pushManager: {
            getSubscription: async () => currentSubscription,
            subscribe: async () => {
              currentSubscription = subscription;
              return subscription;
            },
          },
        }),
      },
    });
    Object.defineProperty(window, "PushManager", { configurable: true, value: function PushManager() {} });
    window.fetch = async (url, options) => {
      if (url.endsWith("/revoke/")) return new Response(null, { status: 204 });
      if (url.endsWith("/rename/")) {
        const body = JSON.parse(options.body);
        if (!body.device_name.trim()) {
          return new Response(JSON.stringify({ error: "Ungültiger Gerätename." }), {
            status: 400,
            headers: { "Content-Type": "application/json" },
          });
        }
        return new Response(JSON.stringify({
          device: {
            id: 42,
            device_name: body.device_name.trim(),
            categories: ["shifts"],
            last_success_at: null,
            endpoint_fingerprint: "current-device",
          },
        }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url.endsWith("/preferences/")) {
        const body = JSON.parse(options.body);
        return new Response(JSON.stringify({
          device: {
            id: 42,
            device_name: "Familien-Tablet",
            categories: body.categories,
            last_success_at: null,
            endpoint_fingerprint: "current-device",
          },
        }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (options?.method === "POST") {
        return new Response(JSON.stringify({
          device: {
            id: 42,
            device_name: "Mein Smartphone",
            categories: ["shifts"],
            last_success_at: null,
            endpoint_fingerprint: "current-device",
          },
        }), { status: 201, headers: { "Content-Type": "application/json" } });
      }
      return new Response(null, { status: 404 });
    };
    window.__notificationPageMarker = "retained";
  });
  await page.addScriptTag({ path: "src/static/billing/contextual-dialog.js" });
  await page.addScriptTag({ path: "src/static/billing/notifications.js" });

  await page.getByRole("button", { name: "Benachrichtigungen aktivieren" }).click();
  await expect(page.locator("[data-notification-status]")).toHaveText("Aktiv");
  await expect(page.locator("[data-notification-device-list]")).toContainText("Mein Smartphone");
  await expect.poll(() => page.evaluate(() => window.__notificationPageMarker)).toBe("retained");

  await page.getByRole("button", { name: "Umbenennen" }).click();
  const renameDialog = page.getByRole("dialog", { name: "Gerät umbenennen" });
  await expect(renameDialog.getByLabel("Gerätename")).toBeFocused();
  await renameDialog.getByRole("button", { name: "Schließen", exact: true }).click();
  const rename = page.getByRole("button", { name: "Umbenennen" });
  await expect(rename).toBeFocused();
  await rename.press("Enter");
  await renameDialog.getByLabel("Gerätename").fill("Entwurf");
  await dragAcrossBackdrop(page, renameDialog);
  await expect(renameDialog.getByLabel("Gerätename")).toHaveValue("Entwurf");
  await page.mouse.click(15, 3);
  await expect(renameDialog).toBeHidden();
  await expect(rename).toBeFocused();
  await rename.press("Enter");
  await renameDialog.getByLabel("Gerätename").fill("   ");
  await renameDialog.getByRole("button", { name: "Speichern" }).click();
  await expect(renameDialog.getByRole("alert")).toHaveText("Ungültiger Gerätename.");
  await expect(renameDialog).toBeVisible();
  await renameDialog.getByLabel("Gerätename").fill("  Familien-Tablet  ");
  await renameDialog.getByRole("button", { name: "Speichern" }).click();
  await expect(renameDialog).not.toBeVisible();
  await expect(page.locator("[data-notification-device-list]")).toContainText("Familien-Tablet");
  await expect.poll(() => page.evaluate(() => window.__notificationPageMarker)).toBe("retained");

  await page.getByRole("button", { name: "Nachrichten auswählen" }).click();
  const preferencesDialog = page.getByRole("dialog", { name: "Nachrichten auswählen" });
  await expect(preferencesDialog.getByRole("button", { name: "Schließen", exact: true })).toBeVisible();
  await expect(preferencesDialog.getByRole("checkbox", { name: "Dienste" })).toBeChecked();
  await expect(preferencesDialog.getByRole("checkbox", { name: "Essensfristen" })).not.toBeChecked();
  await preferencesDialog.getByRole("checkbox", { name: "Dienste" }).uncheck();
  await preferencesDialog.getByRole("checkbox", { name: "Essensfristen" }).check();
  await preferencesDialog.getByRole("button", { name: "Speichern" }).click();
  await expect(preferencesDialog).not.toBeVisible();
  await expect(page.locator("[data-notification-subscribe-form]").getByRole("checkbox", { name: "Dienste" })).not.toBeChecked();
  await expect(page.locator("[data-notification-subscribe-form]").getByRole("checkbox", { name: "Essensfristen" })).toBeChecked();
  await page.getByRole("button", { name: "Nachrichten auswählen" }).click();
  await expect(preferencesDialog.getByRole("checkbox", { name: "Dienste" })).not.toBeChecked();
  await expect(preferencesDialog.getByRole("checkbox", { name: "Essensfristen" })).toBeChecked();
  await preferencesDialog.getByRole("button", { name: "Abbrechen" }).click();
  await expect.poll(() => page.evaluate(() => window.__notificationPageMarker)).toBe("retained");

  await page.getByRole("button", { name: "Entfernen" }).click();
  await expect(page.locator("[data-notification-device-list]")).toContainText("Noch kein Gerät registriert.");
});

test("A revoked current notification device stays inactive until it is registered again", { tag: "@cross-browser" }, async ({ page }) => {
  const endpoint = "https://push.example.test/revoked-browser-device";
  const fingerprint = createHash("sha256").update(endpoint).digest("hex");
  // A previously loaded page can still have the old markup without the close button template.
  await page.setContent(`
    <section
      data-notification-settings
      data-public-key="AQ"
      data-subscribe-url="/notifications/subscriptions/"
      data-subscription-base-url="/notifications/subscriptions/"
    >
      <span data-notification-status>Wird geprüft</span>
      <form data-notification-subscribe-form>
        <input name="csrfmiddlewaretoken" value="test-csrf">
        <input name="device_name" value="Mein Smartphone">
        <label><input type="checkbox" name="category" value="shifts" checked>Dienste</label>
        <button type="submit" data-notification-submit>Benachrichtigungen aktivieren</button>
      </form>
      <ul data-notification-device-list>
        <li data-notification-device="42" data-endpoint-fingerprint="${fingerprint}"
          data-device-active="false" data-device-verified="false">
          <div>
            <span class="device-list__name">
              <strong data-notification-device-name>Mein Smartphone</strong>
              <span class="status-badge status-badge--ok" data-notification-current hidden>Dieses Gerät</span>
            </span>
            <span class="status-badge">Inaktiv – bitte erneut registrieren</span>
          </div>
        </li>
      </ul>
      <p data-notification-error hidden></p>
    </section>
  `);
  await page.evaluate((subscriptionEndpoint) => {
    const subscription = {
      endpoint: subscriptionEndpoint,
      toJSON: () => ({
        endpoint: subscriptionEndpoint,
        keys: { p256dh: "browser-key", auth: "browser-secret" },
      }),
    };
    Object.defineProperty(window, "Notification", {
      configurable: true,
      value: { permission: "granted", requestPermission: async () => "granted" },
    });
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: { ready: Promise.resolve({ pushManager: { getSubscription: async () => subscription } }) },
    });
    Object.defineProperty(window, "PushManager", { configurable: true, value: function PushManager() {} });
    window.fetch = async () => new Response(JSON.stringify({
      device: {
        id: 42,
        device_name: "Mein Smartphone",
        categories: ["shifts"],
        last_success_at: null,
        endpoint_fingerprint: "unused-after-registration",
        is_active: true,
        identity_verified: true,
      },
    }), { status: 200, headers: { "Content-Type": "application/json" } });
  }, endpoint);
  await page.addScriptTag({ path: "src/static/billing/notifications.js" });

  await expect(page.locator("[data-notification-status]")).toHaveText("Nicht aktiv");
  await expect(page.locator("[data-notification-device-list]")).toContainText("bitte erneut registrieren");

  await page.getByRole("button", { name: "Benachrichtigungen aktivieren" }).click();

  await expect(page.locator("[data-notification-status]")).toHaveText("Aktiv");
  await expect(page.locator("[data-notification-device-list]")).not.toContainText("bitte erneut registrieren");
  await expect(page.locator("[data-notification-error]")).toBeHidden();
  const rename = page.getByRole("button", { name: "Umbenennen" });
  await rename.click();
  const dialog = page.getByRole("dialog", { name: "Gerät umbenennen" });
  await expect(dialog.getByLabel("Gerätename")).toBeFocused();
  await dialog.getByRole("button", { name: "Abbrechen" }).click();
  await expect(dialog).toBeHidden();
  await expect(rename).toBeFocused();
  await expect(page.locator("[data-notification-status]")).toHaveText("Aktiv");
});

test("Notification setup guidance distinguishes desktop and iOS installation state", { tag: "@cross-browser" }, async ({ browser }) => {
  const scenarios = [
    {
      name: "desktop",
      userAgent: "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/136.0 Safari/537.36",
      standalone: false,
      guidance: "Installation optional",
      disabled: false,
    },
    {
      name: "iOS browser",
      userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
      standalone: false,
      guidance: "Installiere die App zuerst zum Home-Bildschirm",
      disabled: true,
    },
    {
      name: "installed iOS app",
      userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
      standalone: true,
      guidance: "Als Home-Screen-App installiert",
      disabled: false,
    },
  ];

  for (const scenario of scenarios) {
    const context = await browser.newContext({ userAgent: scenario.userAgent });
    await context.addInitScript(({ standalone }) => {
      Object.defineProperty(window.navigator, "standalone", { configurable: true, value: standalone });
      Object.defineProperty(window, "Notification", {
        configurable: true,
        value: { permission: "default", requestPermission: async () => "default" },
      });
      Object.defineProperty(navigator, "serviceWorker", {
        configurable: true,
        value: { ready: Promise.resolve({ pushManager: { getSubscription: async () => null } }) },
      });
      Object.defineProperty(window, "PushManager", { configurable: true, value: function PushManager() {} });
    }, { standalone: scenario.standalone });
    const scenarioPage = await context.newPage();
    await scenarioPage.setContent(`
      <section data-notification-settings data-public-key="AQ" data-subscribe-url="/notifications/subscriptions/"
        data-subscription-base-url="/notifications/subscriptions/">
        <span data-notification-status>Wird geprüft</span>
        <p data-notification-install-guidance></p>
        <form data-notification-subscribe-form>
          <input name="csrfmiddlewaretoken" value="test-csrf">
          <button type="submit" data-notification-submit>Benachrichtigungen aktivieren</button>
        </form>
        <ul data-notification-device-list></ul>
        <p data-notification-error hidden></p>
      </section>
    `);
    await scenarioPage.addScriptTag({ path: "src/static/billing/notifications.js" });

    await expect(scenarioPage.locator("[data-notification-install-guidance]"), scenario.name)
      .toContainText(scenario.guidance);
    if (scenario.disabled) {
      await expect(scenarioPage.locator("[data-notification-submit]"), scenario.name).toBeDisabled();
    } else {
      await expect(scenarioPage.locator("[data-notification-submit]"), scenario.name).toBeEnabled();
    }
    await context.close();
  }
});

test("Open kiosk stops on disconnect and requires fresh navigation", async ({ browserName, context, page }, testInfo) => {
  test.skip(browserName !== "chromium", "Chromium offline emulation");
  seedInstallGuideParticipant(testInfo);
  await openKiosk(page, "/kiosk/login/", INSTALL_GUIDE_ACCESS_PIN);
  await page.evaluate(() => navigator.serviceWorker.ready);
  await context.setOffline(true);
  await expect(page.getByRole("heading", { name: "Keine Internetverbindung" })).toBeVisible();
  await expect(page.locator("form")).toHaveCount(0);
  runDjangoShell(testInfo.workerIndex, `
from billing.models import CampKioskAccess
access = CampKioskAccess.objects.get(camp__is_active=True)
access.revoke_all()
access.save()
`);
  await context.setOffline(false);
  await page.getByRole("link", { name: "Kiosk öffnen" }).click();
  await expect(page).toHaveURL(/\/kiosk\/access\//);
  await expect(page.getByRole("heading", { name: "Lager-PIN eingeben" })).toBeVisible();
});

test("Gateway outage while online shows emergency instructions", async ({ browserName, context, page }, testInfo) => {
  test.skip(browserName !== "chromium", "Worker request interception");
  seedInstallGuideParticipant(testInfo);
  await openKiosk(page, "/central/kiosk/login/", INSTALL_GUIDE_ACCESS_PIN);
  await page.evaluate(() => navigator.serviceWorker.ready);
  await context.route("**/central/kiosk/login/?gateway", route =>
    route.request().serviceWorker() ? route.fulfill({ status: 502 }) : route.continue());
  const response = await page.goto("/central/kiosk/login/?gateway");
  expect(response.status()).toBe(502);
  await expect(page.getByText(/nicht erneut senden/i)).toBeVisible();
  await expect(page.getByRole("link", { name: "Kiosk öffnen" })).toHaveAttribute("href", "/central/kiosk/");
});

test("Administration offline card keeps only a safe GET and no camp data", async ({ browserName, page, context }, testInfo) => {
  test.skip(browserName !== "chromium", "Chromium offline emulation");
  await openAdmin(page);
  await page.evaluate(() => navigator.serviceWorker.ready);
  await context.setOffline(true);
  await expect(page.locator("main.offline-page")).toBeFocused();
  await expect(page.locator("body")).not.toContainText("E2E-Lagerzugang");
  const link = page.getByRole("link", { name: "Verwaltung öffnen" });
  await expect(link).toHaveAttribute("href", "/camps/");
  for (const [width, height, colorScheme] of [[1280, 800, "light"], [390, 844, "dark"]]) {
    await page.setViewportSize({ width, height });
    await page.emulateMedia({ colorScheme });
    await expect(link).toBeInViewport();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await page.screenshot({ path: testInfo.outputPath(`offline-${width}.png`) });
  }
  await context.setOffline(false);
  await page.keyboard.press("Tab");
  await expect(link).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Alle Lager", exact: true })).toBeVisible();
});
