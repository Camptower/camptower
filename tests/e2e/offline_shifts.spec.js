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
  installed: [true, { option: true }],
  context: async ({ context, installed }, use) => {
    if (installed) await simulateInstallation(context);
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
      if (fault.gateway && (api || request.url === "/kiosk/" || request.url === "/kiosk/offline/")) {
        if (fault.gateway === "timeout") return;
        response.writeHead(fault.gateway, { "Content-Type": "text/html" });
        return response.end("<h1>Gateway unavailable</h1>");
      }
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
        } else if (claim && (fault.loseResponse || fault.loseFirst && fault.accepted === 1)) {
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

async function openOffers(page, info) {
  seed(info);
  await login(page);
  await expect(page.locator("#shift-sync-link")).toContainText("Offline bereit");
  await page.goto("/kiosk/shifts/");
  await page.evaluate(() => navigator.serviceWorker.ready);
  await expect(page.locator("#shift-sync-link")).toContainText("Offline bereit");
  if (info.title.startsWith("Tagesplan zeigt")) {
    await evidence(page, info, "dienstplan-einstieg");
    await page.setViewportSize({ width: 390, height: 844 });
    await evidence(page, info, "dienstplan-einstieg-mobil");
    await page.setViewportSize({ width: 1280, height: 800 });
  }
  await page.getByRole("link", { name: "Offline-Angebote öffnen" }).click();
  await expect(page.getByRole("button", { name: "Tagesplan speichern" })).toHaveCount(0);
  await expect(page.locator("#result")).toHaveText("Offline bereit");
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
    await openOffers(page, info);
    const before = counts(info);
    network.disconnected = true;
    await context.setOffline(true);
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    expect(counts(info)).toEqual(before);
    await page.close();
    const restarted = await context.newPage();
    await restarted.goto("/kiosk/");
    await expect(restarted.locator("#result")).toHaveText("Ergebnis offen");
    await expect(restarted.locator("#connection")).toHaveText("Offline · 1 Anfrage offen");
    await expect(restarted.locator("#today")).toContainText("Küche");
    await expect(restarted.getByRole("radio")).toHaveCount(2);
    await expect(restarted.getByRole("radio", { checked: true })).toHaveCount(0);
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
    return rows.map(row => ({
      ...row,
      nonExtractable: [...row.tickets, ...row.queue, ...row.receipts].every(t => t.device.extractable === false)
        && row.tickets.every(t => !t.seal.extractable && t.seal.usages.join() === "encrypt"),
      encrypted: row.queue.length > 0 && row.queue.every(t => t.box instanceof ArrayBuffer),
    }));
  });
}

async function checkSettled(page) {
  const [record] = await localRows(page);
  expect(record.queue).toEqual([]);
  expect(record.receipts).toHaveLength(1);
  expect(record.receipts[0].box).toBeUndefined();
  expect(record.nonExtractable).toBe(true);
  expect(JSON.stringify(record)).not.toMatch(/Mira|Probe|device_key|data_key|Privattext|choice|csrf|pin_hash/i);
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
    await page.getByRole("link", { name: "Offline-Angebote öffnen" }).click();
    await expect(page.getByRole("radio")).toHaveCount(1);
    await expect(page.getByRole("radio", { name: /Abwasch/ })).toBeVisible();
    const [{ plan }] = await localRows(page);
    expect(plan.items).toEqual([
      ["shift", "Küche", "18:45 – 19:00", "2027-07-12", ""],
      ["shift", "Abwasch", "18:55 – 19:00", "2027-07-12", ""],
    ]);
    expect(plan.available).toBeUndefined();
    runDjangoShell(info.workerIndex, `
from billing.models import Participant, Shift, ShiftAssignment
ShiftAssignment.objects.create(shift=Shift.objects.get(camp__is_active=True, name="Abwasch"),
    participant=Participant.objects.get(camp__is_active=True, first_name="Jonas"))
`);
    await page.reload();
    await expect(page.locator("#result")).toHaveText("Keine passenden Angebote");
    const [readOnly] = await localRows(page);
    expect(readOnly.plan.items).toEqual(plan.items);
    expect(readOnly.plan.available).toBeUndefined();
    await expect(page.getByRole("radio")).toHaveCount(0);
    network.disconnected = true;
    await page.goto("/kiosk/");
    await expect(page.locator("#today")).toContainText("Küche");
    await expect(page.locator("#today")).toContainText("Abwasch");
    // On cold start both neutral slots look the same, including full and own shifts.
    await expect(page.getByRole("radio")).toHaveCount(2);
    await expect(page.locator("#request")).toBeDisabled();
    expect(network.claims).toBe(0);
  });

test("Auch nach komplettem Browserneustart bleibt genau eine Anfrage im privaten Profil",
  { tag: "@cross-browser" }, async ({ network, playwright, browserName }, info) => {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), "camp-offline-"));
    // Both processes must see the same running clock. Resetting to 08:00:00
    // during relaunch would simulate clock rollback instead of a normal restart.
    const clockStart = performance.now();
    const launch = async () => {
      const profile = await playwright[browserName].launchPersistentContext(dir, { baseURL: network.origin });
      await simulateInstallation(profile);
      await profile.clock.install({ time: new Date(Date.parse(morning) + performance.now() - clockStart) });
      return profile;
    };
    let browser;
    try {
      browser = await launch();
      const start = await browser.newPage();
      await openOffers(start, info);
      network.disconnected = true;
      await requestSlot(start);
      await expect(start.locator("#result")).toHaveText("Ergebnis offen");
      const [pending] = await localRows(start);
      await browser.close();
      browser = await launch();
      const reopened = await browser.newPage();
      await reopened.goto("/kiosk/");
      await expect(reopened.locator("#result")).toHaveText("Ergebnis offen");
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
    await openOffers(page, info);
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
    await checkSettled(page);
  });

test("Verlorene Bestätigung wird über das Journal geklärt, auch bei erneutem Öffnen",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await openOffers(page, info);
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
    await openOffers(page, info);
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
    await expect(notice).toHaveText("Buchungen · Abgleich läuft · 1 Anfrage offen");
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
    await expect(page.locator("#shift-sync-link")).toHaveText("Buchungen · Dienst übernommen");
    await checkSettled(page);
    expect(network.claims).toBe(1);
    expect(counts(info)[0]).toBe(1);
  });

test("Ein Beleg über eine andere Auswahl bestätigt den eigenen Wunsch nicht",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await openOffers(page, info);
    network.wrongReceipt = true;
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis unklar");
    expect((await localRows(page))[0].encrypted).toBe(true);
    await page.getByRole("button", { name: "Jetzt abgleichen" }).click();
    await expect(page.locator("#result")).toHaveText("Dienst übernommen");
    await checkSettled(page);
    expect(network.claims).toBe(1);
    expect(counts(info)[0]).toBe(1);
  });

test("Abmelden bei gestörter API sperrt die Anfrage in allen offenen Tabs",
  { tag: "@cross-browser" }, async ({ page, context, network }, info) => {
    await openOffers(page, info);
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
    await openOffers(page, info);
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
    await checkSettled(page);
  });

test("Gültiger Netzzugang hebt einen Widerruf in CampTower nicht auf",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await openOffers(page, info);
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
    await openOffers(page, info);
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
    await expect(page.locator("#result")).toHaveText("Offline bereit");
    await expect(page.locator("#cancel")).toBeHidden();
    await expect(page.locator("#pending")).toBeHidden();
    const records = await localRows(page);
    const sealed = records.find(r => r.owner === original.owner);
    expect(sealed.plan).toBeNull();
    expect(sealed.queue).toEqual(original.queue);
    expect(records.find(r => r.owner !== original.owner).queue).toEqual([]);
    await page.goto("/kiosk/");
    await page.getByRole("button", { name: "Abmelden", exact: true }).first().click();
    await waitForPageFonts(page, /\/kiosk\/login\//);
    await login(page);
    await page.goto("/kiosk/offline/");
    await expect(page.locator("#result")).toHaveText("Bestätigung abgelaufen");
    await page.locator("#cancel").click();
    await expect(page.locator("#result")).toHaveText("Anfrage abgebrochen");
    await checkSettled(page);
    expect(network.claims).toBe(0);
    expect(counts(info)[0]).toBe(0);
  });

test("Abweichender Kalendertag erlaubt keine irreführende Offline-Vorbereitung",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await openOffers(page, info);
    await page.reload();
    await expect(page.locator("#result")).toHaveText("Offline bereit");
    await page.clock.setSystemTime(new Date(Date.parse(morning) + 86400000));
    await page.reload();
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
    await openOffers(page, info);
    await page.evaluate(() => {
      const wall = Date.now;
      Date.now = () => wall() - 600000;
      window.dispatchEvent(new Event("pageshow"));
    });
    await expect(page.locator("#result")).toHaveText("Offline-Stand abgelaufen");
    await expect(page.getByRole("radio")).toHaveCount(0);
    await page.reload();
    await expect(page.locator("#result")).toHaveText("Offline bereit");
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
    await openOffers(page, info);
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
    await openOffers(page, info);
    await page.setViewportSize({ width: 320, height: 360 });
    const banner = page.locator("#connection");
    network.disconnected = true;
    await page.evaluate(() => window.dispatchEvent(new Event("offline")));
    await expect(banner).toHaveText("Offline · Anfragen lokal speicherbar");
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
    await openOffers(page, info);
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
    await openOffers(page, info);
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
          new Uint8Array(row.queue[0].box)[0] ^= 1;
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
    await openOffers(page, info);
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
    await openOffers(page, info);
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
    await page.getByRole("link", { name: "Offline-Angebote" }).click();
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

async function simulateInstallation(context) {
  // Exercise the real iOS app entry condition without claiming a physical iPhone test.
  await context.addInitScript(() => Object.defineProperty(navigator, "standalone", { value: true }));
}

function addMenu(info) {
  runDjangoShell(info.workerIndex, `
from billing.models import Camp, PriceRule
camp = Camp.objects.get(is_active=True)
PriceRule.objects.create(camp=camp, kind="drink", name="Wasser 0,5 l", unit_price="1.50")
PriceRule.objects.create(camp=camp, kind="drink", name="Privattext Test", unit_price="1.00")
PriceRule.objects.create(camp=camp, kind="meal",meal_type="dinner", name="Essen intern",is_default=True,unit_price="6.50")
`);
}

function totals(info) {
  return JSON.parse(runDjangoShell(info.workerIndex, `
import json
from billing.models import Charge, MealSignup, Payment, ShiftAssignment
print(json.dumps([Charge.objects.filter(participant__camp__is_active=True,kind="drink").count(),
     MealSignup.objects.filter(participant__camp__is_active=True,status="active").count(),
     Charge.objects.filter(participant__camp__is_active=True,kind="food").count(),
     ShiftAssignment.objects.filter(shift__camp__is_active=True).count(),
     Payment.objects.filter(participant__camp__is_active=True).count()]))
`).trim());
}

test("Installierte private PWA lädt beim normalen Einstieg alle Angebote ohne Vorbereitung",
  { tag: "@cross-browser" }, async ({ page, context, network, browserName }, info) => {
    const errors = [];
    context.on("weberror", error => errors.push(error.error().message));
    seed(info);
    addMenu(info);
    await page.setViewportSize({ width: 390, height: 844 });
    await login(page);
    await expect(page.locator("#shift-sync-link")).toContainText("Offline bereit");
    await expect(page.getByText("Offline vorbereiten")).toHaveCount(0);
    await evidence(page, info, "angebote-einstieg");
    expect(totals(info)).toEqual([0,0,0,0,0]);
    network.disconnected = true;
    await context.setOffline(true);
    await expect(page.locator("#connection")).toContainText("Offline");
    await expect(page.getByRole("radio", { name: /Wasser 0,5 l/ })).toBeVisible();
    await expect(page.getByRole("radio", { name: /Küche/ })).toBeVisible();
    await expect(page.getByRole("radio", { name: /Abendessen/ }).first()).toBeVisible();
    await expect(page.getByText(/Privattext|Mira|Essen intern/)).toHaveCount(0);
    await evidence(page, info, "angebote-offline");
    await page.close();
    const restarted = await context.newPage();
    await restarted.setViewportSize({ width: 390, height: 844 });
    await restarted.emulateMedia({ colorScheme: "dark" });
    await restarted.goto("/kiosk/");
    for (const n of [1,2]) {
      await restarted.getByRole("radio", { name: /Wasser 0,5 l/ }).check();
      await expect(restarted.locator("#request")).toContainText(/1,50.*buchen/);
      if (n === 1) {
        await expect(restarted.locator("#request")).toBeInViewport({ ratio: 1 });
        await evidence(restarted, info, "angebote-wasser");
        await restarted.setViewportSize({ width: 320, height: 640 });
        if (browserName === "chromium") {
          await restarted.emulateMedia({ forcedColors: "active" });
          await evidence(restarted, info, "angebote-kontrast");
          await restarted.emulateMedia({ forcedColors: "none" });
        }
        await checkStickyStatus(restarted, restarted.locator("#connection"));
        await restarted.setViewportSize({ width: 390, height: 844 });
      }
      await restarted.locator("#request").click();
      await expect(restarted.locator("#connection")).toContainText(n === 1 ? "1 Anfrage offen" : "2 Anfragen offen");
    }
    await restarted.getByRole("radio", { name: /Abendessen.*Vegan/ }).first().check();
    await expect(restarted.locator("#request")).toContainText(/6,50.*buchen/);
    await restarted.locator("#request").click();
    await expect(restarted.locator("#connection")).toContainText("3 Anfragen offen");
    await requestSlot(restarted);
    await expect(restarted.locator("#connection")).toContainText("4 Anfragen offen");
    await restarted.evaluate(() => window.scrollTo(0, 0));
    await evidence(restarted, info, "angebote-offen");
    expect(totals(info)).toEqual([0,0,0,0,0]);
    network.disconnected = false;
    await context.setOffline(false);
    await expect(restarted.locator("#result")).toHaveText("4 Anfragen bestätigt", { timeout: 15000 });
    await evidence(restarted, info, "angebote-belege");
    await restarted.setViewportSize({ width: 1280, height: 800 });
    await restarted.emulateMedia({ colorScheme: "light" });
    await evidence(restarted, info, "angebote-desktop");
    expect(totals(info)).toEqual([2,1,1,1,0]);
    await restarted.reload();
    await expect(restarted.locator("#shift-sync-link")).toHaveText("Buchungen · Ergebnisse ansehen");
    await restarted.locator("#shift-sync-link").click();
    await expect(restarted.locator("#receipts li")).toHaveCount(4);
    expect(totals(info)).toEqual([2,1,1,1,0]);
    expect(network.claims).toBe(4);
    expect(errors).toEqual([]);
  });

async function normalStart(page, info) {
  seed(info);
  addMenu(info);
  await login(page);
  await expect(page.locator("#shift-sync-link")).toContainText("Offline bereit");
}

async function orderWater(page) {
  await page.getByRole("radio", { name: /Wasser 0,5 l/ }).check();
  await expect(page.locator("#request")).toContainText(/Wasser.*1,50.*buchen/);
  await page.locator("#request").click();
}

function waterBalance(info) {
  return JSON.parse(runDjangoShell(info.workerIndex, `
import json
from billing.models import Charge, Participant
from billing.services import calculate_participant_settlement
person = Participant.objects.get(camp__is_active=True,first_name="Mira")
water = Charge.objects.filter(participant=person,kind="drink")
print(json.dumps([water.count(), str(calculate_participant_settlement(person).balance),
                  water.values("kiosk_confirmation_nonce").distinct().count()]))
`).trim());
}

test("WLAN bleibt online bei Gateway-Fehler und verlorener Antwort für zweimal Wasser",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await normalStart(page, info);
    network.gateway = 502;
    await page.goto("/kiosk/");
    expect(await page.evaluate(() => navigator.onLine)).toBe(true);
    await expect(page.locator("#connection")).toHaveText("Offline · Anfragen lokal speicherbar");
    await page.evaluate(() => {
      window.onlineSignals = 0;
      window.addEventListener("online", () => window.onlineSignals++);
    });
    for (let count = 1; count <= 2; count++) {
      await orderWater(page);
      await expect(page.locator("#outbox li")).toHaveCount(count);
      await expect(page.locator("#request")).toBeDisabled();
      await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    }
    const [row] = await localRows(page);
    expect(row.nonExtractable).toBe(true);
    expect(row.encrypted).toBe(true);
    expect(new Set(row.queue.map(t => t.operation)).size).toBe(2);
    expect(JSON.stringify(row.queue)).not.toMatch(/drink|Wasser|Mira|1\.50|device_key|data_key|csrf|pin_hash/i);
    expect(waterBalance(info)).toEqual([0, "0.00", 0]);
    network.loseFirst = true;
    network.gateway = null;
    // Leave the actual page open. No manual retry, reload or synthetic online event.
    await expect.poll(() => network.accepted, { timeout: 15000 }).toBe(1);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    expect(waterBalance(info)).toEqual([1, "1.50", 1]);
    await expect(page.locator("#result")).toHaveText("2 Anfragen bestätigt", { timeout: 25000 });
    expect(await page.evaluate(() => window.onlineSignals)).toBe(0);
    expect(waterBalance(info)).toEqual([2, "3.00", 2]);
    expect(network.accepted).toBe(2);
    await expect(page.locator("#receipts li")).toHaveCount(2);
    await expect(page.locator("#pending")).toBeHidden();
  });

test("Server-Timeout bei bestehendem WLAN wechselt ohne Netzsignal zum lokalen Angebot und zurück",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await normalStart(page, info);
    network.gateway = "timeout";
    await page.goto("/kiosk/");
    await expect(page.locator("#connection")).toHaveText("Offline · Anfragen lokal speicherbar", { timeout: 15000 });
    expect(await page.evaluate(() => navigator.onLine)).toBe(true);
    await orderWater(page);
    await expect(page.locator("#outbox li")).toHaveCount(1);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen", { timeout: 15000 });
    expect(network.claims).toBe(0);
    network.gateway = null;
    await expect(page.locator("#result")).toHaveText("Getränk gebucht", { timeout: 25000 });
    expect(waterBalance(info)).toEqual([1, "1.50", 1]);
    expect(network.accepted).toBe(1);
  });

test("Nach Verlust der CampTower-Sitzung gleicht nur die erneut angemeldete Person ab",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await normalStart(page, info);
    network.disconnected = true;
    await page.goto("/kiosk/");
    await orderWater(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    const [{ queue }] = await localRows(page);
    runDjangoShell(info.workerIndex, `
from django.contrib.sessions.models import Session
Session.objects.all().delete()
`);
    network.disconnected = false;
    await page.locator("#retry").click();
    await expect(page.locator("#connection")).toHaveText("Zugang prüfen · 1 Anfrage offen");
    await expect(page.locator("#sign-in")).toBeVisible();
    await expect(page.locator("#today")).toBeHidden();
    expect((await localRows(page))[0].queue).toEqual(queue);
    expect(network.claims).toBe(0);
    await login(page, "Jonas Probe");
    await expect(page.locator("#shift-sync-link")).toContainText("Offline bereit");
    await expect(page.locator("#shift-sync-link")).not.toContainText("offen");
    expect(network.claims).toBe(0);
    await page.getByRole("button", { name: "Abmelden", exact: true }).first().click();
    await waitForPageFonts(page, /\/kiosk\/login\//);
    await login(page);
    await expect(page.locator("#shift-sync-link")).toHaveText("Buchungen · Getränk gebucht");
    expect(network.accepted).toBe(1);
    expect(waterBalance(info)).toEqual([1, "1.50", 1]);
    const [settled] = await localRows(page);
    expect(settled.receipts[0].operation).toBe(queue[0].operation);
    expect(settled.queue).toEqual([]);
  });

for (const state of ["bestellt", "gesperrt"]) {
  test(`Abendessen für morgen inzwischen ${state} bleibt ohne Belastung`,
    { tag: "@cross-browser" }, async ({ page, network }, info) => {
      await normalStart(page, info);
      network.disconnected = true;
      await page.goto("/kiosk/");
      await page.getByRole("radio", { name: /Abendessen.*Vegan.*13\.07/ }).check();
      await expect(page.locator("#request")).toContainText("6,50");
      await page.locator("#request").click();
      await expect(page.locator("#result")).toHaveText("Ergebnis offen");
      runDjangoShell(info.workerIndex, `
from billing.models import Camp,MealOrder,MealBookingOverride
camp=Camp.objects.get(is_active=True)
if "${state}"=="bestellt":
    MealOrder.objects.create(camp=camp,meal_date=camp.ends_on)
else:
    MealBookingOverride.objects.create(camp=camp,meal_date=camp.ends_on,meal="dinner",state="closed")
`);
      network.disconnected = false;
      await page.locator("#retry").click();
      await expect(page.locator("#result")).toHaveText("Essen gesperrt");
      await expect(page.locator("#detail")).toContainText("nichts gebucht");
      await expect(page.locator("#receipts li")).toContainText("13.07.");
      expect(totals(info)).toEqual([0,0,0,0,0]);
      await page.reload();
      await expect(page.locator("#shift-sync-link")).toHaveText("Buchungen · Ergebnisse ansehen");
      await page.locator("#shift-sync-link").click();
      await expect(page.locator("#result")).toHaveText("Essen gesperrt");
      expect(network.claims).toBe(1);
    });
}

test.describe("Browser ohne Installation", () => {
  test.use({ installed: false });
  test("Ein Verweis aus einer Android-App belegt keine Installation der persönlichen PWA",
    { tag: "@cross-browser" }, async ({ context, page, network }, info) => {
      seed(info);
      addMenu(info);
      await context.addInitScript(() => Object.defineProperty(document, "referrer", { value: "android-app://example" }));
      await login(page);
      await page.goto("/kiosk/offline/");
      await expect(page.locator("#result")).toHaveText("Nur in der installierten App verfügbar");
      await expect(page.locator("#request")).toBeHidden();
      expect(network.claims).toBe(0);
      expect(await page.evaluate(async () =>
        (await indexedDB.databases()).some(db => db.name === "camptower-private-shifts-v1"))).toBe(false);
    });

  test("Eine normale Browsersitzung speichert keine persönlichen Aufträge",
    { tag: "@cross-browser" }, async ({ page, network }, info) => {
      seed(info);
      await login(page);
      await expect(page.locator("#shift-sync-link")).toBeHidden();
      await page.goto("/kiosk/offline/");
      await expect(page.locator("#result")).toHaveText("Nur in der installierten App verfügbar");
      await expect(page.locator("#request")).toBeHidden();
      expect(network.claims).toBe(0);
      expect(counts(info)[0]).toBe(0);
    });
});

// The Chromium application window exercises the real manifest and display mode.
// The other three-engine flows emulate the separate iOS standalone entry signal.
test("Chromium installiert die persönliche PWA und startet sie über das App-Symbol ohne Netz",
  async ({ playwright, network }, info) => {
    seed(info);
    addMenu(info);
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), "camp-chromium-installed-"));
    const profile = await playwright.chromium.launchPersistentContext(dir, {
      channel: "chromium", baseURL: network.origin,
      args: ["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1"],
    });
    try {
      await profile.clock.install({ time: new Date(morning) });
      const tab = await profile.newPage();
      await login(tab);
      await expect(tab.locator("#shift-sync-link")).toBeHidden();
      const session = await profile.newCDPSession(tab);
      const manifestId = network.origin + "/kiosk/";
      await session.send("PWA.install", { manifestId });
      await session.send("PWA.changeAppUserSettings", { manifestId, displayMode: "standalone" });
      async function launch() {
        const [app] = await Promise.all([profile.waitForEvent("page"), session.send("PWA.launch", { manifestId })]);
        await app.waitForURL(manifestId, { waitUntil: "load" });
        await expect(app.locator("html")).toHaveAttribute("data-pwa-installed", "true");
        expect(await app.evaluate(() => matchMedia("(display-mode: standalone)").matches)).toBe(true);
        return app;
      }
      const online = await launch();
      await expect(online.locator("#shift-sync-link")).toContainText("Offline bereit");
      await online.close();
      network.disconnected = true;
      const disconnected = await launch();
      await expect(disconnected.locator("#connection")).toHaveText("Offline · Anfragen lokal speicherbar");
      await orderWater(disconnected);
      await expect(disconnected.locator("#result")).toHaveText("Ergebnis offen");
      expect(network.claims).toBe(0);
      await disconnected.close();
      network.disconnected = false;
      const resumed = await launch();
      await expect(resumed.locator("#shift-sync-link")).toContainText("Getränk gebucht");
      expect(network.accepted).toBe(1);
      expect(waterBalance(info)).toEqual([1, "1.50", 1]);
      await session.send("PWA.uninstall", { manifestId });
    } finally {
      await profile.close();
      await fs.rm(dir, { force: true, recursive: true });
    }
  });

test("Ein älteres Fenster darf den aktualisierten Preis im zweiten Fenster nicht verlieren",
  { tag: "@cross-browser" }, async ({ page, context, network }, info) => {
    await normalStart(page, info);
    await page.locator("#shift-sync-link").click();
    await expect(page.locator("#result")).toHaveText("Offline bereit");
    const [old] = await localRows(page);
    const fresh = await context.newPage();
    runDjangoShell(info.workerIndex, `
from billing.models import PriceRule
PriceRule.objects.filter(camp__is_active=True, name="Wasser 0,5 l").update(unit_price="1.75")
`);
    await fresh.goto("/kiosk/offline/");
    await expect(fresh.getByRole("radio", { name: /Wasser.*1,75/ })).toBeVisible();
    const [latest] = await localRows(fresh);
    expect(latest.plan.catalog).not.toBe(old.plan.catalog);
    network.disconnected = true;
    await page.bringToFront();
    await page.evaluate(() => window.dispatchEvent(new Event("pageshow")));
    await expect(page.getByRole("radio", { name: /Wasser.*1,75/ })).toBeVisible();
    await expect(page.getByRole("radio", { name: /Wasser.*1,50/ })).toHaveCount(0);
    expect((await localRows(page))[0].plan.catalog).toBe(latest.plan.catalog);
    await page.getByRole("radio", { name: /Wasser/ }).check();
    await expect(page.locator("#request")).toContainText("1,75");
    await page.locator("#request").click();
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    network.disconnected = false;
    await page.locator("#retry").click();
    await expect(page.locator("#result")).toHaveText("Getränk gebucht");
    await fresh.bringToFront();
    await fresh.reload();
    await expect(fresh.locator("#receipts li")).toContainText("1,75");
    expect(network.claims).toBe(1);
    expect(waterBalance(info)).toEqual([1, "1.75", 1]);
  });

test("Zurückgesetzter Wasserpreis bleibt im Konflikt und ein unverändertes Essen wird einmal gebucht",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await normalStart(page, info);
    await page.setViewportSize({ width: 390, height: 844 });
    network.disconnected = true;
    await page.goto("/kiosk/");
    await orderWater(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    await page.getByRole("radio", { name: /Abendessen.*Vegan.*13\.07/ }).check();
    await expect(page.locator("#request")).toContainText("6,50");
    await page.locator("#request").click();
    await expect(page.locator("#connection")).toHaveText("Offline · 2 Anfragen offen");
    runDjangoShell(info.workerIndex, `
from billing.models import PriceRule
rule=PriceRule.objects.filter(camp__is_active=True, name="Wasser 0,5 l")
rule.update(unit_price="1.85")
rule.update(unit_price="1.50")
`);
    network.disconnected = false;
    await page.locator("#retry").click();
    await expect(page.locator("#result")).toHaveText("1 bestätigt · 1 im Konflikt");
    await expect(page.locator("#receipts [data-state=conflict]")).toContainText("Wasser");
    await expect(page.locator("#receipts [data-state=committed]")).toContainText("Abendessen");
    await page.evaluate(() => window.scrollTo(0, 0));
    await evidence(page, info, "angebote-konflikt");
    expect(totals(info)).toEqual([0,1,1,0,0]);
    await page.goto("/kiosk/offline/");
    await expect(page.locator("#result")).toHaveText("1 bestätigt · 1 im Konflikt");
    expect(network.claims).toBe(2);
    expect(totals(info)).toEqual([0,1,1,0,0]);
  });

test("Geöffnete persönliche Startseite erkennt den Serverausfall im WLAN und hält Access getrennt",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await normalStart(page, info);
    const notice = page.locator("#shift-sync-link");
    network.gateway = 502;
    await page.clock.fastForward(31000);
    await expect(notice).toContainText("Offline · Anfragen lokal speicherbar");
    expect(await page.evaluate(() => navigator.onLine)).toBe(true);
    await notice.click();
    await expect(page.locator("#connection")).toHaveText("Offline · Anfragen lokal speicherbar");
    await orderWater(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    await orderWater(page);
    await expect(page.locator("#connection")).toHaveText("Offline · 2 Anfragen offen");
    const [{ queue }] = await localRows(page);
    network.gateway = null;
    network.loginAfterCommit = true;
    await page.locator("#retry").click();
    await expect(page.locator("#connection")).toHaveText("Zugang prüfen · 2 Anfragen offen");
    expect(network.loginPosts).toBe(0);
    expect(network.accepted).toBe(1);
    expect(waterBalance(info)).toEqual([1, "1.50", 1]);
    network.loginAfterCommit = false;
    for (const login of [302, 401, 403, 200]) {
      network.block = login;
      const response = page.waitForResponse(r => r.url().endsWith("/v1/context/") && r.status() === login);
      await page.locator("#retry").click();
      await response;
      await expect(page.locator("#retry")).toBeEnabled();
      await expect(page.locator("#connection")).toHaveText("Zugang prüfen · 2 Anfragen offen");
      await expect(page.locator("#result")).toHaveText("Anmeldung erforderlich");
      await expect(page.locator("#request")).toBeHidden();
      expect((await localRows(page))[0].queue).toEqual(queue);
      expect(network.claims).toBe(1);
    }
    network.block = null;
    await page.getByRole("link", { name: "Erneut anmelden" }).click();
    await expect(notice).toHaveText("Buchungen · 2 Anfragen bestätigt");
    expect(network.claims).toBe(2);
    expect(network.loginPosts).toBe(0);
    expect(waterBalance(info)).toEqual([2, "3.00", 2]);
  });

test("Laufende Zugangsprüfung verschiebt die Auswahl im Dienstplan nicht",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await normalStart(page, info);
    const resume = holdAnswer(network, "context");
    const querying = page.waitForRequest(r => r.url().endsWith("/v1/context/"));
    await page.goto("/kiosk/shifts/");
    await querying;
    await waitForPageFonts(page, /\/kiosk\/shifts\/$/);
    const menu = page.getByRole("link", { name: "Offline-Angebote öffnen" });
    const status = page.locator("#shift-sync-link");
    const top = () => menu.evaluate(el => el.getBoundingClientRect().top);
    let initial;
    try {
      await expect(status).toHaveText("Buchungen · Prüfung");
      await expect(menu).toBeVisible();
      initial = await top();
    } finally {
      resume();
    }
    await expect(status).toHaveText("Buchungen · Offline bereit");
    expect(await top()).toBe(initial);
    await menu.click();
    await expect(page.locator("#result")).toHaveText("Offline bereit");
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.locator("#deadline")).toBeInViewport({ ratio: 1 });
    await expect(page.locator("#deadline")).toContainText("Abgleich bis");
    expect(network.claims).toBe(0);
  });

test("Alte Installation gleicht nach Cache- und Namenswechsel ihre offene Anfrage genau einmal ab",
  { tag: "@cross-browser" }, async ({ page, network }, info) => {
    await page.goto("/healthz/");
    const oldKioskCaches = [
      "fliegerlager-kiosk-v97", "fliegerlager-kiosk-v98-private-v2",
      "fliegerlager-kiosk-v99", "fliegerlager-kiosk-v99-private-v2",
      "fliegerlager-kiosk-v100", "fliegerlager-kiosk-v100-private-v2",
      "fliegerlager-kiosk-v101", "fliegerlager-kiosk-v101-private-v2",
      "fliegerlager-kiosk-v102", "fliegerlager-kiosk-v102-private-v2",
      "fliegerlager-kiosk-v103", "fliegerlager-kiosk-v103-private-v2",
      "fliegerlager-kiosk-v104", "fliegerlager-kiosk-v104-private-v2",
      "fliegerlager-kiosk-v105", "fliegerlager-kiosk-v105-private-v2",
      "fliegerlager-kiosk-v106", "fliegerlager-kiosk-v106-private-v2",
    ];
    const otherCaches = [
      "fliegerlager-admin-v100", "fliegerlager-admin-v101", "fliegerlager-admin-v102", "fliegerlager-admin-v103",
      "fliegerlager-admin-v104", "fliegerlager-admin-v105", "fliegerlager-admin-v106", "fliegerlager-admin-v107",
      "fliegerlager-admin-v108",
      "fliegerlager-central-v97", "fliegerlager-central-v98", "fliegerlager-central-v99", "fliegerlager-central-v100",
      "fliegerlager-central-v101", "fliegerlager-central-v102", "fliegerlager-central-v103", "fliegerlager-central-v104",
      "fliegerlager-central-v105",
    ];
    await page.evaluate(async names => {
      for (const name of names) await caches.open(name);
    }, [...oldKioskCaches, ...otherCaches]);
    await openOffers(page, info);
    const keys = await page.evaluate(() => caches.keys());
    for (const name of oldKioskCaches) expect(keys).not.toContain(name);
    for (const name of otherCaches) expect(keys).toContain(name);
    expect(keys).toContain("fliegerlager-kiosk-v107-private-v2");
    await expect(page.locator("#shift-plan")).toHaveAttribute("data-cache", "fliegerlager-kiosk-v107-private-v2");
    const before = counts(info);
    network.disconnected = true;
    await requestSlot(page);
    await expect(page.locator("#result")).toHaveText("Ergebnis offen");
    const [pending] = await localRows(page);
    expect(pending.queue).toHaveLength(1);
    expect(pending.encrypted).toBe(true);
    expect(pending.nonExtractable).toBe(true);
    expect(counts(info)).toEqual(before);
    runDjangoShell(info.workerIndex, `
from billing.models import InstanceBranding
InstanceBranding.objects.create(pk=1, display_name="Bungalowfahrt", revision=1)
`);
    try {
      await page.goto("/kiosk/");
      await expect(page.locator("#result")).toHaveText("Ergebnis offen");
      expect(await localRows(page)).toEqual([pending]);
      network.disconnected = false;
      await page.getByRole("button", { name: "Jetzt abgleichen" }).click();
      await expect(page.locator("#result")).toHaveText("Dienst übernommen", { timeout: 15000 });
      await checkSettled(page);
      const manifest = await page.evaluate(async () => (await fetch("/kiosk/manifest.webmanifest")).json());
      expect(manifest).toMatchObject({ name: "Bungalowfahrt", id: "/kiosk/", scope: "/kiosk/", start_url: "/kiosk/" });
      expect(network.accepted).toBe(1);
      expect(network.claims).toBe(1);
      expect(counts(info)).toEqual([1, before[1] + 1]);
    } finally {
      runDjangoShell(info.workerIndex, `
from billing.models import InstanceBranding
InstanceBranding.objects.filter(pk=1, display_name="Bungalowfahrt").delete()
`);
    }
  });
