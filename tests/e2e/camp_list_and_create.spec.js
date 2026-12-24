const crypto = require("node:crypto");
const { execFileSync, spawn } = require("node:child_process");
const fs = require("node:fs");
const http = require("node:http");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");
const { test: base, expect } = require("@playwright/test");
const { isBenignPageRequestFailure, requestFailureDetails } = require("./requestFailureFilter");

const VIEWPORTS = [
  { width: 1280, height: 900, name: "desktop" },
  { width: 390, height: 844, name: "mobile" },
];
const THEMES = ["light", "dark"];

function getFreePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      server.close(() => resolve(address.port));
    });
    server.on("error", reject);
  });
}

function waitForServer(baseURL, serverProcess) {
  const deadline = Date.now() + 90_000;
  return new Promise((resolve, reject) => {
    let settled = false;
    const finish = (callback, value) => {
      if (settled) return;
      settled = true;
      serverProcess.off("exit", onExit);
      callback(value);
    };
    const onExit = (code, signal) => {
      finish(reject, new Error(`Isolated Django server exited early. code=${code} signal=${signal}`));
    };
    const poll = () => {
      const req = http.get(baseURL, (res) => {
        res.resume();
        finish(resolve);
      });
      req.on("error", (err) => {
        if (Date.now() >= deadline) {
          finish(reject, new Error(`Isolated Django server did not become ready: ${err.message}`));
          return;
        }
        setTimeout(poll, 250);
      });
      req.setTimeout(1_000, () => req.destroy(new Error("Readiness request timed out")));
    };
    serverProcess.once("exit", onExit);
    poll();
  });
}

function runShell(env, source) {
  const python = fs.existsSync(".venv/bin/python") ? ".venv/bin/python" : "python";
  return execFileSync(python, ["src/manage.py", "shell", "-v", "0", "-c", source], {
    encoding: "utf8",
    env,
  });
}

const test = base.extend({
  isolatedApp: async ({}, use) => {
    const port = await getFreePort();
    const setupToken = crypto.randomBytes(32).toString("base64url");
    const dbPath = path.join(os.tmpdir(), `e2e_camp_list_${port}.sqlite3`);
    const baseURL = `http://localhost:${port}`;
    const env = {
      ...process.env,
      DATABASE_URL: `sqlite:////${dbPath.replace(/^\//, "")}`,
      DJANGO_DEBUG: "1",
      DJANGO_SECRET_KEY: "test_sk_playwright_local_only",
      DJANGO_ALLOWED_HOSTS: "localhost",
      FIRST_ADMIN_SETUP_TOKEN: setupToken,
      PLAYWRIGHT_PORT: String(port),
      PASSKEY_ENABLED: "1",
      PASSKEY_RP_ID: "localhost",
      PASSKEY_RP_NAME: "Fliegerlager E2E",
      PASSKEY_ORIGIN: baseURL,
    };

    const serverProcess = spawn("bash", ["scripts/start-e2e.sh"], { env, cwd: process.cwd() });
    try {
      await waitForServer(baseURL, serverProcess);
      await use({
        baseURL,
        setupToken,
        runShell: (source) => runShell(env, source),
      });
    } finally {
      if (!serverProcess.killed) serverProcess.kill();
      for (const suffix of ["", "-wal", "-shm"]) {
        if (fs.existsSync(dbPath + suffix)) fs.unlinkSync(dbPath + suffix);
      }
      const logPath = `/tmp/django-e2e-${port}.log`;
      if (fs.existsSync(logPath)) fs.unlinkSync(logPath);
    }
  },

  baseURL: async ({ isolatedApp }, use) => {
    await use(isolatedApp.baseURL);
  },
});

test.use({ locale: "de-DE", serviceWorkers: "block" });
test.describe.configure({ mode: "serial", timeout: 90_000 });

async function openIsolatedAdmin(page, setupToken) {
  await page.goto("/setup/");
  await expect(page.getByRole("heading", { name: "Ersteinrichtung" })).toBeVisible();
  await page.locator("#id_username").fill("admin");
  await page.locator("#id_email").fill("admin@example.test");
  await page.locator("#id_password1").fill("strong-test-pass-123");
  await page.locator("#id_password2").fill("strong-test-pass-123");
  await page.locator("#id_setup_token").fill(setupToken);
  await page.getByRole("button", { name: "Admin anlegen" }).click();
  await expect(page).toHaveURL(/\/camps\/$/);
}

function trackPageIssues(page) {
  const browserErrors = [];
  const failedRequests = [];

  page.on("console", (message) => {
    if (message.type() === "error") browserErrors.push(message.text());
  });
  page.on("pageerror", (error) => browserErrors.push(error.message));
  page.on("requestfailed", (request) => {
    const details = requestFailureDetails(request);
    if (!isBenignPageRequestFailure(details)) {
      failedRequests.push(`${details.method} ${details.url}${details.errorText ? ` (${details.errorText})` : ""}`);
    }
  });

  return { browserErrors, failedRequests };
}

async function setTheme(page, theme) {
  await page.emulateMedia({ colorScheme: theme });
  await page.evaluate((value) => {
    localStorage.setItem("fliegerlager-theme", value);
    document.documentElement.dataset.theme = value;
  }, theme);
}

async function assertNoHorizontalOverflow(page) {
  const metrics = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }));
  expect(metrics.scrollWidth).toBeLessThanOrEqual(metrics.innerWidth);
}

async function assertAcrossViewportsAndThemes(page, check) {
  for (const viewport of VIEWPORTS) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    for (const theme of THEMES) {
      await setTheme(page, theme);
      await assertNoHorizontalOverflow(page);
      await check(viewport, theme);
    }
  }
}

test("/camps/ empty state spans panel width without shadows or table tools", async ({ page, isolatedApp }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  isolatedApp.runShell("from billing.models import Camp; Camp.objects.all().delete()");
  await openIsolatedAdmin(page, isolatedApp.setupToken);
  await page.goto("/camps/");

  await assertAcrossViewportsAndThemes(page, async () => {
    const tableShadow = await page.locator("table").evaluate((el) => getComputedStyle(el).boxShadow);
    expect(tableShadow).toBe("none");

    const widthRatio = await page.evaluate(() => {
      const panel = document.querySelector(".camp-list-panel");
      const empty = document.querySelector("[data-camp-list-empty]");
      if (!panel || !empty) return 0;
      return empty.getBoundingClientRect().width / panel.getBoundingClientRect().width;
    });
    expect(widthRatio).toBeGreaterThanOrEqual(0.9);

    await expect(page.getByRole("link", { name: "Lager anlegen", exact: true })).toHaveCount(1);

    const tools = page.locator(".table-tools");
    if ((await tools.count()) > 0) {
      await expect(tools.first()).toBeHidden();
    }
  });

  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("/camps/ filled state supports German dates, wide search, sorting, empty filter, and keyboard", async ({ page, isolatedApp }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  isolatedApp.runShell(
    [
      "from datetime import date",
      "from billing.models import Camp",
      "Camp.objects.all().delete()",
      "Camp.objects.create(name='Alpha Nordlager', year=2026, starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 12), is_active=True)",
      "Camp.objects.create(name='Beta Suedlager', year=2025, starts_on=None, ends_on=None, is_active=False)",
      "Camp.objects.create(name='Gamma Westlager', year=2027, starts_on=date(2027, 8, 5), ends_on=date(2027, 8, 15), is_active=False)",
    ].join("\n"),
  );
  await openIsolatedAdmin(page, isolatedApp.setupToken);
  await page.goto("/camps/");

  await assertAcrossViewportsAndThemes(page, async (viewport) => {
    await expect(page.getByText("01.07.2026 – 12.07.2026")).toBeVisible();
    await expect(page.getByText("Nicht angegeben")).toBeVisible();

    if (viewport.name === "desktop") {
      const searchBox = page.locator('.table-tools input[type="search"]');
      await expect(searchBox).toBeVisible();
      const box = await searchBox.boundingBox();
      expect(box).not.toBeNull();
      expect(box.width).toBeGreaterThanOrEqual(280);

      const sortSelect = page.locator(".table-tools__sort select");
      await expect(sortSelect).toBeVisible();
    }
  });

  await page.setViewportSize({ width: 1280, height: 900 });
  await setTheme(page, "light");

  const sortSelect = page.locator(".table-tools__sort select");
  await sortSelect.selectOption("0:ascending");
  const firstAsc = await page.locator("tbody tr:not([hidden]) .camp-list-name a").first().innerText();
  await sortSelect.selectOption("0:descending");
  const firstDesc = await page.locator("tbody tr:not([hidden]) .camp-list-name a").first().innerText();
  expect(firstAsc).toBe("Alpha Nordlager");
  expect(firstDesc).toBe("Gamma Westlager");

  const searchInput = page.locator('.table-tools input[type="search"]');
  await searchInput.fill("Alpha Nordlager");
  await expect(page.locator("tbody tr:not([hidden]):has(.camp-list-name)")).toHaveCount(1);

  await searchInput.fill("zzzz-kein-treffer");
  const emptyFilter = page.locator("[data-table-empty-filter]");
  await expect(emptyFilter).toBeVisible();
  await expect(emptyFilter).toContainText("Keine passenden Lager gefunden.");

  await searchInput.fill("");
  const targetLink = page.getByRole("link", { name: "Alpha Nordlager", exact: true });
  await targetLink.focus();
  await expect(targetLink).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/camps\/\d+\/$/);

  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("/camps/new/ renders settings layout, switches, consent dialog, validation, and creates camp", async ({ page, isolatedApp }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  isolatedApp.runShell("from billing.models import Camp; Camp.objects.all().delete()");
  await openIsolatedAdmin(page, isolatedApp.setupToken);
  await page.goto("/camps/new/");

  await assertAcrossViewportsAndThemes(page, async () => {
    for (const heading of ["Stammdaten", "Zeitraum", "Betrieb & Finanzen", "Nutzerfunktionen"]) {
      await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
    }

    await expect(page.getByLabel(/^Aktiv:?$/)).toHaveCount(1);
    await expect(page.locator("#id_meal_booking_cutoff_time")).toHaveValue("12:00");

    for (const describedId of ["id_show_kiosk_invoices", "id_shift_ratio_per_night", "id_iban", "id_paypal_link"]) {
      const missingTargets = await page.locator(`#${describedId}`).evaluate((el) => {
        const ref = el.getAttribute("aria-describedby");
        if (!ref) return [];
        return ref.split(/\s+/).filter((id) => id && !document.getElementById(id));
      });
      expect(missingTargets).toEqual([]);
    }

    for (const switchId of ["id_is_active", "id_show_kiosk_invoices"]) {
      const control = page.locator(`#${switchId}`);
      await expect(control).toHaveAttribute("role", "switch");
      const geometry = await control.evaluate((input) => {
        const label = input.closest("label") || document.querySelector(`label[for="${input.id}"]`);
        const labelRect = label.getBoundingClientRect();
        const inputRect = input.getBoundingClientRect();
        const textSpan = label.querySelector("span");
        const textRect = textSpan ? textSpan.getBoundingClientRect() : labelRect;
        return {
          labelHeight: labelRect.height,
          textLeft: textRect.left,
          inputLeft: inputRect.left,
          inputRight: inputRect.right,
          labelRight: labelRect.right,
          labelLeft: labelRect.left,
        };
      });
      expect(geometry.labelHeight).toBeGreaterThanOrEqual(44);
      expect(geometry.inputLeft).toBeGreaterThan(geometry.textLeft);
      expect(geometry.labelRight - geometry.inputRight).toBeLessThanOrEqual(24);
      expect(geometry.textLeft - geometry.labelLeft).toBeLessThanOrEqual(24);
    }

    const checkboxGeometry = await page.locator("#id_feature_consent").evaluate((input) => {
      const label = input.closest("label");
      const labelRect = label.getBoundingClientRect();
      const inputRect = input.getBoundingClientRect();
      return {
        labelRight: labelRect.right,
        inputRight: inputRect.right,
      };
    });
    expect(checkboxGeometry.labelRight - checkboxGeometry.inputRight).toBeLessThanOrEqual(24);
  });

  await page.setViewportSize({ width: 1280, height: 900 });
  await setTheme(page, "light");

  const consent = page.locator("#id_feature_consent");
  const dialog = page.locator("#new-camp-impact");
  await consent.focus();
  await page.keyboard.press("Space");
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(consent).toBeFocused();

  await page.getByLabel(/^Name:?$/).fill("E2E Lager Fehler");
  // Bypass HTML5 client validation and number input restriction to exercise server-side error presentation.
  await page.locator("#id_year").evaluate((el) => {
    el.form.setAttribute("novalidate", "novalidate");
    el.setAttribute("type", "text");
  });
  await page.getByLabel(/^Jahr:?$/).fill("kein Jahr");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  const errorBox = page.locator('.camp-settings__errors[role="alert"]');
  await expect(errorBox).toBeVisible();
  const errorColors = await errorBox.evaluate((el) => {
    const style = getComputedStyle(el);
    return { color: style.color, borderColor: style.borderTopColor };
  });
  const parseRgb = (str) => (str.match(/\d+/g) || []).slice(0, 3).map(Number);
  const [cr, cg] = parseRgb(errorColors.color);
  expect(cr).toBeGreaterThan(cg);

  await page.getByLabel(/^Name:?$/).fill("E2E Neues Lager");
  await page.getByLabel(/^Jahr:?$/).fill("2026");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/\d+\/$/);

  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("/camps/<id>/edit/ shares localized date/time fields and keeps instant switches", async ({ page, isolatedApp }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  const campId = isolatedApp
    .runShell(
      [
        "from datetime import date, time",
        "from billing.models import Camp",
        "Camp.objects.all().delete()",
        "camp = Camp.objects.create(name='Edit Widget Lager', year=2026, starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 7), meal_booking_cutoff_time=time(12, 0), is_active=True)",
        "print(camp.pk)",
      ].join("\n"),
    )
    .trim();
  await openIsolatedAdmin(page, isolatedApp.setupToken);
  await page.goto(`/camps/${campId}/edit/`);

  await assertAcrossViewportsAndThemes(page, async () => {
    await expect(page.locator("#id_starts_on")).toHaveAttribute("lang", "de-DE");
    await expect(page.locator("#id_ends_on")).toHaveAttribute("lang", "de-DE");
    await expect(page.locator("#id_meal_booking_cutoff_time")).toHaveAttribute("lang", "de-DE");
    await expect(page.locator("#id_meal_booking_cutoff_time")).toHaveValue("12:00");
    await expect(page.locator("[data-camp-switch-toggle]")).toHaveCount(2);
  });

  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});
