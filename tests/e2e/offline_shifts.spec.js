const fs = require("node:fs/promises");
const http = require("node:http");
const os = require("node:os");
const path = require("node:path");
const { expect, runDjangoShell, test: base, waitForPageFonts } = require("./fixtures");
const { openKiosk } = require("./kioskAccess");

// Keep Django, the seed data and all browser profiles on the same synthetic Berlin day.
const morning = "2027-07-12T06:00:00Z";

// Firefox can still reach localhost from the service worker during setOffline().
// Interrupt the actual connection for the entire origin, including navigations.
const test = base.extend({
  context: async ({ context }, use) => {
    await context.clock.install({ time: new Date(morning) });
    await use(context);
  },
  network: async ({ djangoServer }, use) => {
    const fault = { disconnected: false, claims: 0, accepted: 0, loginPosts: 0 };
    const proxy = http.createServer(async (request, response) => {
      if (fault.disconnected) return response.destroy();
      if (request.url === fault.captive) {
        response.writeHead(200, { "Content-Type": "text/plain" });
        return response.end("Access login required");
      }
      const api = request.url.startsWith("/kiosk/offline/v1/");
      if (api && fault.hold && request.url.endsWith("/" + fault.hold.action + "/")) {
        await fault.hold.wait;
      }
      if (request.url === "/access-login/" && request.method === "POST") fault.loginPosts++;
      if (api && fault.block) {
        response.writeHead(fault.block, { "Content-Type": "text/html", Location: "/access-login/" });
        return response.end("<h1>Access login</h1>");
      }
      const claim = request.url === "/kiosk/offline/v1/claim/";
      if (claim) fault.claims++;
      const upstream = http.request({
        hostname: "127.0.0.1", port: new URL(djangoServer).port, path: request.url,
        headers: request.headers, method: request.method,
      }, incoming => {
        if (claim && incoming.statusCode === 200) fault.accepted++;
        if (claim && fault.wrongReceipt && incoming.statusCode === 200) {
          let data = "";
          incoming.setEncoding("utf8").on("data", chunk => { data += chunk; });
          incoming.on("end", () => {
            const result = JSON.parse(data);
            result.choice = "0".repeat(32);
            response.writeHead(200, { "Content-Type": "application/json" });
            response.end(JSON.stringify(result));
          });
        } else if (claim && fault.loginAfterCommit && incoming.statusCode === 200) {
          incoming.resume();
          incoming.on("end", () => {
            response.writeHead(307, { Location: "/access-login/" });
            response.end();
          });
        } else if (claim && fault.loseResponse) {
          incoming.resume();
          incoming.on("end", () => response.destroy());
        } else {
          response.writeHead(incoming.statusCode, incoming.headers);
          incoming.pipe(response);
        }
      });
      upstream.on("error", () => response.destroy());
      request.pipe(upstream);
    });
    await new Promise(resolve => proxy.listen(0, "127.0.0.1", resolve));
    fault.origin = "http://localhost:" + proxy.address().port;
    try {
      await use(fault);
    } finally {
      proxy.closeAllConnections();
      proxy.close();
    }
  },
  baseURL: async ({ network }, use) => use(network.origin),
});
test.use({ offlineShiftMorning: morning });
test.describe.configure({ timeout: 60000 });

function seed(info) {
  runDjangoShell(info.workerIndex, `
from datetime import date, time, timedelta
from billing.models import Camp, CampKioskAccess, Participant, Shift
today = date.fromisoformat("${morning.slice(0, 10)}")
camp = Camp.objects.create(name="Dienstprobe " + str(Camp.objects.count()), year=today.year,
    starts_on=today, ends_on=today+timedelta(days=1), is_active=True)
access = CampKioskAccess(camp=camp)
access.set_pin("864208")
access.save()
for first in ["Mira", "Jonas"]:
    p = Participant.objects.create(camp=camp, first_name=first, last_name="Probe", birth_date=date(1990,4,10))
    p.pin.set_pin("246813")
    p.pin.save()
for name, minute in [("Küche", 45), ("Abwasch", 55), ("Privattext", 58)]:
    Shift.objects.create(camp=camp, name=name, date=today, start_time=time(18,minute),
        end_time=time(19,0), required_slots=1)
`);
}

async function login(page, person = "Mira Probe") {
  await openKiosk(page);
  // The initial access redirect can commit between installation and clients.claim().
  // Open the safe login GET under the ready worker before entering credentials.
  await page.evaluate(() => navigator.serviceWorker.ready);
  if (!await page.evaluate(() => Boolean(navigator.serviceWorker.controller))) {
    await page.goto("/kiosk/login/");
  }
  await page.waitForFunction(() => navigator.serviceWorker.controller?.state === "activated");
  await page.getByLabel("Teilnehmer").selectOption({ label: person });
  await page.getByLabel("PIN:", { exact: true }).fill("246813");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page.getByRole("heading", { name: person, exact: true })).toBeVisible();
  await waitForPageFonts(page, /\/kiosk\/$/);
}

async function prepare(page, info) {
  seed(info);
  await login(page);
  await page.goto("/kiosk/shifts/");
  await page.evaluate(() => navigator.serviceWorker.ready);
  if (info.title.startsWith("Tagesplan zeigt")) {
    await evidence(page, info, "dienstplan-einstieg");
    await page.setViewportSize({ width: 390, height: 844 });
    await evidence(page, info, "dienstplan-einstieg-mobil");
    await page.setViewportSize({ width: 1280, height: 800 });
  }
  await page.getByRole("link", { name: "Offline vorbereiten" }).click();
  await page.getByRole("button", { name: "Tagesplan speichern" }).click();
  await expect(page.locator("#result")).toHaveText("Tagesplan gespeichert");
  await expect(page.getByText("Privattext")).toHaveCount(0);
}

async function requestSlot(page) {
  await page.getByRole("radio", { name: /Küche/ }).check();
  await page.getByRole("button", { name: "Bei Verbindung verbindlich anfragen" }).click();
}

function counts(info) {
  return JSON.parse(runDjangoShell(info.workerIndex, `
import json
from billing.models import ShiftAssignment, OfflineShiftOperation
print(json.dumps([ShiftAssignment.objects.filter(shift__camp__is_active=True).count(),
    OfflineShiftOperation.objects.filter(state="committed").count()]))
`).trim());
}

test("Private Tagesplanung übersteht Offline-Neustart und bucht genau einen eigenen Dienst",
  { tag: "@cross-browser" }, async ({ page, context, network }, info) => {
    await prepare(page, info);
    const before = counts(info);
    network.disconnected = true;
    await context.setOffline(true);
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    expect(counts(info)).toEqual(before);
    await page.close();
    const restarted = await context.newPage();
    await restarted.goto("/kiosk/");
    await expect(restarted.locator("#result")).toHaveText("Keine Internetverbindung");
    await expect(restarted.locator("#connection")).toHaveText("Offline · nur gespeicherte Zeiten");
    await expect(restarted.locator("#today")).toContainText("Küche");
    await expect(restarted.getByRole("radio")).toHaveCount(0);
    await expect(restarted.locator("#cancel")).toBeHidden();
    await expect(restarted.getByText(/Mira|Privattext/)).toHaveCount(0);
    await evidence(restarted, info, "dienstplan-neustart");
    network.disconnected = false;
    await context.setOffline(false);
    await expect(restarted.locator("#result")).toHaveText("Dienst übernommen", { timeout: 15000 });
    expect(counts(info)).toEqual([1, before[1]+1]);
  });

async function localRows(page) {
  return page.evaluate(async () => {
    const rows = await new Promise((resolve, reject) => {
      const open = indexedDB.open("camptower-private-shifts-v1");
      open.onsuccess = () => {
        const db = open.result;
        const request = db.transaction("day").objectStore("day").getAll();
        request.onsuccess = () => { resolve(request.result); db.close(); };
        request.onerror = () => reject(request.error);
      };
      open.onerror = () => reject(open.error);
    });
    return rows.map(({ device, box, ...metadata }) => ({
      ...metadata, nonExtractable: device?.extractable === false, encrypted: box instanceof ArrayBuffer,
    }));
  });
}

test("Gespeicherte Zeiten verraten weder eigene noch belegte Plätze",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    seed(info);
    await login(page);
    runDjangoShell(info.workerIndex, `
from billing.models import Participant, Shift, ShiftAssignment
shift = Shift.objects.get(camp__is_active=True, name="Küche")
shift.required_slots = 2
shift.save()
ShiftAssignment.objects.create(shift=shift,
    participant=Participant.objects.get(camp__is_active=True, first_name="Mira"))
`);
    await page.goto("/kiosk/shifts/");
    await page.evaluate(() => navigator.serviceWorker.ready);
    await page.getByRole("link", { name: "Offline vorbereiten" }).click();
    await page.locator("#prepare").click();
    await expect(page.getByRole("radio")).toHaveCount(1);
    await expect(page.getByRole("radio", { name: /Abwasch/ })).toBeVisible();
    const [{ plan }] = await localRows(page);
    expect(plan.slots).toEqual([
      { category: "Küche", start: "18:45", end: "19:00" },
      { category: "Abwasch", start: "18:55", end: "19:00" },
    ]);
    runDjangoShell(info.workerIndex, `
from billing.models import Participant, Shift, ShiftAssignment
ShiftAssignment.objects.create(shift=Shift.objects.get(camp__is_active=True, name="Abwasch"),
    participant=Participant.objects.get(camp__is_active=True, first_name="Jonas"))
`);
    await page.reload();
    await page.locator("#prepare").click();
    await expect(page.locator("#result")).toHaveText("Keine passenden Dienste");
    const [readOnly] = await localRows(page);
    expect(readOnly.plan.slots).toEqual(plan.slots);
    expect(readOnly.operation).toBeUndefined();
    network.disconnected = true;
    await page.goto("/kiosk/");
    await expect(page.locator("#today")).toContainText("Küche");
    await expect(page.locator("#today")).toContainText("Abwasch");
    await expect(page.getByRole("radio")).toHaveCount(0);
    expect(network.claims).toBe(0);
  });

test("Auch nach komplettem Browserneustart bleibt genau eine Anfrage im privaten Profil",
  { tag: "@cross-browser" }, async ({ network, playwright, browserName }, info) => {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), "camp-offline-"));
    const launch = async () => {
      const profile = await playwright[browserName].launchPersistentContext(dir, { baseURL: network.origin });
      await profile.clock.install({ time: new Date(morning) });
      return profile;
    };
    let browser;
    try {
      browser = await launch();
      const start = await browser.newPage();
      await prepare(start, info);
      network.disconnected = true;
      await requestSlot(start);
      await expect(start.locator("#result")).toHaveText("Ergebnis offen");
      const [pending] = await localRows(start);
      await browser.close();
      browser = await launch();
      const reopened = await browser.newPage();
      await reopened.goto("/kiosk/");
      await expect(reopened.locator("#result")).toHaveText("Keine Internetverbindung");
      await expect(reopened.locator("#today")).toContainText("Küche");
      expect(await localRows(reopened)).toEqual([pending]);
      network.disconnected = false;
      await reopened.getByRole("button", { name: "Jetzt abgleichen" }).click();
      await expect(reopened.locator("#result")).toHaveText("Dienst übernommen", { timeout: 15000 });
      expect(network.accepted).toBe(1);
      expect(counts(info)[0]).toBe(1);
    } finally {
      await browser?.close();
      await fs.rm(dir, { force: true, recursive: true });
    }
  });

test("Login statt API-Bestätigung hält den Auftrag bis zur erneuten Zugangsprüfung offen",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await prepare(page, info);
    const before = counts(info);
    network.block = 302;
    await requestSlot(page);
    for (const code of [302, 307, 401, 403, 200]) {
      if (code !== 302) {
        network.block = code;
        const blocked = page.waitForResponse(response => response.url().endsWith("/v1/context/") && response.status() === code);
        await page.locator("#retry").click();
        await blocked;
      }
      await expect(page.locator("#connection")).toHaveText("Zugang prüfen · 1 Anfrage offen");
      await expect(page.locator("#result")).toHaveText("Anmeldung erforderlich");
      await expect(page.locator("#sign-in")).toBeVisible();
      const [row] = await localRows(page);
      expect(row.nonExtractable).toBe(true);
      expect(row.encrypted).toBe(true);
      expect(JSON.stringify(row)).not.toMatch(/Mira|Probe|device_key|data_key|Privattext|choice|csrf|pin_hash/i);
    }
    expect(network.loginPosts).toBe(0);
    expect(network.claims).toBe(0);
    expect(counts(info)).toEqual(before);
    network.block = null;
    await page.locator("#retry").click();
    await expect(page.locator("#result")).toHaveText("Dienst übernommen");
    expect(network.claims).toBe(1);
    expect(await localRows(page)).toEqual([]);
  });

test("Verlorene Bestätigung wird über das Journal geklärt, auch bei erneutem Öffnen",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await prepare(page, info);
    network.loseResponse = true;
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    // The browser may repeat the same HTTP request on a broken socket.
    const wireAttempts = network.claims;
    expect(network.accepted).toBe(1);
    expect(wireAttempts).toBeGreaterThanOrEqual(1);
    await page.reload();
    await expect(page.locator("#result")).toHaveText("Dienst übernommen");
    expect(network.claims).toBe(wireAttempts);
    expect(network.accepted).toBe(1);
    expect(counts(info)[0]).toBe(1);
  });

test("Access-Anmeldung nach der Vergabe klärt den Beleg beim Kioskstart",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await prepare(page, info);
    network.loginAfterCommit = true;
    await requestSlot(page);
    await expect(page.locator("#connection")).toHaveText("Zugang prüfen · 1 Anfrage offen");
    await expect(page.locator("#result")).toHaveText("Anmeldung erforderlich");
    await evidence(page, info, "dienstplan-anmeldung");
    expect(network.loginPosts).toBe(0);
    expect(network.accepted).toBe(1);
    expect((await localRows(page))[0].encrypted).toBe(true);
    const resume = holdAnswer(network, "status");
    await page.getByRole("link", { name: "Erneut anmelden" }).click();
    await waitForPageFonts(page, /\/kiosk\/$/);
    const notice = page.locator("#shift-sync-link");
    await expect(notice).toHaveText("Dienstplan · Abgleich läuft · 1 Anfrage offen");
    await expect(notice).toBeInViewport({ ratio: 1 });
    const gap = () => notice.evaluate(el =>
      document.querySelector(".kiosk-live-home").getBoundingClientRect().top - el.getBoundingClientRect().bottom);
    await page.setViewportSize({ width: 1280, height: 800 });
    expect(await gap()).toBeGreaterThanOrEqual(8);
    await evidence(page, info, "dienstplan-kiosk");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.emulateMedia({ colorScheme: "dark" });
    expect(await gap()).toBeGreaterThanOrEqual(8);
    await evidence(page, info, "dienstplan-kiosk-mobil");
    await page.setViewportSize({ width: 320, height: 360 });
    await checkStickyStatus(page, notice);
    resume();
    await expect(page.locator("#shift-sync-link")).toHaveText("Dienstplan · Dienst übernommen");
    expect(await localRows(page)).toEqual([]);
    expect(network.claims).toBe(1);
    expect(counts(info)[0]).toBe(1);
  });

test("Ein Beleg über eine andere Auswahl bestätigt den eigenen Wunsch nicht",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await prepare(page, info);
    network.wrongReceipt = true;
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis unklar");
    expect((await localRows(page))[0].encrypted).toBe(true);
    await page.getByRole("button", { name: "Jetzt abgleichen" }).click();
    await expect(page.locator("#result")).toHaveText("Dienst übernommen");
    expect(await localRows(page)).toEqual([]);
    expect(network.claims).toBe(1);
    expect(counts(info)[0]).toBe(1);
  });

test("Abmelden bei gestörter API sperrt die Anfrage in allen offenen Tabs",
  { tag: "@cross-browser" }, async ({ page, context, network }, info) => {
    await prepare(page, info);
    network.block = 503;
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    const home = await context.newPage();
    await home.goto("/kiosk/");
    await home.getByRole("button", { name: "Abmelden", exact: true }).first().click();
    await waitForPageFonts(home, /\/kiosk\/login\//);
    await expect(page.locator("#result")).toHaveText("Gesperrt");
    const [remaining] = await localRows(home);
    expect(remaining.encrypted).toBe(false);
    expect(remaining.plan).toBeNull();
    network.block = null;
    await login(home);
    await home.goto("/kiosk/offline/");
    await expect(home.locator("#result")).toHaveText("Bestätigung abgelaufen");
    await home.locator("#cancel").click();
    await expect(home.locator("#result")).toHaveText("Anfrage abgebrochen");
    expect(network.claims).toBe(0);
    expect(counts(info)[0]).toBe(0);
  });

test("Ein inzwischen belegter Platz bleibt bei der anderen Person",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await prepare(page, info);
    network.disconnected = true;
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    runDjangoShell(info.workerIndex, `
from billing.models import Participant, Shift, ShiftAssignment
ShiftAssignment.objects.create(shift=Shift.objects.get(camp__is_active=True, name="Küche"),
    participant=Participant.objects.get(camp__is_active=True, first_name="Jonas"))
`);
    network.disconnected = false;
    await page.locator("#retry").click();
    await expect(page.locator("#result")).toHaveText("Dienst nicht mehr verfügbar");
    await evidence(page, info, "dienstplan-konflikt");
    expect(counts(info)[0]).toBe(1);
    expect(await localRows(page)).toEqual([]);
  });

test("Gültiger Netzzugang hebt einen Widerruf in CampTower nicht auf",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await prepare(page, info);
    network.disconnected = true;
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    runDjangoShell(info.workerIndex, `
from billing.models import Camp, CampFeatureOverride
CampFeatureOverride.objects.create(camp=Camp.objects.get(is_active=True), feature_id="shifts", enabled=False)
`);
    network.disconnected = false;
    await page.locator("#retry").click();
    await expect(page.locator("#connection")).toHaveText("Zugang prüfen · 1 Anfrage offen");
    await expect(page.locator("#result")).toHaveText("Zugriff gesperrt");
    expect((await localRows(page))[0].encrypted).toBe(true);
    expect(network.claims).toBe(0);
    expect(counts(info)[0]).toBe(0);
  });

test("Nach Kontowechsel kann nur das ursprüngliche Konto die Anfrage klären",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await prepare(page, info);
    network.disconnected = true;
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    const [original] = await localRows(page);
    network.disconnected = false;
    // End the session at the server as if another tab had already signed out.
    const csrf = (await (await page.request.get("/kiosk/offline/v1/context/")).json()).csrf;
    await page.request.post("/kiosk/logout/", { headers: { "X-CSRFToken": csrf } });
    await login(page, "Jonas Probe");
    await page.goto("/kiosk/offline/");
    await expect(page.locator("#prepare")).toBeVisible();
    await expect(page.locator("#cancel")).toBeHidden();
    await expect(page.locator("#today")).toBeHidden();
    expect((await localRows(page))[0]).toEqual(original);
    await page.goto("/kiosk/");
    await page.getByRole("button", { name: "Abmelden", exact: true }).first().click();
    await waitForPageFonts(page, /\/kiosk\/login\//);
    await login(page);
    await page.goto("/kiosk/offline/");
    await expect(page.locator("#result")).toHaveText("Bestätigung abgelaufen");
    await page.locator("#cancel").click();
    await expect(page.locator("#result")).toHaveText("Anfrage abgebrochen");
    expect(await localRows(page)).toEqual([]);
    expect(network.claims).toBe(0);
    expect(counts(info)[0]).toBe(0);
  });

test("Abweichender Kalendertag erlaubt keine irreführende Offline-Vorbereitung",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await prepare(page, info);
    await page.reload();
    await expect(page.locator("#prepare")).toBeVisible();
    await page.clock.setSystemTime(new Date(Date.parse(morning) + 86400000));
    await page.locator("#prepare").click();
    await expect(page.locator("#result")).toHaveText("Gerätedatum prüfen");
    await expect(page.getByRole("radio")).toHaveCount(0);
    expect(await localRows(page)).toEqual([]);
    network.disconnected = true;
    await page.evaluate(() => window.dispatchEvent(new Event("offline")));
    await expect(page.locator("#connection")).toHaveText("Offline · nur Notfallhilfe");
    await expect(page.locator("#request")).toBeHidden();
    expect(network.claims).toBe(0);
    expect(counts(info)[0]).toBe(0);
  });

test("Ablauf, Zeitmanipulation und Abbruch bleiben ohne Dienstvergabe",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await prepare(page, info);
    await page.evaluate(() => {
      const wall = Date.now;
      Date.now = () => wall() - 600000;
      window.dispatchEvent(new Event("pageshow"));
    });
    await expect(page.locator("#result")).toHaveText("Vorbereitung abgelaufen");
    await expect(page.getByRole("radio")).toHaveCount(0);
    await page.reload();
    await page.locator("#prepare").click();
    await expect(page.locator("#result")).toHaveText("Tagesplan gespeichert");
    network.disconnected = true;
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    runDjangoShell(info.workerIndex, `
from datetime import timedelta
from django.db.models import F
from billing.models import OfflineShiftOperation
OfflineShiftOperation.objects.filter(state="prepared").update(expires_at=F("created_at") - timedelta(minutes=1))
`);
    network.disconnected = false;
    await page.locator("#retry").click();
    await expect(page.locator("#result")).toHaveText("Bestätigung abgelaufen");
    await page.locator("#cancel").click();
    await expect(page.locator("#result")).toHaveText("Anfrage abgebrochen");
    expect(network.claims).toBe(0);
    expect(counts(info)[0]).toBe(0);
  });

test("Ein Offline-Abbruch entfernt den verschlüsselten Wunsch vor der Wiederverbindung",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await prepare(page, info);
    network.disconnected = true;
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    await page.locator("#cancel").click();
    await expect(page.locator("#result")).toHaveText("Abbruch offen");
    await expect(page.locator("#connection")).toHaveText("Offline · 1 Abbruch offen");
    expect((await localRows(page))[0].encrypted).toBe(false);
    network.disconnected = false;
    await page.reload();
    await expect(page.locator("#result")).toHaveText("Anfrage abgebrochen");
    expect(network.claims).toBe(0);
    expect(counts(info)[0]).toBe(0);
  });

async function evidence(page, info, label) {
  await waitForPageFonts(page, page.url());
  await expect.poll(() => page.evaluate(() =>
    document.documentElement.scrollWidth <= document.documentElement.clientWidth
  )).toBeTruthy();
  if (process.env.CAMPTOWER_UI_EVIDENCE && info.project.name === "chromium") {
    const path = info.outputPath(label + ".png");
    await page.screenshot({ path });
    await info.attach(label, { path, contentType: "image/png" });
  }
}

async function checkStickyStatus(page, locator) {
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(30);
  await expect(locator).toBeInViewport({ ratio: 1 });
  expect(await locator.evaluate(el => {
    const rect = el.getBoundingClientRect();
    return el.contains(document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2));
  })).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
}

test("Notfallkarte hält den Schreibstopp auf allen drei Oberflächen sichtbar",
  { tag: "@cross-browser" }, async ({ page, browserName }, info) => {
    for (const surface of ["admin", "central", "kiosk"]) {
      await page.goto("/offline/?surface=" + surface);
      const notice = page.locator(".offline-page__status");
      await expect(notice).toHaveText("Offline · Eingaben gesperrt");
      await expect(page.locator("form")).toHaveCount(0);
      await page.setViewportSize({ width: 320, height: 320 });
      await page.emulateMedia({ colorScheme: "dark" });
      await checkStickyStatus(page, notice);
      await page.evaluate(() => window.dispatchEvent(new Event("online")));
      await expect(notice).toHaveText("Offline · Eingaben gesperrt");
      if (surface === "kiosk") {
        await page.setViewportSize({ width: 390, height: 844 });
        await evidence(page, info, "notfallkarte-mobil");
        await page.setViewportSize({ width: 1280, height: 800 });
        await page.emulateMedia({ colorScheme: "light" });
        await evidence(page, info, "notfallkarte-desktop");
        if (browserName === "chromium") {
          await page.setViewportSize({ width: 320, height: 320 });
          await page.emulateMedia({ forcedColors: "active" });
          await checkStickyStatus(page, notice);
        }
      }
    }
  });

function holdAnswer(network, action) {
  let release;
  const wait = new Promise(resolve => { release = resolve; });
  network.hold = { action, wait };
  return release;
}

test("Dauerstatus bleibt bei Teilnetz und Access bis zum geprüften Beleg sichtbar",
  { tag: "@cross-browser" }, async ({ page, network, browserName }, info) => {
    await prepare(page, info);
    await page.setViewportSize({ width: 320, height: 360 });
    const banner = page.locator("#connection");
    network.disconnected = true;
    await page.evaluate(() => window.dispatchEvent(new Event("offline")));
    await expect(banner).toHaveText("Offline · Wunsch lokal speicherbar");
    await checkStickyStatus(page, banner);
    await requestSlot(page);
    await expect(banner).toHaveText("Offline · 1 Anfrage offen");
    await checkStickyStatus(page, banner);
    if (browserName === "chromium") {
      await page.emulateMedia({ forcedColors: "active" });
      expect(await page.evaluate(() => matchMedia("(forced-colors: active)").matches)).toBe(true);
      await checkStickyStatus(page, banner);
      await evidence(page, info, "dienstplan-kontrast");
      await page.emulateMedia({ forcedColors: "none" });
    }
    // A repeated failure must not announce the same status on every automatic retry.
    await page.evaluate(() => {
      window.announcements = 0;
      const observer = new MutationObserver(() => window.announcements++);
      for (const region of document.querySelectorAll('[role="status"]')) {
        observer.observe(region, { subtree: true, childList: true, characterData: true });
      }
    });
    network.disconnected = false;
    network.block = 503;
    const failed = page.waitForResponse(r => r.url().endsWith("/v1/context/") && r.status() === 503);
    await page.evaluate(() => window.dispatchEvent(new Event("online")));
    await failed;
    await expect(page.locator("#retry")).toBeEnabled();
    await expect(banner).toHaveText("Offline · 1 Anfrage offen");
    expect(await page.evaluate(() => window.announcements)).toBe(0);
    network.block = 302;
    await page.locator("#retry").click();
    await expect(banner).toHaveText("Zugang prüfen · 1 Anfrage offen");
    await expect(page.locator("#sign-in")).toBeVisible();
    await expect(page.locator("#connection-announcement")).toHaveText("Zugang prüfen · 1 Anfrage offen.");
    expect(network.claims).toBe(0);
    network.block = null;
    const resumeContext = holdAnswer(network, "context");
    const checking = page.waitForRequest(r => r.url().endsWith("/v1/context/"));
    await page.locator("#retry").click();
    await checking;
    await expect(banner).toHaveText("Zugang prüfen · 1 Anfrage offen");
    const resumeStatus = holdAnswer(network, "status");
    resumeContext();
    await expect(banner).toHaveText("Abgleich läuft · 1 Anfrage offen");
    await expect(page.locator("#sign-in")).toBeHidden();
    await expect(page.locator("#result")).toHaveText("CampTower prüft den Vorgang");
    await expect(page.getByRole("status")).toContainText("Abgleich läuft");
    expect(network.claims).toBe(0);
    await page.setViewportSize({ width: 390, height: 844 });
    await evidence(page, info, "dienstplan-abgleich");
    resumeStatus();
    await expect(page.locator("#result")).toHaveText("Dienst übernommen");
    await expect(banner).toHaveText("Online");
    await expect(page.getByRole("status")).not.toContainText("Anfrage offen");
    expect(network.accepted).toBe(1);
    expect(counts(info)[0]).toBe(1);
  });

test("Tagesplan zeigt nur freigegebene Zeiten und bleibt per Tastatur bedienbar",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    const consoleErrors = [];
    page.on("console", event => {
      if (event.type() === "error") consoleErrors.push(event.text());
    });
    await page.setViewportSize({ width: 1280, height: 800 });
    await prepare(page, info);
    await expect(page.locator("#request")).toBeDisabled();
    expect(consoleErrors).toEqual([]);
    const cached = await page.evaluate(async () => {
      const cache = await caches.open((await caches.keys()).find(key => key.startsWith("fliegerlager-kiosk-")));
      const paths = (await cache.keys()).map(request => new URL(request.url).pathname);
      const html = await (await cache.match("/kiosk/offline/")).text();
      return { html, paths: paths.filter(path => !path.startsWith("/static/")).sort() };
    });
    expect(cached.paths).toEqual(["/kiosk/offline/", "/offline/"]);
    expect(cached.html).not.toMatch(/Mira|Privattext|device_key|data_key|csrfmiddlewaretoken|246813/);
    await page.getByRole("radio", { name: /Küche/ }).focus();
    await page.keyboard.press("Space");
    await expect(page.locator("#request")).toBeEnabled();
    expect(network.claims).toBe(0);
    expect((await localRows(page))[0].encrypted).toBe(false);
    await evidence(page, info, "dienstplan-desktop");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.emulateMedia({ colorScheme: "dark" });
    network.disconnected = true;
    await page.evaluate(() => window.dispatchEvent(new Event("offline")));
    await expect(page.locator("#result")).toHaveText("Offline bereit");
    await evidence(page, info, "dienstplan-mobil");
    await page.setViewportSize({ width: 320, height: 640 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.locator("#request").click();
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    await evidence(page, info, "dienstplan-offen");
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.emulateMedia({ colorScheme: "light" });
    await evidence(page, info, "dienstplan-offen-desktop");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.emulateMedia({ colorScheme: "dark" });
    network.disconnected = false;
    await page.evaluate(() => window.dispatchEvent(new Event("pageshow")));
    await expect(page.locator("#result")).toHaveText("Dienst übernommen", { timeout: 15000 });
    await evidence(page, info, "dienstplan-bestaetigt");
    expect(errors).toEqual([]);
  });

test("Manipulierter Ausgangskorb und Geräteverlust lösen keine Übernahme aus",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await prepare(page, info);
    network.block = 503;
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    await page.evaluate(() => new Promise((resolve, reject) => {
      const open = indexedDB.open("camptower-private-shifts-v1");
      open.onsuccess = () => {
        const db = open.result;
        const tx = db.transaction("day", "readwrite");
        tx.oncomplete = () => { db.close(); resolve(); };
        tx.onabort = () => reject(tx.error);
        const store = tx.objectStore("day");
        const read = store.getAll();
        read.onsuccess = () => {
          const [row] = read.result;
          new Uint8Array(row.box)[0] ^= 1;
          store.put(row, row.owner);
        };
      };
    }));
    network.block = null;
    await page.locator("#retry").click();
    await expect(page.locator("#result")).toHaveText("Ergebnis unklar");
    runDjangoShell(info.workerIndex, `
from billing.models import CampKioskAccess
access = CampKioskAccess.objects.get(camp__is_active=True)
access.revoke_all()
access.save()
`);
    await page.locator("#retry").click();
    await expect(page.locator("#connection")).toHaveText("Zugang prüfen · 1 Anfrage offen");
    await expect(page.locator("#result")).toHaveText("Anmeldung erforderlich");
    await expect(page.locator("#today")).toBeHidden();
    expect(network.claims).toBe(0);
    expect(counts(info)[0]).toBe(0);
  });

test("Ohne beschreibbaren Gerätespeicher keine Bestätigung und kein Versand",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await prepare(page, info);
    await page.evaluate(() => {
      IDBObjectStore.prototype.put = () => { throw new DOMException("Test", "QuotaExceededError"); };
    });
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Speicher nicht verfügbar");
    await expect(page.locator("#request")).toBeHidden();
    expect(network.claims).toBe(0);
    expect((await localRows(page))[0].encrypted).toBe(false);
    expect(counts(info)[0]).toBe(0);
  });

test("Ohne lokale Daten bleibt der Offline-Start auf Notfallhilfe beschränkt",
  { tag: "@cross-browser" }, async ({ page, context, network }, info) => {
    await prepare(page, info);
    const before = counts(info);
    await page.evaluate(() => new Promise((resolve, reject) => {
      const deletion = indexedDB.deleteDatabase("camptower-private-shifts-v1");
      deletion.onsuccess = () => resolve();
      deletion.onerror = () => reject(deletion.error);
    }));
    network.disconnected = true;
    await context.setOffline(true);
    await page.goto("/kiosk/");
    await expect(page.locator("#result")).toHaveText("Keine Internetverbindung");
    await expect(page.locator("#connection")).toHaveText("Offline · nur Notfallhilfe");
    await expect(page.locator("#today")).toBeHidden();
    await expect(page.locator("#request")).toBeHidden();
    await page.locator("summary").click();
    await expect(page.getByText(/Nicht erneut buchen/)).toBeVisible();
    await page.goto("/kiosk/shifts/");
    await expect(page.getByRole("heading", { name: /Keine Internetverbindung/ })).toBeVisible();
    await expect(page.locator(".offline-page__status")).toHaveText("Offline · Eingaben gesperrt");
    await page.getByRole("link", { name: "Offline-Dienstplan" }).click();
    await expect(page.locator("#today")).toBeHidden();
    expect(counts(info)).toEqual(before);
    expect(network.claims).toBe(0);
  });

test("Eine Anmeldeseite statt Skript darf keinen Offline-Cache füllen",
  { tag: "@cross-browser" }, async ({ page, network }) => {
    network.captive = "/static/billing/offline-shifts.js";
    await page.goto("/offline/?surface=kiosk");
    const state = await page.evaluate(async () => {
      const registration = await navigator.serviceWorker.register("/kiosk/service-worker.js", { scope: "/kiosk/" });
      const worker = registration.installing || registration.active;
      if (!worker) return "redundant";
      if (!["activated", "redundant"].includes(worker.state)) {
        await new Promise(resolve => worker.addEventListener("statechange", () => {
          if (["activated", "redundant"].includes(worker.state)) resolve();
        }));
      }
      return worker.state;
    });
    expect(state).toBe("redundant");
    expect(await page.evaluate(async path => Boolean(await caches.match(path)), network.captive)).toBe(false);
  });
