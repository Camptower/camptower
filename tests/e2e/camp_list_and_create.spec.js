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
    const dbPath = path.join(process.env.E2E_DB_SNAPSHOT_DIR || os.tmpdir(), `e2e_camp_list_${port}.sqlite3`);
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
  // A URL match can precede completion of the redirected document's font loads.
  await page.waitForLoadState("load");
  await page.evaluate(async () => {
    await document.fonts.ready;
  });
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

test("/camps/ filled state supports German dates, wide search, sorting, empty filter, and keyboard", { tag: "@cross-browser" }, async ({ page, isolatedApp, browserName }) => {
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
  // The dated rows use this local font. Verify the Latin face really loads,
  // rather than measuring the layout with a fallback font.
  const dateFontStatuses = await page.evaluate(async () => {
    const faces = await document.fonts.load('400 16px "Spline Sans Mono"', "2026");
    await document.fonts.ready;
    return faces.map((face) => face.status);
  });
  expect(dateFontStatuses.length).toBeGreaterThan(0);
  expect(dateFontStatuses.every((status) => status === "loaded")).toBe(true);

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

  const table = page.getByRole("table");
  // CDP exposes Chromium-specific accessibility data. Keep all portable checks on every browser.
  const cdp = browserName === "chromium" ? await page.context().newCDPSession(page) : null;
  try {
    for (const mobileViewport of [
      { width: 390, height: 844 },
      { width: 780, height: 900 },
    ]) {
      await page.setViewportSize(mobileViewport);
      await setTheme(page, "light");
      // Allow table_tools.js requestAnimationFrame handler to update tabindex values after resize.
      await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      await assertNoHorizontalOverflow(page);

      const theadStyle = await table.locator("thead").evaluate((el) => {
        const style = getComputedStyle(el);
        return {
          display: style.display,
          position: style.position,
          width: style.width,
          height: style.height,
          overflow: style.overflow,
        };
      });
      expect(theadStyle.display, `mobile thead display at ${mobileViewport.width}px`).not.toBe("none");
      expect(theadStyle.position, `mobile thead position at ${mobileViewport.width}px`).toBe("absolute");
      expect(theadStyle.width, `mobile thead width at ${mobileViewport.width}px`).toBe("1px");
      expect(theadStyle.height, `mobile thead height at ${mobileViewport.width}px`).toBe("1px");
      expect(theadStyle.overflow, `mobile thead overflow at ${mobileViewport.width}px`).toBe("hidden");

      let columnHeaderNames = null;
      if (cdp) {
        const { nodes: axNodes } = await cdp.send("Accessibility.getFullAXTree");
        columnHeaderNames = axNodes
          .filter((node) => !node.ignored && node.role?.value === "columnheader")
          .map((node) => node.name?.value || "");
      }
      for (const headerName of ["Name", "Jahr", "Zeitraum", "Status"]) {
        const headerPattern = new RegExp(`^${headerName}(?:\\s+[↕↑↓])?$`);
        await expect(
          table.getByRole("columnheader", { name: headerPattern }),
          `columnheader ${headerName} at ${mobileViewport.width}px`,
        ).toHaveCount(1);
        if (columnHeaderNames !== null) {
          expect(
            columnHeaderNames.some((name) => headerPattern.test(name)),
            `Chromium AX columnheader ${headerName} at ${mobileViewport.width}px`,
          ).toBe(true);
        }
      }

      const sortButtons = table.locator("thead .table-sort-button");
      const sortButtonCount = await sortButtons.count();
      expect(sortButtonCount).toBe(4);
      for (let idx = 0; idx < sortButtonCount; idx += 1) {
        await expect(sortButtons.nth(idx)).toHaveAttribute("tabindex", "-1");
      }

      for (const labelText of ["Jahr", "Zeitraum"]) {
        const inlineLabel = table.locator(
          `tbody td[data-label="${labelText}"] .responsive-record-table__label`,
        ).first();
        await expect(inlineLabel).toBeVisible();
        await expect(inlineLabel).toHaveAttribute("aria-hidden", "true");
      }
    }

    await page.setViewportSize({ width: 1280, height: 900 });
    await setTheme(page, "light");
    await expect(table.locator("thead")).toHaveCSS("display", "none");
  } finally {
    if (cdp) await cdp.detach();
  }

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

const MAIN_SWITCHES = [
  { id: "id_is_active", label: "Aktiv" },
  { id: "id_show_kiosk_invoices", label: "Rechnungen im Kiosk anzeigen" },
];

const FEATURE_SWITCH_GROUPS = [
  {
    title: "Zugriff und Profile",
    switches: [
      { id: "id_feature_self_registration", label: "Selbstregistrierung" },
      { id: "id_feature_consent", label: "Lagerregeln und Unterlagen" },
      { id: "id_feature_profile", label: "Profil bearbeiten" },
      { id: "id_feature_family", label: "Familienmitglieder verwalten" },
      { id: "id_feature_partners", label: "Partnerfunktionen" },
    ],
  },
  {
    title: "Angebote und Lageralltag",
    switches: [
      { id: "id_feature_meals", label: "Essen buchen" },
      { id: "id_feature_drinks", label: "Getränke buchen" },
      { id: "id_feature_attendance", label: "Anwesenheit melden" },
      { id: "id_feature_shifts", label: "Dienste verwalten" },
      { id: "id_feature_notifications", label: "Optionale Benachrichtigungen" },
    ],
  },
  {
    title: "Finanzen",
    switches: [
      { id: "id_feature_expenses", label: "Auslagen einreichen" },
      { id: "id_feature_donations", label: "Spenden buchen" },
    ],
  },
  {
    title: "Verwaltung",
    switches: [{ id: "id_feature_kjfp", label: "KJFP-Export" }],
  },
];

const ALL_FEATURE_SWITCHES = FEATURE_SWITCH_GROUPS.flatMap((group) => group.switches);
const ALL_CREATE_SWITCHES = [...MAIN_SWITCHES, ...ALL_FEATURE_SWITCHES];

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

    expect(ALL_CREATE_SWITCHES).toHaveLength(15);
    for (const sw of ALL_CREATE_SWITCHES) {
      const control = page.locator(`#${sw.id}`);
      await expect(control).toHaveAttribute("role", "switch");
      await expect(page.getByRole("switch", { name: sw.label, exact: true })).toHaveCount(1);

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
          inputWidth: inputRect.width,
          inputHeight: inputRect.height,
          labelRight: labelRect.right,
          labelLeft: labelRect.left,
        };
      });
      expect(geometry.inputWidth).toBe(36);
      expect(geometry.inputHeight).toBe(20);
      expect(geometry.labelHeight).toBeGreaterThanOrEqual(44);
      expect(geometry.inputLeft).toBeGreaterThan(geometry.textLeft);
      expect(geometry.labelRight - geometry.inputRight).toBeLessThanOrEqual(24);
      expect(geometry.textLeft - geometry.labelLeft).toBeLessThanOrEqual(24);
    }

    for (const group of FEATURE_SWITCH_GROUPS) {
      const groupSection = page
        .locator("section.camp-create__feature-group")
        .filter({ has: page.getByRole("heading", { level: 3, name: group.title, exact: true }) });
      await expect(groupSection).toHaveCount(1);
      await expect(groupSection).toBeVisible();
      await expect(groupSection).toHaveAccessibleName(group.title);
      await expect(groupSection).not.toHaveAttribute("aria-label", /.+/);
      const maxRightDelta = await groupSection.evaluate((section) => {
        const rights = [...section.querySelectorAll('input[role="switch"]')].map(
          (el) => el.getBoundingClientRect().right,
        );
        if (rights.length === 0) return Infinity;
        return Math.max(...rights) - Math.min(...rights);
      });
      expect(maxRightDelta).toBeLessThanOrEqual(2);
    }

    const consentControl = page.locator("#id_feature_consent");
    await expect(consentControl).not.toBeChecked();
    const contrastColors = await consentControl.evaluate((input) => {
      const group = input.closest(".camp-create__feature-group");
      return {
        trackBg: getComputedStyle(input).backgroundColor,
        groupBg: group ? getComputedStyle(group).backgroundColor : "",
      };
    });
    expect(contrastColors.groupBg).not.toBe("");
    expect(contrastColors.trackBg).not.toBe(contrastColors.groupBg);

    await page.locator("#id_feature_self_registration").focus();
    await page.keyboard.press("Tab");
    await expect(consentControl).toBeFocused();
    const focusStyle = await consentControl.evaluate((input) => ({
      isFocusVisible: input.matches(":focus-visible"),
      outlineStyle: getComputedStyle(input).outlineStyle,
    }));
    expect(focusStyle.isFocusVisible).toBe(true);
    expect(focusStyle.outlineStyle).toBe("solid");
  });

  await page.setViewportSize({ width: 1280, height: 900 });
  await setTheme(page, "light");

  const consent = page.locator("#id_feature_consent");
  const dialog = page.locator("#new-camp-impact");
  const registration = page.locator("#id_feature_self_registration");
  const thumbDuration = () => registration.evaluate(input => getComputedStyle(input, "::before").transitionDuration);
  expect(await thumbDuration()).toBe("0.1s, 0.1s");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(registration).toHaveCSS("transition-duration", "0s");
  expect(await thumbDuration()).toBe("0s");
  const initial = await registration.isChecked();
  for (const checked of [!initial, initial]) {
    await registration.press("Space");
    await expect(registration).toBeChecked({ checked });
    await expect(registration).toBeFocused();
    expect(await registration.evaluate(input => input.getAnimations({ subtree: true }).length)).toBe(0);
  }
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await consent.focus();
  await page.keyboard.press("Space");
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(consent).toBeFocused();
  await expect(consent).not.toBeChecked();

  const meals = page.locator("#id_feature_meals");
  await expect(meals).toBeChecked();
  await meals.focus();
  await page.keyboard.press("Space");
  await expect(meals).not.toBeChecked();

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
  await expect(page.locator("#id_feature_meals")).not.toBeChecked();

  await page.getByLabel(/^Name:?$/).fill("E2E Neues Lager");
  await page.getByLabel(/^Jahr:?$/).fill("2026");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/\d+\/$/);

  const createdUrl = new URL(page.url());
  const createdCampId = createdUrl.pathname.match(/\/camps\/(\d+)\/$/)[1];
  const mealsEnabled = isolatedApp
    .runShell(
      [
        "from billing.models import CampFeatureOverride",
        `override = CampFeatureOverride.objects.get(camp_id=${createdCampId}, feature_id='meals')`,
        "print(override.enabled)",
      ].join("\n"),
    )
    .trim();
  expect(mealsEnabled).toBe("False");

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

test("Lagerzeitraum bleibt bis zur Korrektur unverändert", { tag: "@cross-browser" }, async ({ page, isolatedApp }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  await openIsolatedAdmin(page, isolatedApp.setupToken);
  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await page.locator("#id_name").fill("Tageslager");
  await page.locator("#id_year").fill("2026");
  await page.locator("#id_starts_on").fill("2026-07-12");
  await page.locator("#id_ends_on").fill("2026-07-11");
  const checkError = async () => {
    const summary = page.locator(".camp-settings__errors");
    const error = "Das Enddatum darf nicht vor dem Startdatum liegen.";
    await expect(summary).toBeFocused();
    await expect(summary).toContainText(error);
    await expect(page.locator("#id_ends_on_error")).toHaveText(error);
    await expect(page.locator("#id_starts_on")).toHaveValue("2026-07-12");
    await summary.locator('a[href="#id_ends_on"]').press("Enter");
    await expect(page.locator("#id_ends_on")).toBeFocused();
    await assertNoHorizontalOverflow(page);
  };
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await checkError();
  const dates = () => isolatedApp.runShell(`
from billing.models import Camp
print([str(d) for d in Camp.objects.filter(name="Tageslager").values_list("ends_on", flat=True)])
`).trim();
  expect(dates()).toBe("[]");
  await page.locator("#id_ends_on").fill("2026-07-12");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/\d+\/$/);
  const edit = new URL("edit/", page.url()).pathname;
  await page.locator(`#admin-sidebar-items a[href="${edit}"]`).click();
  await page.setViewportSize({ width: 390, height: 884 });
  await setTheme(page, "dark");
  await page.locator("#id_ends_on").fill("2026-07-10");
  const save = page.getByRole("button", { name: "Änderungen speichern", exact: true });
  await save.press("Enter");
  await checkError();
  expect(dates()).toBe("['2026-07-12']");
  await page.locator("#id_ends_on").fill("2026-07-14");
  await save.press("Enter");
  await expect(page).toHaveURL(/\/camps\/\d+\/$/);
  expect(dates()).toBe("['2026-07-14']");
  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});
