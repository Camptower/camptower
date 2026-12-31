const { openCampGroup, openAppearanceSwitch } = require("./kioskAccess");
const { fillSetupToken, runDjangoShell, expect, test, waitForPageFonts } = require("./fixtures");
const { KIOSK_ACCESS_PIN, configureCampKioskAccess, openCampNavigation, openKiosk } = require("./kioskAccess");
const { isBenignPageRequestFailure, requestFailureDetails } = require("./requestFailureFilter");

const { syntheticPdfBuffer } = require("./syntheticPdf");

test.use({ serviceWorkers: "block" });

const VIEWPORTS = [
  { name: "13 Zoll Laptop", width: 1280, height: 800 },
  { name: "Laptop", width: 1440, height: 900 },
  { name: "Monitor", width: 1920, height: 1080 },
  { name: "27 Zoll Monitor", width: 2560, height: 1440 },
  { name: "iPhone 14", width: 390, height: 844 },
  { name: "iPhone 17 Pro", width: 393, height: 852 },
  { name: "iPhone 17 Pro Max", width: 430, height: 932 },
];

async function isVisible(locator) {
  return locator.isVisible().catch(() => false);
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

async function assertNoUnexpectedOverflow(page) {
  const result = await page.evaluate(() => {
    const viewportWidth = document.documentElement.clientWidth;
    const bodyOverflow = document.documentElement.scrollWidth - viewportWidth;
    const failures = [];
    const selectors = [
      "header.topbar",
      ".brand",
      ".topbar nav",
      ".toolbar",
      ".actions",
      ".exportbar",
      "button",
      "a.button",
      "input",
      "select",
      "textarea",
      "label",
      "h1",
    ];

    const isInsideHorizontalScroller = (element) => {
      for (let node = element.parentElement; node; node = node.parentElement) {
        const overflowX = window.getComputedStyle(node).overflowX;
        if ((overflowX === "auto" || overflowX === "scroll") && node.scrollWidth > node.clientWidth) {
          return true;
        }
      }
      return false;
    };

    for (const element of document.querySelectorAll(selectors.join(","))) {
      const rect = element.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) {
        continue;
      }
      if ((rect.left < -1 || rect.right > viewportWidth + 1) && !isInsideHorizontalScroller(element)) {
        failures.push(`${element.tagName.toLowerCase()} ${element.textContent.trim().slice(0, 80)}`);
      }
      const display = window.getComputedStyle(element).display;
      const hasInternallyScrollableValue = element instanceof HTMLInputElement;
      if (
        !hasInternallyScrollableValue &&
        display !== "inline" &&
        element.scrollWidth > element.clientWidth + 1 &&
        !element.closest("table")
      ) {
        failures.push(`text overflow: ${element.tagName.toLowerCase()} ${element.textContent.trim().slice(0, 80)}`);
      }
    }

    return { bodyOverflow, failures };
  });

  expect(result.bodyOverflow, "Unerwarteter horizontaler Seiten-Overflow").toBeLessThanOrEqual(1);
  expect(result.failures, "Elemente laufen aus der Anzeige oder aus ihrem Container").toEqual([]);
}

async function assertPanelGridTrackAndTableScrollerContained(panel) {
  const layout = await panel.evaluate((panelElement) => {
    const tolerance = 1;
    const viewportWidth = document.documentElement.clientWidth;
    const panelRect = panelElement.getBoundingClientRect();
    const overflowingContent = [...panelElement.children]
      .filter((child) => child.tagName !== "TABLE" && child.getClientRects().length > 0)
      .filter((child) => {
        const rect = child.getBoundingClientRect();
        return rect.left < panelRect.left - tolerance || rect.right > panelRect.right + tolerance;
      })
      .map((child) => `${child.tagName.toLowerCase()}.${child.className || "without-class"}`);
    const table = panelElement.querySelector("table[data-sortable][data-filterable]");
    let tableScroller = table;
    while (tableScroller && tableScroller !== panelElement) {
      const overflowX = window.getComputedStyle(tableScroller).overflowX;
      if (overflowX === "auto" || overflowX === "scroll") {
        break;
      }
      tableScroller = tableScroller.parentElement;
    }
    const tableIsWide = table ? table.scrollWidth > table.clientWidth + tolerance : false;
    const tableRect = table ? table.getBoundingClientRect() : null;
    const tableExceedsPanel = tableRect
      ? tableRect.left < panelRect.left - tolerance || tableRect.right > panelRect.right + tolerance
      : false;
    const scrollerRect = tableScroller && tableScroller !== panelElement ? tableScroller.getBoundingClientRect() : null;
    return {
      panelInsideViewport: panelRect.left >= -tolerance && panelRect.right <= viewportWidth + tolerance,
      overflowingContent,
      wideTableHasScroller:
        (viewportWidth <= 780 && !tableIsWide && !tableExceedsPanel) || Boolean(scrollerRect),
      scrollerInsidePanel:
        !scrollerRect ||
        (scrollerRect.left >= panelRect.left - tolerance && scrollerRect.right <= panelRect.right + tolerance),
    };
  });

  expect(layout.panelInsideViewport, "Der Panel-Grid-Track muss im Viewport bleiben").toBe(true);
  expect(layout.overflowingContent, "Toolbar und normaler Panel-Inhalt duerfen nicht ueberlaufen").toEqual([]);
  expect(layout.wideTableHasScroller, "Eine breite Tabelle braucht einen horizontalen Scroller").toBe(true);
  expect(layout.scrollerInsidePanel, "Der Tabellen-Scroller muss im Panel bleiben").toBe(true);
}

async function assertKioskProfileLayout(page, expectedViewportWidth) {
  const form = page.locator(".kiosk-profile-form");
  const editableControls = form.locator(
    "input:not([type=hidden]):not([disabled]):not([readonly]), select:not([disabled]), textarea:not([disabled]):not([readonly])",
  );
  const actions = form.locator(".kiosk-profile-form__actions .button");
  const layout = await form.evaluate((profileForm) => {
    const visibleEditableControls = [
      ...profileForm.querySelectorAll(
        "input:not([type=hidden]):not([disabled]):not([readonly]), select:not([disabled]), textarea:not([disabled]):not([readonly])",
      ),
    ].filter((control) => control.getClientRects().length > 0);
    const fieldGroups = [...profileForm.querySelectorAll(".kiosk-profile-form__field")];
    const actionElements = [...profileForm.querySelectorAll(".kiosk-profile-form__actions .button")];
    const rect = profileForm.getBoundingClientRect();
    return {
      form: { left: rect.left, right: rect.right, width: rect.width },
      controls: visibleEditableControls.map((control) => {
        const controlRect = control.getBoundingClientRect();
        return {
          boxSizing: getComputedStyle(control).boxSizing,
          height: controlRect.height,
          id: control.id,
          left: controlRect.left,
          right: controlRect.right,
          width: controlRect.width,
        };
      }),
      groupGaps: fieldGroups.slice(1).map((group, index) => {
        const previous = fieldGroups[index].getBoundingClientRect();
        const next = group.getBoundingClientRect();
        return next.top >= previous.bottom ? next.top - previous.bottom : next.left - previous.right;
      }),
      cardWidth: profileForm.closest(".kiosk-profile-layout__main").clientWidth,
      cardPadding: parseFloat(getComputedStyle(profileForm.closest(".kiosk-profile-layout__main")).paddingInlineStart),
      actions: actionElements.map((action) => {
        const actionRect = action.getBoundingClientRect();
        return { height: actionRect.height, width: actionRect.width };
      }),
    };
  });

  expect(layout.form.width).toBeCloseTo(layout.cardWidth - 2 * layout.cardPadding, 0);
  if (expectedViewportWidth <= 520) expect(layout.form.width).toBeGreaterThanOrEqual(expectedViewportWidth - 60);
  expect(layout.controls).toHaveLength(7);
  for (const control of layout.controls) {
    expect(control.left).toBeGreaterThanOrEqual(layout.form.left - 1);
    expect(control.right).toBeLessThanOrEqual(layout.form.right + 1);
    expect(control.width).toBeGreaterThan(0);
    expect(control.height, `${control.id} ist niedriger als 44px`).toBeGreaterThanOrEqual(44);
    expect(control.boxSizing).toBe("border-box");
  }
  expect(layout.groupGaps.every((gap) => gap >= 12)).toBe(true);
  expect(layout.actions).toHaveLength(2);
  expect(Math.abs(layout.actions[0].width - layout.actions[1].width)).toBeLessThanOrEqual(1);
  for (const action of layout.actions) {
    expect(action.height).toBeGreaterThanOrEqual(44);
    if (expectedViewportWidth <= 520) {
      expect(action.width).toBeCloseTo((layout.form.width - 12) / 2, 0);
    } else {
      expect(action.width).toBeLessThanOrEqual(160);
    }
  }
  await expect(editableControls).toHaveCount(7);
  await assertNoUnexpectedOverflow(page);
}

async function assertKioskCardsDoNotOverlap(page) {
  const overlaps = await page.locator("[data-kiosk-card]").evaluateAll((cards) => {
    const rectangles = cards.map((card) => ({
      key: card.dataset.kioskCard,
      rect: card.getBoundingClientRect(),
    }));
    const failures = [];

    for (let leftIndex = 0; leftIndex < rectangles.length; leftIndex += 1) {
      for (let rightIndex = leftIndex + 1; rightIndex < rectangles.length; rightIndex += 1) {
        const left = rectangles[leftIndex];
        const right = rectangles[rightIndex];
        const horizontalOverlap = left.rect.left < right.rect.right - 1 && left.rect.right > right.rect.left + 1;
        const verticalOverlap = left.rect.top < right.rect.bottom - 1 && left.rect.bottom > right.rect.top + 1;
        if (horizontalOverlap && verticalOverlap) failures.push(`${left.key}/${right.key}`);
      }
    }

    return failures;
  });

  expect(overlaps, "Kiosk-Karten überlappen sich").toEqual([]);
}

async function expectModalDialogIds(page, expectedIds) {
  await expect
    .poll(() =>
      page.evaluate(() =>
        [...document.querySelectorAll("dialog")]
          .filter((dialog) => dialog.open || dialog.matches(":modal"))
          .map((dialog) => dialog.id),
      ),
    )
    .toEqual(expectedIds);
}

async function assertReadableContrast(locator, minimumRatio = 4.5) {
  const colors = await locator.evaluate((element) => {
    const styles = window.getComputedStyle(element);
    return { background: styles.backgroundColor, foreground: styles.color };
  });
  assertColorContrast(colors, minimumRatio);
}

function assertColorContrast(colors, minimumRatio) {
  const parseRgb = (value) => value.match(/[\d.]+/g).slice(0, 3).map(Number);
  const luminance = (value) => {
    const channels = parseRgb(value).map((channel) => {
      const normalized = channel / 255;
      return normalized <= 0.04045
        ? normalized / 12.92
        : ((normalized + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
  };
  const foreground = luminance(colors.foreground);
  const background = luminance(colors.background);
  const ratio = (Math.max(foreground, background) + 0.05) / (Math.min(foreground, background) + 0.05);

  expect(ratio, `Kontrast ${colors.foreground} auf ${colors.background}`).toBeGreaterThanOrEqual(minimumRatio);
}

const berlinDateFormatter = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Europe/Berlin",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

function berlinDateParts(date) {
  return Object.fromEntries(
    berlinDateFormatter
      .formatToParts(date)
      .filter(({ type }) => type !== "literal")
      .map(({ type, value }) => [type, value]),
  );
}

function addDays(date, days) {
  const { year, month, day } = berlinDateParts(date);
  return new Date(Date.UTC(Number(year), Number(month) - 1, Number(day) + days, 12));
}

function dateInputValue(date) {
  const { year, month, day } = berlinDateParts(date);
  return `${year}-${month}-${day}`;
}

function campYear(date) {
  return berlinDateParts(date).year;
}

function germanDate(date) {
  const { year, month, day } = berlinDateParts(date);
  return `${day}.${month}.${year}`;
}

test("date helpers keep the Europe/Berlin calendar date across DST boundaries", () => {
  const cases = [
    ["2026-03-28T23:30:00Z", "2026-03-29", "29.03.2026"],
    ["2026-03-29T22:30:00Z", "2026-03-30", "30.03.2026"],
    ["2026-10-24T22:30:00Z", "2026-10-25", "25.10.2026"],
    ["2026-10-25T23:30:00Z", "2026-10-26", "26.10.2026"],
    ["2026-12-31T23:30:00Z", "2027-01-01", "01.01.2027"],
  ];

  for (const [instant, expectedInput, expectedGerman] of cases) {
    const date = new Date(instant);
    expect(dateInputValue(date)).toBe(expectedInput);
    expect(germanDate(date)).toBe(expectedGerman);
    expect(campYear(date)).toBe(expectedInput.slice(0, 4));
  }
});

// A worker owns one database. Only remember that this account was used
// successfully here. Every new page still signs in through the real form.
let sharedAdminReady = false;

async function setupFirstAdmin(page) {
  await page.goto("/setup/");
  if (page.url().includes("/login/")) {
    if (!sharedAdminReady) {
      // Another spec may have initialized this worker with a different superuser.
      runDjangoShell(test.info().workerIndex, `
from django.contrib.auth import get_user_model

users = get_user_model().objects
if not users.filter(email__iexact="admin@example.test").exists():
    users.create_superuser("admin", "admin@example.test", "strong-test-pass-123")
`);
    }
    await submitAdminLogin(page);
    await expect(page).toHaveURL(/\/camps\/?$/);
    sharedAdminReady = true;
    return;
  }
  await expect(page).toHaveURL(/\/setup\/?$/);
  await expect(page.getByRole("heading", { name: "Ersteinrichtung" })).toBeVisible();
  await expect(page.getByAltText("CampTower", { exact: true })).toBeVisible();

  await page.locator("#id_username").fill("admin");
  await page.locator("#id_email").fill("admin@example.test");
  await page.locator("#id_password1").fill("strong-test-pass-123");
  await page.locator("#id_password2").fill("strong-test-pass-123");
  await fillSetupToken(page);
  await page.getByRole("button", { name: "Admin anlegen" }).click();

  await expect(page).toHaveURL(/\/camps\/?$/);
  await expect(page.getByRole("heading", { name: "Lager" })).toBeVisible();
  sharedAdminReady = true;
}

async function logout(page) {
  const menu = page.locator(".admin-profile-menu");
  if (!(await menu.evaluate(element => element.open))) {
    await menu.locator(":scope > summary").click();
  }
  await menu.getByRole("button", { name: "Abmelden" }).click();
  // WebKit can finish the click before the logout redirect starts.
  await page.waitForURL("/login/");
}

async function loginAsAdmin(page) {
  await page.goto("/login/");
  await submitAdminLogin(page);
}

async function submitAdminLogin(page) {
  await expect(page).toHaveURL(/\/login\/$/);
  await expect(page.getByRole("heading", { name: "CampTower" })).toBeVisible();
  await page.locator("#id_username").fill("admin@example.test");
  await page.locator("#id_password").fill("strong-test-pass-123");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Lager" })).toBeVisible();
}

async function createCamp(page, name = "Sommerlager", startOffsetDays = 2, durationDays = 2) {
  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await expect(page.getByRole("heading", { name: "Lager anlegen" })).toBeVisible();
  const suffix = Date.now().toString();
  const campName = `${name} ${suffix}`;
  const startDate = addDays(new Date(), startOffsetDays);
  const endDate = addDays(startDate, durationDays);
  await page.getByLabel("Name").fill(campName);
  await page.getByLabel("Jahr").fill(campYear(startDate));
  await page.getByLabel("Beginn").fill(dateInputValue(startDate));
  await page.getByLabel(/^Ende:?$/).fill(dateInputValue(endDate));
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
  await expect(page.getByText(campName).first()).toBeVisible();
  await configureCampKioskAccess(page);
  return campName;
}

async function createParticipant(page, firstName, lastName, email = "", pin = null) {
  await page.locator('[data-kpi="people"]').click();
  await page.getByRole("link", { name: "Teilnehmer anlegen" }).click();
  await expect(page.getByRole("heading", { name: "Teilnehmer anlegen" })).toBeVisible();
  await page.getByLabel("Vorname").fill(firstName);
  await page.getByLabel("Nachname").fill(lastName);
  if (email) await page.getByLabel("E-Mail-Adresse").fill(email);
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: `${firstName} ${lastName}` })).toBeVisible();
  if (pin) {
    await page.locator(".participant-more-actions > summary").click();
    await page.getByRole("link", { name: "PIN setzen", exact: true }).click();
    const pinDialog = page.getByRole("dialog", { name: "PIN setzen" });
    await pinDialog.getByLabel("Neue PIN").fill(pin);
    await pinDialog.getByRole("button", { name: "Speichern", exact: true }).click();
    await expect(page.getByText("Teilnehmer-PIN wurde gesetzt.")).toBeVisible();
    await expect(page.getByRole("heading", { name: `${firstName} ${lastName}` })).toBeVisible();
  }
}

async function openCampExpenses(page) {
  await openCampGroup(page, "finance");
  await page.locator('details[data-camp-nav-group="finance"]').getByRole("link", { name: /^Auslagen(?:\s|$)/ }).click();
  await expect(page).toHaveURL(/\/camps\/\d+\/expenses\/$/);
}

test("Admin completes setup, login, camp workflow and logout", { tag: "@cross-browser" }, async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page);

  await page.locator('[data-kpi="people"]').click();
  await expect(page.getByRole("link", { name: "Teilnehmer anlegen" })).toBeVisible();
  await page.getByRole("link", { name: "Übersicht", exact: true }).click();
  await openCampGroup(page, "finance");
  await expect(page.getByRole("link", { name: "Preise verwalten" }).first()).toBeVisible();
  const campUrl = page.url();
  await openCampExpenses(page);
  await expect(page.getByRole("link", { name: "Auslage erfassen" })).toBeVisible();
  await page.goto(campUrl);
  await openCampGroup(page, "participants");
  await expect(page.getByRole("link", { name: "Teilnehmer importieren" })).toBeVisible();
  await openCampGroup(page, "reports");
  await expect(page.locator('#admin-sidebar-items').getByRole("link", { name: "Downloads", exact: true })).toBeVisible();
  await openCampGroup(page, "participants");
  await expect(page.locator(".participant-settlements")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Dienste verwalten" })).toHaveCount(0);
  await page.getByRole("link", { name: "Teilnehmerabrechnungen", exact: true }).click();
  await expect(page.locator(".participant-settlements").getByRole("table")).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator("html")).toHaveAttribute("data-admin-mobile-menu", "combined");
  const settlementLayout = await page.locator(".participant-settlements").evaluate((panel) => {
    const tableViewport = panel.querySelector(".admin-table-scroll");
    return {
      panelClientWidth: panel.clientWidth,
      panelScrollWidth: panel.scrollWidth,
      tableViewportClientWidth: tableViewport.clientWidth,
      tableViewportScrollWidth: tableViewport.scrollWidth,
    };
  });
  expect(settlementLayout.panelScrollWidth).toBeLessThanOrEqual(settlementLayout.panelClientWidth + 1);
  expect(settlementLayout.tableViewportScrollWidth).toBeGreaterThan(settlementLayout.tableViewportClientWidth);
  await assertNoUnexpectedOverflow(page);
  await logout(page);
  await expect(page).toHaveURL(/\/login\/?$/);
  await loginAsAdmin(page);
});

test("Camp download links meet the mobile touch target contract", async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "Export-Touchziele", 0, 2);
  await openCampGroup(page, "reports");
  await page.locator('#admin-sidebar-items').getByRole("link", { name: "Downloads", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Downloads", exact: true })).toBeVisible();

  const exportNames = [
    "Abrechnung als CSV herunterladen",
    "Arbeitsmappe herunterladen",
    "Getränke als CSV herunterladen",
    "Anwesenheit als Arbeitsmappe herunterladen",
  ];

  for (const viewport of [
    { width: 390, height: 844 },
    { width: 844, height: 390 },
  ]) {
    await page.setViewportSize(viewport);
    for (const name of exportNames) {
      const link = page.locator(".exportbar").getByRole("link", { name, exact: true });
      await expect(link).toBeVisible();
      const metrics = await link.evaluate((element) => ({
        boundingHeight: element.getBoundingClientRect().height,
        minHeight: Number.parseFloat(window.getComputedStyle(element).minHeight),
      }));
      expect(metrics.boundingHeight, `${name} bounding height at ${viewport.width}px`).toBeGreaterThanOrEqual(44);
      expect(metrics.minHeight, `${name} computed min-height at ${viewport.width}px`).toBeGreaterThanOrEqual(44);
    }
  }
});

test("Mobile touch targets follow the 780px portrait breakpoint", async ({ page }) => {
  await setupFirstAdmin(page);

  const viewports = [
    { width: 769, height: 900, requiresTouchTargets: true },
    { width: 780, height: 900, requiresTouchTargets: true },
    { width: 781, height: 900, requiresTouchTargets: false },
    { width: 900, height: 390, requiresTouchTargets: true },
  ];

  for (const viewport of viewports) {
    await page.setViewportSize(viewport);
    await page.goto("/camps/new/");
    await expect(page.getByRole("heading", { name: "Lager anlegen" })).toBeVisible();

    const themeSwitch = await openAppearanceSwitch(page, "Dunkles Farbschema");
    const controls = [
      themeSwitch,
      page.getByLabel("Name"),
      page.getByLabel("Jahr"),
      page.getByLabel("Beginn"),
      page.getByLabel(/^Ende:?$/),
      page.getByRole("button", { name: "Speichern" }),
    ];
    const heights = await Promise.all(
      controls.map((control) => control.evaluate((element) => element.getBoundingClientRect().height)),
    );

    if (viewport.requiresTouchTargets) {
      for (const height of heights) {
        expect(height, `Touch target at ${viewport.width}x${viewport.height}`).toBeGreaterThanOrEqual(44);
      }
    } else {
      expect(heights[0], "Darstellungsschalter behält sein zugängliches Mindestziel").toBeGreaterThanOrEqual(44);
      expect(heights[5], "Portrait 781px bleibt außerhalb des Touch-Target-Breakpoints").toBeLessThan(44);
    }
  }
});

test("Mobile preorder switches save independently and show help below their touch targets", async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "Vorbestellungen-Touch", 0, 2);
  const preorderUrl = new URL("preorders/", page.url()).pathname;

  for (const colorScheme of ["light", "dark"]) {
    await page.emulateMedia({ colorScheme });
    for (const viewport of [
      { width: 390, height: 844 },
      { width: 844, height: 390 },
    ]) {
      await page.setViewportSize(viewport);
      await page.goto(preorderUrl);
      await expect(page.getByRole("heading", { name: "Vorbestellungen" })).toBeVisible();

      const switches = page.locator("main").getByRole("switch");
      await expect(switches).toHaveCount(2);
      for (const [index, meal] of ["Frühstück", "Abendessen"].entries()) {
        const control = switches.nth(index);
        await expect(control).toHaveAccessibleName(meal + " vor Lagerbeginn freigeben");
        await expect(control).toHaveAccessibleDescription(/vorbestellt|Vorbestell|Lagerbeginn/);
        const metrics = await control.evaluate((element) => {
          const field = element.closest("[data-camp-switch-row]");
          const help = document.getElementById(element.getAttribute("aria-describedby"));
          return {
            display: getComputedStyle(field).display,
            container: field.getBoundingClientRect().toJSON(),
            input: element.getBoundingClientRect().toJSON(),
            label: element.querySelector(".appearance-switch__label").getBoundingClientRect().toJSON(),
            help: help.getBoundingClientRect().toJSON(),
          };
        });
        expect(metrics.input.width).toBeGreaterThanOrEqual(44);
        expect(metrics.input.height).toBeGreaterThanOrEqual(44);
        expect(metrics.help.left).toBeCloseTo(metrics.container.left, 0);
        expect(metrics.help.right).toBeCloseTo(metrics.container.right, 0);
        expect(metrics.help.top).toBeGreaterThanOrEqual(Math.max(metrics.label.bottom, metrics.input.bottom));
        expect(metrics.display).toBe("grid");
        await control.focus();
        await expect(control).toBeFocused();
      }
      const breakfast = switches.first();
      const dinner = switches.last();
      const next = (await breakfast.getAttribute("aria-checked")) === "true" ? "false" : "true";
      await breakfast.press("Space");
      await expect(page.locator("[data-camp-switch-status]")).toContainText("Gespeichert");
      await expect(breakfast).toBeFocused();
      await page.reload();
      await expect(breakfast).toHaveAttribute("aria-checked", next);
      await expect(dinner).toHaveAttribute("aria-checked", "false");
      await assertNoUnexpectedOverflow(page);
    }
  }
  await assertNoUnexpectedOverflow(page);
});

test("Mobile checkbox errors stay below the control row", async ({ page }, testInfo) => {
  const campName = await openSeededKioskScenario(page, testInfo, "Umlage-Touch", "786410");
  await page.getByRole("button", { name: /Weitere Bereiche öffnen/ }).or(page.locator(".kiosk-mobile-bottom-nav").getByRole("link", { name: "Mehr" })).click();
  await page.getByRole("button", { name: "Gemeinschaftsausgaben" }).click();
  await page.getByRole("link", { name: "Antrag einreichen" }).click();
  await page.getByLabel("Kategorie").selectOption({ label: "Verbrauchsmaterial" });
  await page.getByLabel("Beschreibung").fill("Langer Testbeleg für die Umlageprüfung");
  await page.getByLabel("Betrag").fill("42.00");
  await page.getByLabel("Zahlungsdatum").fill(dateInputValue(new Date()));
  // Finish editing the native date control before clicking the submit button.
  await page.getByLabel("Zahlungsdatum").press("Tab");
  const saveRequest = page.getByRole("button", { name: "Speichern" });
  await saveRequest.evaluate(button => button.scrollIntoView({ block: "center", behavior: "instant" }));
  await expect(saveRequest).toBeInViewport();
  await saveRequest.click();
  await expect(page.getByText("Antrag auf Gemeinschaftsausgabe eingereicht.")).toBeVisible();
  await page.getByRole("button", { name: "Abmelden" }).first().click();
  await loginAsAdmin(page);
  await page.getByRole("link", { name: campName, exact: true }).click();
  await openCampExpenses(page);
  await expect(page.getByRole("link", { name: "Genehmigen & Umlegen" })).toBeVisible();
  await page.getByRole("link", { name: "Genehmigen & Umlegen" }).click();
  await expect(page.getByRole("heading", { name: /Umlage genehmigen:/ })).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByLabel("Umlagemethode").selectOption("selected");
  await page.getByRole("button", { name: "Speichern" }).click();
  const validationMessage = page.getByText("Bitte wähle mindestens einen Teilnehmer aus.");

  for (const colorScheme of ["light", "dark"]) {
    await page.emulateMedia({ colorScheme });
    for (const viewport of [
      { width: 390, height: 844 },
      { width: 844, height: 390 },
    ]) {
      await page.setViewportSize(viewport);
      await expect(validationMessage).toBeVisible();

      const field = page.locator('form.form-grid > .checkbox-form-field:has(input[type="checkbox"]):has(.errorlist)');
      const metrics = await field.evaluate((element) => {
        const container = element.getBoundingClientRect();
        const controls = [...element.querySelectorAll('input[type="checkbox"], input[type="checkbox"] + label')];
        const controlBottom = Math.max(...controls.map((control) => control.getBoundingClientRect().bottom));
        const error = element.querySelector(".errorlist").getBoundingClientRect();
        return {
          container: { left: container.left, right: container.right },
          controlBottom,
          error: { left: error.left, right: error.right, top: error.top, height: error.height },
          display: window.getComputedStyle(element).display,
        };
      });

      expect(metrics.display, `${viewport.width}px ${colorScheme} uses a field layout`).toBe("grid");
      expect(metrics.error.left, `${viewport.width}px error starts at field`).toBeCloseTo(metrics.container.left, 0);
      expect(metrics.error.right, `${viewport.width}px error spans field`).toBeCloseTo(metrics.container.right, 0);
      expect(metrics.error.top, `${viewport.width}px error follows controls`).toBeGreaterThanOrEqual(metrics.controlBottom);
      const checkbox = field.locator('input[type="checkbox"]');
      await checkbox.focus();
      await expect(checkbox).toBeFocused();
      await assertNoUnexpectedOverflow(page);
    }
  }
});

test("Mobile normal helptext fields stay vertical", async ({ page }) => {
  await setupKioskScenario(page, "Normal-Helptext-Touch");
  const openKioskMenu = page
    .getByRole("button", { name: /Weitere Bereiche öffnen/ })
    .or(page.locator(".kiosk-mobile-bottom-nav").getByRole("link", { name: "Mehr" }));
  await openKioskMenu.click();
  const kioskMenu = page.locator("dialog#kiosk-menu-dialog");
  await waitForKioskDialogReady(page, kioskMenu, "kiosk-menu-dialog");
  await kioskMenu.getByRole("button", { name: /Familie/ }).click();
  const familyManagementDialog = page.locator("dialog#family-management-dialog");
  await waitForKioskDialogReady(page, familyManagementDialog, "family-management-dialog");
  await familyManagementDialog.getByRole("button", { name: "Anlegen" }).click();
  const familyDialog = page.locator("dialog#family-dialog");
  await waitForKioskDialogReady(page, familyDialog, "family-dialog");

  for (const viewport of [
    { width: 390, height: 844 },
    { width: 844, height: 390 },
  ]) {
    await page.setViewportSize(viewport);
    const field = familyDialog.locator('form.form-grid > p:has(> .helptext)').filter({ hasText: "Persönliche PIN" });
    const metrics = await field.evaluate((element) => {
      const container = element.getBoundingClientRect();
      const label = element.querySelector("label").getBoundingClientRect();
      const input = element.querySelector("input").getBoundingClientRect();
      const help = element.querySelector(".helptext").getBoundingClientRect();
      return {
        container: { left: container.left, right: container.right },
        label: { top: label.top, bottom: label.bottom },
        input: { left: input.left, right: input.right, top: input.top, bottom: input.bottom },
        help: { left: help.left, right: help.right, top: help.top },
      };
    });

    expect(metrics.input.left, `${viewport.width}px input starts at field`).toBeCloseTo(metrics.container.left, 0);
    expect(metrics.input.right, `${viewport.width}px input spans field`).toBeCloseTo(metrics.container.right, 0);
    expect(metrics.input.top, `${viewport.width}px input follows label`).toBeGreaterThanOrEqual(metrics.label.bottom);
    expect(metrics.help.left, `${viewport.width}px help starts at field`).toBeCloseTo(metrics.container.left, 0);
    expect(metrics.help.right, `${viewport.width}px help spans field`).toBeCloseTo(metrics.container.right, 0);
    expect(metrics.help.top, `${viewport.width}px help follows input`).toBeGreaterThanOrEqual(metrics.input.bottom);
  }
});

test("Admin configures and centrally revokes every camp kiosk access", async ({ page }) => {
  await setupFirstAdmin(page);
  const campName = await createCamp(page, "Lagerzugang");
  await logout(page);

  await page.goto("/kiosk/login/");
  await expect(page).toHaveURL(/\/kiosk\/access\/\?next=/);
  await expect(page.getByRole("heading", { name: "Lager-PIN eingeben" })).toBeVisible();
  await expect(page.getByLabel("Teilnehmer")).toHaveCount(0);
  await expect(page.locator("[data-pwa-install]")).toHaveCount(0);

  await page.getByLabel("Lager-PIN").fill("000000");
  await page.getByRole("button", { name: "Weiter" }).click();
  await expect(page.getByText("Lager-PIN ist ungültig.")).toBeVisible();
  await page.getByLabel("Lager-PIN").fill(KIOSK_ACCESS_PIN);
  await page.getByRole("button", { name: "Weiter" }).click();
  await expect(page).toHaveURL(/\/kiosk\/login\/$/);

  const accessCookie = (await page.context().cookies()).find(
    (cookie) => cookie.name === "fliegerlager_kiosk_access",
  );
  expect(accessCookie).toBeDefined();
  expect(accessCookie.httpOnly).toBe(true);
  expect(accessCookie.sameSite).toBe("Lax");
  expect(accessCookie.expires).toBeGreaterThan(Date.now() / 1000 + 29 * 24 * 60 * 60);

  await page.goto("/kiosk/access/");
  await expect(page).toHaveURL(/\/kiosk\/login\/$/);

  await loginAsAdmin(page);
  await page.getByRole("link", { name: campName, exact: true }).click();
  await openCampGroup(page, "settings");
  await page.getByRole("link", { name: "Lager-PIN verwalten" }).click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Alle Lagerzugänge widerrufen" }).click();
  await expect(page.getByText("Alle bestehenden Lagerzugänge wurden zentral widerrufen.")).toBeVisible();

  await page.goto("/kiosk/login/");
  await expect(page).toHaveURL(/\/kiosk\/access\/\?next=/);
  await expect(page.getByRole("heading", { name: "Lager-PIN eingeben" })).toBeVisible();
});

test("Pre-camp kiosk stays compact and exposes preparation areas with check-in", async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "Vorlager", 2, 4);
  await createParticipant(page, "Ada", "Lovelace", "", "123456");
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  const countdown = page.locator("[data-pre-camp-countdown]");
  const loginShell = page.locator(".kiosk-login-shell--pre-camp");
  await expect(countdown).toBeVisible();
  await expect(loginShell).toBeVisible();
  const loginSpacing = await page.evaluate(() => {
    const countdownRect = document.querySelector("[data-pre-camp-countdown]").getBoundingClientRect();
    const loginRect = document.querySelector(".kiosk-login-shell--pre-camp").getBoundingClientRect();
    return loginRect.top - countdownRect.bottom;
  });
  expect(loginSpacing).toBeLessThanOrEqual(32);

  await page.getByLabel("Teilnehmer").selectOption({ label: "Ada Lovelace" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();

  await expect(page.locator("[data-pre-camp-overview]")).toBeVisible();
  await expect(page.locator(".kiosk-live-header").getByRole("button", { name: "Abmelden" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Ada Lovelace" })).toBeVisible();
  await expect(page.locator('[data-kiosk-card="check-in"]')).toBeVisible();
  await expect(page.locator("[data-kiosk-card]")).toHaveCount(1);
  await page.getByRole("button", { name: /Weitere Bereiche öffnen/ }).or(page.locator(".kiosk-mobile-bottom-nav").getByRole("link", { name: "Mehr" })).click();
  const menu = page.locator("dialog#kiosk-menu-dialog");
  await expect(menu.getByRole("button", { name: /Familie/ })).toBeVisible();
  await expect(menu.getByRole("link", { name: /Partner & Aktivitäten/ })).toBeVisible();
  await expect(menu.getByRole("link", { name: /Hilfe/ })).toBeVisible();
  await expect(menu.getByRole("button", { name: /Kontakt Lagerleitung/ })).toBeVisible();
  await expect(menu.getByRole("button", { name: /Abendessen|Gemeinschaftsausgaben/ })).toHaveCount(0);
  await page.keyboard.press("Escape");

  for (const viewport of [
    { width: 1280, height: 800 },
    { width: 390, height: 844 },
  ]) {
    await page.setViewportSize(viewport);
    await assertNoUnexpectedOverflow(page);
  }
});

test("Admin registers and signs in with a passkey", { tag: "@cross-browser" }, async ({ context, page }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  await context.credentials.install();
  await setupFirstAdmin(page);

  const profileHeader = page.getByRole("navigation", { name: "Kopfzeile" });
  const summary = profileHeader.locator(".admin-profile-menu > summary");
  const passkeys = profileHeader.getByRole("link", { name: "Passkeys verwalten", exact: true });
  const overlay = page.getByRole("dialog", { name: "Passkeys verwalten" });
  const source = page.url();
  await summary.click();
  await passkeys.click();
  await overlay.getByLabel("Bezeichnung").fill("Playwright Passkey");
  await overlay.getByRole("button", { name: "Passkey hinzufügen" }).click();
  await expect(overlay.getByText("Playwright Passkey", { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(overlay).toBeHidden();
  await expect(summary).toBeFocused();
  await expect(page).toHaveURL(source);
  await page.setViewportSize({ width: 390, height: 844 });
  await assertNoUnexpectedOverflow(page);
  await (await openAppearanceSwitch(page, "Dunkles Farbschema")).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await assertNoUnexpectedOverflow(page);

  for (const signedIn of [true, false]) {
    if (signedIn) await page.goto("/login/");
    else await logout(page);
    await expect(page).toHaveURL(/\/login\/?$/);
    await expect(page.locator('script[src$="/billing/passkeys.js"]')).toHaveCount(1);

    let optionsRequests = 0;
    const countOptions = (request) => {
      if (request.method() === "POST" && new URL(request.url()).pathname === "/passkeys/authentication/options/") {
        optionsRequests += 1;
      }
    };
    page.on("request", countOptions);
    try {
      await page.getByRole("button", { name: "Mit Passkey anmelden" }).click();
      await expect(page).toHaveURL(/\/camps\/?$/);
      await expect(page.getByRole("heading", { name: "Lager" })).toBeVisible();
      expect(optionsRequests, `Authentication options requests with signedIn=${signedIn}`).toBe(1);
    } finally {
      page.off("request", countOptions);
    }
  }
  await summary.click();
  await passkeys.click();
  await expect(overlay.getByText("Playwright Passkey", { exact: true })).toBeVisible();
  const remove = overlay.getByRole("button", { name: "Entfernen" });
  page.once("dialog", confirmation => confirmation.dismiss());
  await remove.click();
  await expect(remove).toBeVisible();
  page.once("dialog", confirmation => confirmation.accept());
  await remove.click();
  await expect(overlay.getByText("Keine Passkeys registriert.")).toBeVisible();
  await overlay.getByRole("button", { name: "Schließen" }).click();
  await expect(summary).toBeFocused();
  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("Admin creates and edits a manual booking and sees the change log", async ({ page }) => {
  const correctedDescription =
    "Cola korrigiert mit ausführlicher Sonderkostbeschreibung und zusätzlicher Dokumentation für das Änderungsprotokoll";
  const campStart = addDays(new Date(), 2);
  const campEnd = addDays(campStart, 2);
  const serviceDate = dateInputValue(campStart);
  const serviceDateDisplay = new Intl.DateTimeFormat("de-DE", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  }).format(campStart);
  const { browserErrors, failedRequests } = trackPageIssues(page);
  await setupFirstAdmin(page);
  await createCamp(page);

  await openCampNavigation(page);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Preise verwalten" }).first().click();
  await page.getByRole("button", { name: "Getränk anlegen" }).click();
  const priceDialog = page.locator("dialog#price-rule-dialog");
  await priceDialog.getByLabel("Name / Bezeichnung").fill("Cola");
  await priceDialog.getByLabel("Einzelpreis (EUR)").fill("2.50");
  await priceDialog.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Preisregel wurde gespeichert.");
  await page.getByRole("link", { name: "Zurück zum Lager" }).click();
  await createParticipant(page, "Ada", "Lovelace");

  await page.locator(".participant-section-cards").getByRole("link", { name: /^Buchungen/ }).click();
  const openButton = page.getByRole("button", { name: "Buchung hinzufügen" });
  await openButton.click();

  const manualChargeDialog = page.getByRole("dialog", { name: "Manuelle Buchung" });
  await expect(manualChargeDialog).toBeVisible();
  await expect(manualChargeDialog.getByLabel("Preisregel auswählen")).toBeVisible();
  const serviceDateInput = manualChargeDialog.getByLabel("Leistungsdatum");
  await expect(serviceDateInput).toBeVisible();
  await expect(serviceDateInput).toHaveAttribute("required", "");
  await expect(serviceDateInput).toHaveAttribute("min", dateInputValue(campStart));
  await expect(serviceDateInput).toHaveAttribute("max", dateInputValue(campEnd));
  await expect(manualChargeDialog.getByLabel("Menge")).toHaveValue("1");
  await expect(manualChargeDialog.getByLabel("Notiz (optional)")).toBeVisible();
  expect(await manualChargeDialog.evaluate((element) => element.contains(document.activeElement))).toBe(true);
  await assertNoUnexpectedOverflow(page);
  await page.keyboard.press("Escape");
  await expect(manualChargeDialog).toBeHidden();
  await expect(openButton).toBeFocused();

  await page.setViewportSize({ width: 390, height: 844 });
  await openButton.click();
  const dialogBounds = await manualChargeDialog.boundingBox();
  expect(dialogBounds).not.toBeNull();
  expect(dialogBounds.x).toBeGreaterThanOrEqual(0);
  expect(dialogBounds.y).toBeGreaterThanOrEqual(0);
  expect(dialogBounds.x + dialogBounds.width).toBeLessThanOrEqual(391);
  expect(dialogBounds.y + dialogBounds.height).toBeLessThanOrEqual(845);

  await page.keyboard.press("Escape");
  await expect(manualChargeDialog).toBeHidden();
  await expect(openButton).toBeFocused();

  await (await openAppearanceSwitch(page, "Dunkles Farbschema")).click();
  await page.keyboard.press("Escape");
  await openButton.click();
  await assertReadableContrast(manualChargeDialog);
  await assertNoUnexpectedOverflow(page);
  await manualChargeDialog.getByLabel("Preisregel auswählen").selectOption({ label: "Cola (2,50 €)" });
  await serviceDateInput.fill(serviceDate);
  const quantityInput = manualChargeDialog.getByLabel("Menge");
  await quantityInput.evaluate((element) => element.removeAttribute("min"));
  await quantityInput.fill("0");
  await manualChargeDialog.getByRole("button", { name: "Buchen", exact: true }).click();

  await expect(manualChargeDialog).toBeVisible();
  expect(await manualChargeDialog.evaluate((element) => element.matches(":modal"))).toBe(true);
  await expect(manualChargeDialog.getByRole("alert")).toContainText("1");
  await expect(quantityInput).toBeFocused();

  await quantityInput.fill("2");
  await manualChargeDialog.getByLabel("Notiz (optional)").fill("Cola");
  await manualChargeDialog.getByRole("button", { name: "Buchen", exact: true }).click();

  await expect(page.getByRole("heading", { name: "Ada Lovelace" })).toBeVisible();
  await expect(page.getByRole("status")).toContainText("Buchung 'Cola' hinzugefügt.");
  await expect(page.getByRole("heading", { name: "Buchungen", exact: true })).toBeVisible();
  const bookings = page.locator("section.panel").filter({
    has: page.getByRole("heading", { name: "Buchungen", exact: true }),
  });
  const bookingRow = bookings.getByRole("row").filter({
    has: page.getByRole("cell", { name: /Cola$/ }),
  });
  await expect(bookingRow.getByRole("cell", { name: /B#\d{5}$/ })).toBeVisible();
  await expect(bookingRow.getByRole("cell", { name: /Getränke$/ })).toBeVisible();
  await expect(bookingRow.getByRole("cell", { name: /2,00$/ })).toBeVisible();
  await expect(bookingRow.getByRole("cell", { name: /2,50 €$/ })).toBeVisible();
  await expect(bookingRow.getByRole("cell", { name: /5,00 €$/ })).toBeVisible();
  await expect(bookingRow.locator('td[data-label="Datum"]')).toHaveText(serviceDateDisplay);
  await bookingRow.getByRole("link", { name: "Bearbeiten", exact: true }).click();
  const bookingDialog = page.getByRole("dialog", { name: "Buchung bearbeiten" });
  await expect(bookingDialog).toBeVisible();
  await bookingDialog.getByLabel("Beschreibung").fill(correctedDescription);
  await bookingDialog.getByLabel("Menge").fill("3");
  await bookingDialog.getByLabel("Datum").fill("2026-07-01");
  await bookingDialog.getByRole("button", { name: "Speichern" }).click();

  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(page.getByRole("heading", { name: "Ada Lovelace" })).toBeVisible();
  await expect(page.getByText("Buchung wurde gespeichert und protokolliert.")).toBeVisible();
  await expect(page.getByRole("cell", { name: correctedDescription }).first()).toBeVisible();
  await expect(page.getByRole("cell", { name: "7,50 €" })).toBeVisible();
  const bookingLayout = await bookings.evaluate((panel) => ({
    clientWidth: panel.clientWidth,
    scrollWidth: panel.scrollWidth,
  }));
  await openCampGroup(page, "participants");
  await page.locator("[data-person-navigation]").getByRole("link", { name: "Änderungsprotokoll" }).click();
  await expect(page.getByRole("heading", { name: "Änderungsprotokoll" })).toBeVisible();
  await expect(page.getByText("Cola · 2.00 x 2.50")).toBeVisible();
  await expect(page.getByText(`${correctedDescription} · 3.00 x 2.50`)).toBeVisible();
  const auditPanel = page.locator("section.panel").filter({
    has: page.getByRole("heading", { name: "Änderungsprotokoll" }),
  });
  const auditLayout = await auditPanel.evaluate((panel) => ({
    clientWidth: panel.clientWidth,
    scrollWidth: panel.scrollWidth,
  }));
  expect(bookingLayout.scrollWidth).toBeLessThanOrEqual(bookingLayout.clientWidth + 1);
  expect(auditLayout.scrollWidth).toBeLessThanOrEqual(auditLayout.clientWidth + 1);
  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("PWA PDF preview opens in a closable wrapper without leaving the app", { tag: "@cross-browser" }, async ({ page }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  await setupFirstAdmin(page);
  await createCamp(page, "PDF Vorschau");
  await createParticipant(page, "Ada", "Lovelace");

  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator(".participant-more-actions > summary").click();
  const previewLink = page.getByRole("link", { name: "Einzelabrechnung als PDF öffnen" });
  const participantUrl = page.url();
  const pdfResponsePromise = page.waitForResponse((response) => response.url().endsWith("/export/settlement.pdf"));
  await previewLink.click();

  const pdfResponse = await pdfResponsePromise;
  expect(pdfResponse.status()).toBe(200);
  expect(pdfResponse.headers()["content-type"]).toBe("application/pdf");
  expect(pdfResponse.headers()["content-disposition"]).toMatch(/^inline;/);
  expect(pdfResponse.headers()["x-frame-options"]).toBe("SAMEORIGIN");
  expect(pdfResponse.headers()["content-security-policy"]).toContain("frame-ancestors 'self'");
  const previewDialog = page.locator("#global-pdf-dialog");
  await expect(page.getByRole("dialog", { name: "PDF-Vorschau" })).toBeVisible();
  await expect(previewDialog).toBeVisible();
  await expect(previewDialog.getByRole("button", { name: "Schließen" })).toBeFocused();
  const downloadLink = previewDialog.getByRole("link", { name: "PDF speichern" });
  await expect(downloadLink).toHaveAttribute("href", /\/export\/settlement\.pdf$/);
  await expect(downloadLink).toHaveAttribute("download", "");
  const fallbackLink = previewDialog.locator("[data-pdf-open-external]");
  await expect(fallbackLink).toBeVisible();
  await expect(fallbackLink).toHaveAttribute("href", /\/export\/settlement\.pdf$/);
  await expect(fallbackLink).toHaveAttribute("target", "_blank");
  await expect(fallbackLink).toHaveAttribute("rel", "noopener");
  const dialogBounds = await previewDialog.boundingBox();
  expect(dialogBounds).not.toBeNull();
  expect(dialogBounds.x).toBeGreaterThanOrEqual(0);
  expect(dialogBounds.y).toBeGreaterThanOrEqual(0);
  expect(dialogBounds.x + dialogBounds.width).toBeLessThanOrEqual(391);
  expect(dialogBounds.y + dialogBounds.height).toBeLessThanOrEqual(845);
  await expect(previewDialog.locator("iframe")).toHaveAttribute("src", /\/export\/settlement\.pdf$/);
  await expect(page).toHaveURL(participantUrl);
  expect(browserErrors).toEqual([]);

  for (const colorScheme of ["light", "dark"]) {
    await page.emulateMedia({ colorScheme });
    await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
    await expect(previewDialog.locator("iframe")).toHaveCSS("background-color", "rgb(255, 255, 255)");
  }
  const [download] = await Promise.all([page.waitForEvent("download"), downloadLink.click()]);
  expect(download.suggestedFilename()).toMatch(/\.pdf$/);
  const bytes = await require("node:fs/promises").readFile(await download.path());
  expect(bytes.subarray(0, 5).toString()).toBe("%PDF-");
  expect(bytes.subarray(-16).toString()).toContain("%%EOF");
  await expect(previewDialog).toBeVisible();
  await expect(page).toHaveURL(participantUrl);

  for (const [viewport, safeInsets] of [
    [{ width: 390, height: 560 }, { top: "24px", right: "20px", bottom: "34px", left: "20px" }],
    [{ width: 844, height: 390 }, { top: "12px", right: "34px", bottom: "12px", left: "34px" }],
  ]) {
    await page.setViewportSize(viewport);
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    await previewDialog.evaluate((dialog, insets) => {
      for (const [side, value] of Object.entries(insets)) {
        dialog.style.setProperty(`--pdf-preview-safe-${side}`, value);
      }
    }, safeInsets);
    const viewportLayout = await page.evaluate(() => {
      const dialog = document.querySelector("#global-pdf-dialog");
      const frame = dialog.querySelector("iframe");
      const close = dialog.querySelector('form[method="dialog"] button');
      const bounds = (element) => {
        const rect = element.getBoundingClientRect();
        return { x: rect.x, y: rect.y, right: rect.right, bottom: rect.bottom, height: rect.height };
      };
      return {
        viewport: { width: innerWidth, height: innerHeight },
        dialog: bounds(dialog),
        frame: bounds(frame),
        close: bounds(close),
        documentWidth: document.documentElement.scrollWidth,
      };
    });
    expect(viewportLayout.documentWidth).toBeLessThanOrEqual(viewport.width + 1);
    expect(viewportLayout.dialog.x).toBeGreaterThanOrEqual(Number.parseFloat(safeInsets.left));
    expect(viewportLayout.dialog.y).toBeGreaterThanOrEqual(Number.parseFloat(safeInsets.top));
    expect(viewportLayout.dialog.right).toBeLessThanOrEqual(viewport.width - Number.parseFloat(safeInsets.right) + 1);
    expect(viewportLayout.dialog.bottom).toBeLessThanOrEqual(viewport.height - Number.parseFloat(safeInsets.bottom) + 1);
    expect(viewportLayout.frame.height).toBeGreaterThan(120);
    expect(viewportLayout.close.height).toBeGreaterThanOrEqual(44);
    await expect(previewDialog.getByRole("button", { name: "Schließen" })).toBeVisible();
    await expect(fallbackLink).toBeVisible();
    await previewDialog.evaluate((dialog) => {
      for (const side of ["top", "right", "bottom", "left"]) {
        dialog.style.removeProperty(`--pdf-preview-safe-${side}`);
      }
    });
  }

  await previewDialog.getByRole("button", { name: "Schließen" }).click();
  await expect(previewDialog).toBeHidden();
  await expect(previewLink).toBeFocused();
  await expect(previewDialog.locator("iframe")).toHaveAttribute("src", "about:blank");
  await expect(page.locator("#global-receipt-dialog")).toBeHidden();
  expect(browserErrors).toEqual([]);
  expect(
    failedRequests.filter(
      (failure) =>
        !failure.includes("/export/settlement.pdf") ||
        (!failure.includes("ERR_ABORTED") && !failure.includes("Frame load interrupted")),
    ),
    "Nur das absichtliche Abbrechen der entfernten PDF-Vorschau ist zulässig",
  ).toEqual([]);
});

test("expense image receipts open in an accessible internal preview", { tag: "@cross-browser" }, async ({ page }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  await setupFirstAdmin(page);
  await createCamp(page, "Bildbeleg Vorschau");
  const campUrl = page.url();
  await createParticipant(page, "Ada", "Lovelace");

  // Firefox can show the heading before the participant stylesheet finishes loading.
  await page.waitForLoadState("load");
  const participantLayout = page.locator('link[rel="stylesheet"][href$="/participant-layout.css"]');
  expect(await participantLayout.evaluate(link => link.sheet?.cssRules.length ?? 0)).toBeGreaterThan(0);
  await page.goto(campUrl);
  await openCampExpenses(page);
  const createExpense = page.getByRole("link", { name: "Auslage erfassen" });
  const formUrl = await createExpense.evaluate(link => link.href);
  const formResponse = page.waitForResponse(response =>
    response.url() === formUrl && response.request().method() === "GET"
  );
  await createExpense.click();
  const expenseDialog = page.getByRole("dialog", { name: "Auslage erfassen" });
  await expect(expenseDialog).toBeVisible();
  // The dialog shell opens before the form arrives. Escape cancels any pending load.
  const response = await formResponse;
  expect(response.status()).toBe(200);
  expect(await response.finished()).toBeNull();
  await expect(expenseDialog.getByLabel("Teilnehmer")).toBeEnabled();
  await page.keyboard.press("Escape");
  await expect(expenseDialog).toBeHidden();
  await expect(createExpense).toBeFocused();
  await expect(page).toHaveURL(/\/camps\/\d+\/expenses\/$/);
  await createExpense.click();
  await expenseDialog.getByLabel("Teilnehmer").selectOption({ label: "Ada Lovelace" });
  await expenseDialog.getByLabel("Kategorie").selectOption({ label: "Verbrauchsmaterial" });
  await expenseDialog.getByLabel("Beschreibung").fill("Küche PNG");
  await expenseDialog.getByLabel("Betrag").fill("12.50");
  await expenseDialog.getByLabel("Rechnungsbeleg").setInputFiles({
    name: "kueche.png",
    mimeType: "image/png",
    buffer: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=", "base64"),
  });
  await expenseDialog.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Auslage wurde gespeichert.")).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  const previewLink = page.locator('a[data-receipt-preview="image"]');
  await expect(previewLink).toHaveAttribute("data-receipt-alt", "Küche PNG");
  const pageUrl = page.url();
  await previewLink.click();

  const dialog = page.getByRole("dialog", { name: "Belegvorschau" });
  await expect(dialog).toBeVisible();
  await expect(dialog.locator("img")).toHaveAttribute("alt", "Küche PNG");
  await expect(dialog.locator("img")).toBeVisible();
  await expect(page).toHaveURL(pageUrl);
  const bounds = await dialog.boundingBox();
  expect(bounds).not.toBeNull();
  expect(bounds.x).toBeGreaterThanOrEqual(0);
  expect(bounds.y).toBeGreaterThanOrEqual(0);
  expect(bounds.x + bounds.width).toBeLessThanOrEqual(391);
  expect(bounds.y + bounds.height).toBeLessThanOrEqual(845);
  const imageLayout = await dialog.evaluate((element) => {
    const image = element.querySelector("img");
    return {
      dialogClientWidth: element.clientWidth,
      dialogScrollWidth: element.scrollWidth,
      imageRight: image.getBoundingClientRect().right,
      contentRight: element.getBoundingClientRect().right,
    };
  });
  expect(imageLayout.dialogScrollWidth).toBeLessThanOrEqual(imageLayout.dialogClientWidth + 1);
  expect(imageLayout.imageRight).toBeLessThanOrEqual(imageLayout.contentRight + 1);

  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(previewLink).toBeFocused();

  await previewLink.click();
  await expect(dialog).toBeVisible();
  const reopened = await dialog.boundingBox();
  await page.mouse.click(2, reopened.y + reopened.height / 2);
  await expect(dialog).toBeHidden();
  await expect(previewLink).toBeFocused();

  const modifiedClick = await previewLink.evaluate((link) => {
    const event = new MouseEvent("click", { bubbles: true, cancelable: true, button: 1 });
    link.dispatchEvent(event);
    return { defaultPrevented: event.defaultPrevented, href: link.href, target: link.target };
  });
  expect(modifiedClick.defaultPrevented).toBe(false);
  expect(modifiedClick.target).toBe("_blank");
  expect(modifiedClick.href).toMatch(/\/expenses\/\d+\/receipt\/$/);
  await expect(dialog).toBeHidden();
  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("expense PDF receipts allow only same-origin internal preview framing", { tag: "@cross-browser" }, async ({ page }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  await setupFirstAdmin(page);
  await createCamp(page, "PDF-Beleg Vorschau");
  const campUrl = page.url();
  await createParticipant(page, "Ada", "Lovelace");

  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  await page.goto(campUrl);
  await openCampExpenses(page);
  await page.getByRole("link", { name: "Auslage erfassen" }).click();
  const expenseDialog = page.getByRole("dialog", { name: "Auslage erfassen" });
  await expenseDialog.getByLabel("Teilnehmer").selectOption({ label: "Ada Lovelace" });
  await expenseDialog.getByLabel("Kategorie").selectOption({ label: "Verbrauchsmaterial" });
  await expenseDialog.getByLabel("Beschreibung").fill("Küche PDF");
  await expenseDialog.getByLabel("Betrag").fill("12.50");
  await expenseDialog.getByLabel("Rechnungsbeleg").setInputFiles({
    name: "kueche.pdf",
    mimeType: "application/pdf",
    buffer: syntheticPdfBuffer(),
  });
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  await expenseDialog.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Auslage wurde gespeichert.")).toBeVisible();

  const previewLink = page.locator('a[data-pdf-preview="true"]').filter({ hasText: "Beleg ansehen" });
  const pdfResponsePromise = page.waitForResponse((response) => /\/expenses\/\d+\/receipt\/$/.test(response.url()));
  await previewLink.click();

  const pdfResponse = await pdfResponsePromise;
  expect(pdfResponse.headers()["x-frame-options"]).toBe("SAMEORIGIN");
  expect(pdfResponse.headers()["content-security-policy"]).toBe("default-src 'none'; frame-ancestors 'self'");
  const previewDialog = page.getByRole("dialog", { name: "PDF-Vorschau" });
  await expect(previewDialog).toBeVisible();
  await expect(previewDialog.locator("iframe")).toHaveAttribute("src", /\/expenses\/\d+\/receipt\/$/);

  await previewDialog.getByRole("button", { name: "Schließen" }).click();
  await expect(previewDialog).toBeHidden();
  await expect(previewLink).toBeFocused();
  expect(browserErrors).toEqual([]);
  expect(
    failedRequests.filter(
      (failure) =>
        !failure.includes("/expenses/") ||
        (!failure.includes("ERR_ABORTED") && !failure.includes("Frame load interrupted")),
    ),
  ).toEqual([]);
});

test("Admin archives a participant and creates a versioned settlement run", async ({ page }) => {
  await setupFirstAdmin(page);
  const campName = await createCamp(page, "Abrechnungslager");
  await createParticipant(page, "Ada", "Lovelace");

  await page.getByRole("link", { name: "Teilnehmer bearbeiten" }).click();
  const adminArrival = dateInputValue(addDays(new Date(), 2));
  const adminDeparture = dateInputValue(addDays(new Date(), 4));
  await page.getByLabel("Vorname").fill("Augusta Ada");
  await page.getByLabel("Anreise").fill(adminArrival);
  await page.getByLabel("Abreise").fill(adminDeparture);
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: "Augusta Ada Lovelace" })).toBeVisible();
  await page.getByRole("link", { name: "Teilnehmer bearbeiten" }).click();
  await expect(page.getByLabel("Anreise")).toHaveValue(adminArrival);
  await expect(page.getByLabel("Abreise")).toHaveValue(adminDeparture);
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: "Augusta Ada Lovelace" })).toBeVisible();

  await page.locator(".participant-more-actions > summary").click();
  await page.getByRole("button", { name: "Teilnehmer archivieren" }).click();
  await page.getByRole("dialog", { name: "Teilnehmer archivieren?" }).getByRole("button", { name: "Teilnehmer archivieren" }).click();
  await expect(page.getByRole("heading", { name: "Teilnehmerverwaltung" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Archiviert \(1\)/ })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("table").getByRole("link", { name: "Augusta Ada Lovelace" })).toBeVisible();
  await page.getByRole("button", { name: "Wiederherstellen" }).click();
  await expect(page.getByRole("heading", { name: "Augusta Ada Lovelace" })).toBeVisible();

  await page.goto("/camps/");
  await page.getByRole("link", { name: campName }).click();
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Abrechnungsläufe & Kostenstellen", exact: true }).click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Abrechnungslauf erstellen" }).click();
  await expect(page.getByRole("heading", { name: /Abrechnung .* V1/ })).toBeVisible();
  await expect(page.getByRole("link", { name: "CSV herunterladen" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Excel herunterladen" })).toBeVisible();
});

test("Admin can open and close price rule dialogs natively", async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page);

  await openCampNavigation(page);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Preise verwalten" }).first().click();

  // Open dialog
  await page.getByRole("button", { name: "Einzelpreis anlegen" }).click();
  await expect(page.locator("dialog#price-rule-dialog")).toBeVisible();
  await expect(page.locator("#dialog-title")).toHaveText("Preisregel anlegen");

  // Close dialog via native form button
  await page.getByRole("button", { name: "Schließen" }).click();
  await expect(page.locator("dialog#price-rule-dialog")).toBeHidden();

  // Open another dialog to ensure it resets/works again
  await page.getByRole("button", { name: "Getränk anlegen" }).click();
  await expect(page.locator("dialog#price-rule-dialog")).toBeVisible();
  await expect(page.locator("#dialog-title")).toHaveText("Getränk anlegen");

  // Close dialog via Escape key (native behavior)
  await page.keyboard.press("Escape");
  await expect(page.locator("dialog#price-rule-dialog")).toBeHidden();
});

async function openSeededKioskScenario(
  page, testInfo, name, accessPin,
  { firstName = "Marie", lastName = "Curie", preCamp = false, partnerBreakfast = false } = {},
) {
  const campName = `${name} ${Date.now()}`;
  const participantPin = "123456";
  // The tests enter through the real kiosk. Admin setup and price editing are covered separately.
  runDjangoShell(testInfo.workerIndex, `
import os
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.utils import timezone
from billing.forms import MealStandardPricesForm
from billing.models import Camp, CampKioskAccess, Charge, MealSignup, Participant, ParticipantBookingLink, ParticipantPin, PriceRule

users = get_user_model().objects
if not users.filter(username="admin").exists():
    users.create_superuser("admin", "admin@example.test", "strong-test-pass-123")

today = timezone.localdate()
pre_camp = os.environ["E2E_PRE_CAMP"] == "1"
camp = Camp.objects.create(name=os.environ["E2E_CAMP_NAME"], year=today.year,
                           starts_on=today + timedelta(days=int(pre_camp)), ends_on=today + timedelta(days=4),
                           allow_breakfast_prebooking_before_camp=pre_camp, is_active=True)
access = CampKioskAccess(camp=camp)
access.set_pin(os.environ["E2E_CAMP_PIN"])
access.save()
participant = Participant.objects.create(
    camp=camp, first_name=os.environ["E2E_FIRST_NAME"], last_name=os.environ["E2E_LAST_NAME"]
)
pin, _ = ParticipantPin.objects.get_or_create(participant=participant)
pin.set_pin(os.environ["E2E_PARTICIPANT_PIN"])
pin.save()
PriceRule.objects.create(camp=camp, kind=PriceRule.Kind.DRINK, name="Apfelsaft", unit_price="1.50")
prices = MealStandardPricesForm({"breakfast_adult_price": "5.00", "dinner_adult_price": "7.00"}, camp=camp)
if not prices.is_valid():
    raise ValueError(prices.errors.as_text())
prices.save()
if os.environ["E2E_PARTNER_BREAKFAST"] == "1":
    partner = Participant.objects.create(camp=camp, first_name="Grace", last_name="Hopper")
    ParticipantBookingLink.objects.create(inviter=participant, invitee=partner,
                                          status=ParticipantBookingLink.Status.ACCEPTED)
    meal_date = today + timedelta(days=2)
    charge = Charge.objects.create(participant=partner, kind=Charge.Kind.FOOD,
                                   description="Frühstück", quantity=1, unit_price="5.00",
                                   occurred_on=meal_date, kiosk_booked_by=partner)
    MealSignup.objects.create(participant=partner, meal_date=meal_date, meal=MealSignup.Meal.BREAKFAST,
                              variant=MealSignup.Variant.NORMAL, charge=charge)
`, {
    E2E_CAMP_NAME: campName,
    E2E_CAMP_PIN: accessPin,
    E2E_PARTICIPANT_PIN: participantPin,
    E2E_FIRST_NAME: firstName,
    E2E_LAST_NAME: lastName,
    E2E_PRE_CAMP: preCamp ? "1" : "0",
    E2E_PARTNER_BREAKFAST: partnerBreakfast ? "1" : "0",
  });

  await openKiosk(page, "/kiosk/login/", accessPin);
  await page.getByLabel("Teilnehmer").selectOption({ label: `${firstName} ${lastName}` });
  await page.getByLabel("PIN:", { exact: true }).fill(participantPin);
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/kiosk\/$/);
  return campName;
}

async function setupKioskScenario(page, name = "Sommerlager Kiosk") {
  await setupFirstAdmin(page);
  const campName = await createCamp(page, name, 0, 4);
  await createParticipant(page, "Marie", "Curie", "", "123456");

  await page.getByRole("link", { name: "Fliegerlager-Abrechnung" }).click();
  await page.getByRole("link", { name: campName, exact: true }).click();
  await openCampNavigation(page);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Preise verwalten" }).first().click();
  await page.getByRole("button", { name: "Getränk anlegen" }).click();
  await page.locator("#price-rule-dialog").getByLabel("Name").fill("Apfelsaft");
  await page.locator("#price-rule-dialog").getByLabel("Einzelpreis").fill("1.50");
  await page.locator("#price-rule-dialog").getByRole("button", { name: "Speichern" }).click();
  await page.locator('input[name="meal-breakfast_adult_price"]').fill("5.00");
  await page.locator('input[name="meal-dinner_adult_price"]').fill("7.00");
  await page.getByRole("button", { name: "Standardpreise speichern" }).click();
  await logout(page);
  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Marie Curie" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/kiosk\/$/);
  return campName;
}

test("Kiosk shift selectors provide native mobile touch targets without JavaScript", async ({ browser, page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "Kiosk Dienstwahl Touch", 0, 4);
  const campId = new URL(page.url()).pathname.match(/\/camps\/(\d+)\//)[1];
  await createParticipant(page, "Marie", "Curie", "", "123456");
  const shiftDate = addDays(new Date(), 1);
  await page.goto(`/camps/${campId}/shifts/new/`);
  await page.getByLabel("Name des Dienstes").fill("Küchendienst Touch");
  await page.getByLabel("Datum").fill(dateInputValue(shiftDate));
  await page.getByLabel("Benötigte Helfer").fill("1");
  await page.getByRole("button", { name: "Speichern" }).click();
  await logout(page);
  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Marie Curie" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/kiosk\/$/);
  await page.goto("/kiosk/shifts/");

  const selector = page.locator(".shift-selection").filter({ hasText: "Auswählen" }).first();
  const checkbox = selector.locator('input[type="checkbox"]');
  for (const viewport of [
    { width: 390, height: 844, requiresTouchTarget: true },
    { width: 844, height: 390, requiresTouchTarget: true },
    { width: 1280, height: 800, requiresTouchTarget: false },
  ]) {
    await page.setViewportSize(viewport);
    const metrics = await selector.evaluate((element) => {
      const label = element.getBoundingClientRect();
      const input = element.querySelector('input[type="checkbox"]').getBoundingClientRect();
      const card = element.closest(".shift-card").getBoundingClientRect();
      return {
        display: window.getComputedStyle(element).display,
        label: { width: label.width, height: label.height, left: label.left, right: label.right },
        input: { width: input.width, height: input.height },
        staysInCard: label.left >= card.left - 1 && label.right <= card.right + 1,
      };
    });

    expect(["flex", "inline-flex"], `${viewport.width}px selector display`).toContain(metrics.display);
    expect(metrics.staysInCard, `${viewport.width}px selector containment`).toBe(true);
    if (viewport.requiresTouchTarget) {
      expect(metrics.label.width, `${viewport.width}px label width`).toBeGreaterThanOrEqual(44);
      expect(metrics.label.height, `${viewport.width}px label height`).toBeGreaterThanOrEqual(44);
      expect(metrics.input.width, `${viewport.width}px checkbox width`).toBeGreaterThanOrEqual(44);
      expect(metrics.input.height, `${viewport.width}px checkbox height`).toBeGreaterThanOrEqual(44);
    } else {
      expect(metrics.input.width, "Desktop checkbox remains compact").toBeLessThan(44);
      expect(metrics.input.height, "Desktop checkbox remains compact").toBeLessThan(44);
    }
  }

  await checkbox.focus();
  await expect(checkbox).toBeFocused();
  await page.keyboard.press("Space");
  await expect(checkbox).toBeChecked();

  const noJavaScriptContext = await browser.newContext({
    javaScriptEnabled: false,
    viewport: { width: 390, height: 844 },
  });
  try {
    await noJavaScriptContext.addCookies(await page.context().cookies());
    const noJavaScriptPage = await noJavaScriptContext.newPage();
    await noJavaScriptPage.goto(`${new URL(page.url()).origin}/kiosk/shifts/`);
    const noJavaScriptSelector = noJavaScriptPage.locator(".shift-selection").first();
    const noJavaScriptCheckbox = noJavaScriptSelector.locator('input[type="checkbox"]');
    const noJavaScriptSize = await noJavaScriptSelector.evaluate((element) => {
      const label = element.getBoundingClientRect();
      const input = element.querySelector('input[type="checkbox"]').getBoundingClientRect();
      return { labelHeight: label.height, inputWidth: input.width, inputHeight: input.height };
    });
    expect(noJavaScriptSize.labelHeight).toBeGreaterThanOrEqual(44);
    expect(noJavaScriptSize.inputWidth).toBeGreaterThanOrEqual(44);
    expect(noJavaScriptSize.inputHeight).toBeGreaterThanOrEqual(44);
    await noJavaScriptCheckbox.focus();
    await expect(noJavaScriptCheckbox).toBeFocused();
    await noJavaScriptPage.keyboard.press("Space");
    await expect(noJavaScriptCheckbox).toBeChecked();
  } finally {
    await noJavaScriptContext.close();
  }
});

test("Shift template time fields remain stacked on mobile", async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "Dienstvorlagen Touch", 0, 4);
  const campId = new URL(page.url()).pathname.match(/\/camps\/(\d+)\//)[1];
  await page.goto(`/camps/${campId}/shift-templates/`);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ colorScheme: "dark" });
  await page.getByRole("button", { name: "Vorlage anlegen" }).click();
  const dialog = page.locator("dialog#template-dialog");
  await expect(dialog).toBeVisible();

  for (const field of ["Startzeit", "Endzeit"]) {
    const label = dialog.getByLabel(field).locator("..", { has: page.locator("input") });
    const layout = await label.evaluate((element) => {
      const labelRect = element.getBoundingClientRect();
      const inputRect = element.querySelector("input").getBoundingClientRect();
      return {
        labelTop: labelRect.top,
        inputTop: inputRect.top,
        labelWidth: labelRect.width,
        inputWidth: inputRect.width,
      };
    });
    expect(layout.inputTop, `${field} input must follow its label`).toBeGreaterThan(layout.labelTop + 12);
    expect(layout.inputWidth, `${field} input must fit its cell`).toBeGreaterThan(0);
    expect(layout.labelWidth, `${field} label must fit its cell`).toBeGreaterThan(0);
  }

  await page.setViewportSize({ width: 844, height: 390 });
  await page.emulateMedia({ colorScheme: "light" });
  // WebKit can expose the new width before firing visualViewport.resize.
  // Check the first rendered layout after rotation, including the close target.
  const rotated = await dialog.evaluate(node => new Promise(resolve => requestAnimationFrame(() => {
    const { left, top, right, bottom } = node.getBoundingClientRect();
    const close = node.querySelector(".dialog-close");
    const box = close.getBoundingClientRect();
    const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
    resolve({
      left, top, right, bottom,
      closeSize: [box.width, box.height],
      inside: box.left >= left && box.right <= right && box.top >= top && box.bottom <= bottom,
      reachable: close.contains(hit),
    });
  })));
  expect(Math.abs((rotated.left + rotated.right) / 2 - 422)).toBeLessThanOrEqual(1);
  expect(Math.abs((rotated.top + rotated.bottom) / 2 - 195)).toBeLessThanOrEqual(1);
  expect(rotated.left).toBeGreaterThanOrEqual(0);
  expect(rotated.top).toBeGreaterThanOrEqual(0);
  expect(rotated.right).toBeLessThanOrEqual(844);
  expect(rotated.bottom).toBeLessThanOrEqual(390);
  expect(rotated.closeSize).toEqual([44, 44]);
  expect(rotated.inside).toBe(true);
  expect(rotated.reachable).toBe(true);
  await assertNoUnexpectedOverflow(page);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
});

function expectMinimumTouchSize(box, description) {
  expect(box, description).not.toBeNull();
  // Firefox can report a 44px border box as 43.99997px.
  expect(Math.round(box.width * 100) / 100, `${description} width`).toBeGreaterThanOrEqual(44);
  expect(Math.round(box.height * 100) / 100, `${description} height`).toBeGreaterThanOrEqual(44);
}

test("Kiosk help controls retain touch size and open their real dialog", async ({ page }) => {
  await setupKioskScenario(page, "Kiosk Hilfe Touch");
  const helpButton = page.getByRole("button", { name: "Buchungshilfe", exact: true });
  const dialog = page.getByRole("dialog", { name: "Getränk buchen", exact: true });
  const closeButton = dialog.getByRole("button", { name: "Schließen", exact: true });

  for (const viewport of [
    { width: 390, height: 844 },
    { width: 844, height: 390 },
  ]) {
    await page.setViewportSize(viewport);
    await page.emulateMedia({ colorScheme: viewport.width === 390 ? "dark" : "light" });
    await expect(helpButton).toBeVisible();
    await expectButtonHitTestable(helpButton);
    expectMinimumTouchSize(await helpButton.boundingBox(), `${viewport.width}px help button`);
    await helpButton.focus();
    await expect(helpButton).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(dialog).toBeVisible();
    await expect(dialog).toContainText("Letzte Schnellbuchungen");
    await waitForKioskDialogReady(page, dialog, "kiosk-help-dialog", closeButton);

    if (viewport.width === 390) {
      await closeButton.click();
    } else {
      await page.keyboard.press("Escape");
    }
    await expect(dialog).toBeHidden();
    await expect(helpButton).toBeFocused();
    await assertNoUnexpectedOverflow(page);
  }
});

async function expectOnlyModal(page, dialogId) {
  await expect.poll(() => page.locator("dialog:modal").evaluateAll((dialogs) => dialogs.map((dialog) => dialog.id))).toEqual([dialogId]);
}

async function expectButtonHitTestable(button) {
  await button.scrollIntoViewIfNeeded();
  await expect.poll(() => button.evaluate((element) => {
    const rect = element.getBoundingClientRect();
    const hitTarget = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
    return hitTarget === element || element.contains(hitTarget);
  })).toBe(true);
}

async function waitForKioskDialogReady(page, dialog, dialogId, actionableControl) {
  await expectOnlyModal(page, dialogId);
  // kioskDialogs first waits for the previous native modal to tear down and
  // then moves focus into the replacement on the following animation frame.
  await dialog.evaluate((element) => new Promise((resolve) => {
    window.requestAnimationFrame(() => window.requestAnimationFrame(resolve));
  }));
  await expect.poll(() => dialog.evaluate((element) => ({
    isModal: element.matches(":modal"),
    containsFocus: element.contains(document.activeElement),
  }))).toEqual({ isModal: true, containsFocus: true });
  if (actionableControl) {
    await expectButtonHitTestable(actionableControl);
  }
}

async function submitKioskDialogAndExpectRedirect(page, dialog, dialogId, button, action, location) {
  await waitForKioskDialogReady(page, dialog, dialogId);
  const responsePromise = page.waitForResponse((response) => {
    const request = response.request();
    return (
      request.method() === "POST" &&
      new URL(response.url()).pathname === "/kiosk/" &&
      request.postData()?.includes(`action=${action}`)
    );
  });
  await expectButtonHitTestable(button);
  const [response] = await Promise.all([responsePromise, button.click()]);
  expect(response.status()).toBe(302);
  expect(response.headers().location).toBe(location);
}

async function createKioskFamilyMember(page, firstName = "Irène", lastName = "Curie") {
  const openKioskMenu = page
    .getByRole("button", { name: /Weitere Bereiche öffnen/ })
    .or(page.locator(".kiosk-mobile-bottom-nav").getByRole("link", { name: "Mehr" }));
  await expectButtonHitTestable(openKioskMenu);
  await openKioskMenu.click();

  const kioskMenu = page.locator("dialog#kiosk-menu-dialog");
  await waitForKioskDialogReady(page, kioskMenu, "kiosk-menu-dialog");
  const familyMenuButton = kioskMenu.getByRole("button", { name: /Familie/ });
  await expectButtonHitTestable(familyMenuButton);
  await familyMenuButton.click();

  const familyManagementDialog = page.locator("dialog#family-management-dialog");
  await waitForKioskDialogReady(page, familyManagementDialog, "family-management-dialog");
  const openFamilyDialogButton = familyManagementDialog.getByRole("button", { name: "Anlegen" });
  await expectButtonHitTestable(openFamilyDialogButton);
  await openFamilyDialogButton.click();

  const familyDialog = page.locator("dialog#family-dialog");
  await waitForKioskDialogReady(page, familyDialog, "family-dialog");
  await familyDialog.getByLabel("Vorname").fill(firstName);
  await familyDialog.getByLabel("Nachname").fill(lastName);
  await familyDialog.getByLabel("Rolle").selectOption({ label: "Kind" });

  await submitKioskDialogAndExpectRedirect(
    page,
    familyDialog,
    "family-dialog",
    familyDialog.getByRole("button", { name: "Speichern" }),
    "family_member_create",
    "/kiosk/",
  );
  await expect(page.getByText("Familienmitglied wurde angelegt.")).toBeVisible();
  await expect(page.locator(".message.donation-confirmed")).toHaveCount(0);
}

test("Kiosk login and basic booking", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await openSeededKioskScenario(page, testInfo, "Kiosk Login Grundbuchung", "786411");

  // Now in Kiosk Home
  await expect(page).toHaveURL(/.*\/kiosk\//);
  const sessionCookie = (await page.context().cookies()).find((cookie) => cookie.name === "sessionid");
  expect(sessionCookie).toBeDefined();
  expect(sessionCookie.expires).toBeGreaterThan(Date.now() / 1000);

  // Check-in can be entered from the kiosk.
  const checkinArrival = dateInputValue(addDays(new Date(), 2));
  const checkinDeparture = dateInputValue(addDays(new Date(), 4));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Eintragen" }).click();
  const checkinDialog = page.locator("dialog#checkin-dialog");
  await expect(checkinDialog).toBeVisible();
  // The heading stays fixed. The form is the sole scroll region, with none nested inside it.
  const checkinBody = checkinDialog.locator(":scope > .dialog-body");
  await expect(checkinDialog).toHaveCSS("overflow-y", "hidden");
  await expect(checkinBody).toHaveCSS("overflow-y", "auto");
  const verticalScrollContainers = await checkinDialog.evaluate((dialog) =>
    [...dialog.querySelectorAll("*")]
      .filter((element) => ["auto", "scroll"].includes(getComputedStyle(element).overflowY))
      .map((element) => element.className),
  );
  expect(verticalScrollContainers).toEqual(["dialog-body form-grid"]);
  const closeCheckin = checkinDialog.getByRole("button", { name: "Schließen", exact: true });
  const closePosition = await closeCheckin.boundingBox();
  await checkinBody.evaluate(body => { body.scrollTop = body.scrollHeight; });
  expect(await checkinBody.evaluate(body => body.scrollTop)).toBeGreaterThan(0);
  expect(await checkinDialog.evaluate(dialog => dialog.scrollTop)).toBe(0);
  await expect(closeCheckin).toBeInViewport({ ratio: 1 });
  expect(await closeCheckin.boundingBox()).toEqual(closePosition);
  const departureInput = checkinDialog.getByLabel("Abreise").first();
  const newlyIncludedAttendance = checkinDialog.getByLabel(
    `Marie Curie am ${germanDate(addDays(new Date(), 2))} anwesend`,
  );
  await expect(newlyIncludedAttendance).toBeDisabled();
  const stroke = () => newlyIncludedAttendance.evaluate(field => getComputedStyle(field, "::before").borderStyle);
  expect(await stroke()).toBe("dashed");
  await departureInput.fill(dateInputValue(addDays(new Date(), 5)));
  await checkinDialog.getByLabel("Anreise").fill(checkinArrival);
  await departureInput.fill(checkinDeparture);
  await expect(newlyIncludedAttendance).toBeEnabled();
  await expect(newlyIncludedAttendance).toBeChecked();
  expect(await stroke()).toBe("solid");
  await checkinDialog.getByRole("button", { name: "Check-in speichern" }).click();
  await expect(page.getByText("Check-in-Daten wurden gespeichert.")).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.getByRole("button", { name: "Eintragen" }).click();
  await expect(page.locator("dialog#checkin-dialog").getByLabel("Anreise")).toHaveValue(checkinArrival);
  await expect(page.locator("dialog#checkin-dialog").getByLabel("Abreise")).toHaveValue(checkinDeparture);
  await page.keyboard.press("Escape");
  await expectModalDialogIds(page, []);

  // Breakfast is a same-day quick booking and skips the meal calendar.
  await page.locator("[data-food-button]").first().click();
  await expect(page.locator("dialog#food-dialog")).toBeVisible();
  await expect(page.locator("#food-step-date")).toHaveCount(0);
  await expect(page.locator("dialog#food-dialog").getByText("Wer soll eingebucht werden?")).toBeVisible();
  await page.locator("dialog#food-dialog").getByRole("button", { name: "Jetzt buchen" }).click();
  await expect(page.getByText(/Standard Frühstück.*gebucht\./)).toBeVisible();

});

// Bound the admin setup and kiosk login separately so they cannot consume the booking check's timeout.
const quickBookingTest = test.extend({
  kioskPage: [async ({ page }, use) => {
    await setupKioskScenario(page, "Kiosk Schnellbuchung");
    await use(page);
  }, { timeout: 30_000 }],
});

quickBookingTest("Kiosk quick booking validates targets and supports cancellation", async ({ kioskPage: page }) => {
  // Register before the redirected page's resize handlers. The new layout can be
  // visible to other code before the visual viewport listener has run.
  await page.addInitScript(() => {
    window.quickLayouts = {};
    const measure = () => {
      const dialog = document.querySelector("#quick-dialog:modal");
      if (!dialog || window.quickLayouts[innerWidth]) return;
      const { left, top, right, bottom } = dialog.getBoundingClientRect();
      const close = dialog.querySelector(".dialog-close");
      const box = close.getBoundingClientRect();
      window.quickLayouts[innerWidth] = {
        inside: left >= 0 && top >= 0 && right <= innerWidth && bottom <= innerHeight,
        centered: Math.abs(left + right - innerWidth) <= 1 && Math.abs(top + bottom - innerHeight) <= 1,
        reachable: close.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2)),
      };
    };
    window.addEventListener("resize", measure);
    window.visualViewport.addEventListener("resize", measure);
  });
  await createKioskFamilyMember(page);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ colorScheme: "dark" });
  await page.getByRole("button", { name: "Apfelsaft" }).click();
  const quickDialog = page.locator("dialog#quick-dialog");
  await expect(quickDialog).toBeVisible();
  const quickTargets = quickDialog.locator('[data-quick-target-scope="drink"]');
  const targetLayout = await quickTargets.first().locator("..").evaluate((label) => {
    const labelRect = label.getBoundingClientRect();
    const inputRect = label.querySelector('input[type="checkbox"]').getBoundingClientRect();
    return {
      labelWidth: labelRect.width,
      labelHeight: labelRect.height,
      inputWidth: inputRect.width,
      inputHeight: inputRect.height,
    };
  });
  expect(targetLayout.labelWidth).toBeGreaterThanOrEqual(44);
  expect(targetLayout.labelHeight).toBeGreaterThanOrEqual(44);
  expect(targetLayout.inputWidth).toBeGreaterThanOrEqual(44);
  expect(targetLayout.inputHeight).toBeGreaterThanOrEqual(44);
  const mark = await quickTargets.first().evaluate(input => {
    const face = getComputedStyle(input, "::before");
    return [face.width, face.height, getComputedStyle(input, "::after").content];
  });
  expect(mark).toEqual(["18px", "18px", '""']);
  for (const [width, height] of [[844, 390], [390, 844]]) {
    await page.setViewportSize({ width, height });
    await assertNoUnexpectedOverflow(page);
    const first = await page.evaluate(w => new Promise(resolve => {
      requestAnimationFrame(() => resolve(window.quickLayouts[w]));
    }), width);
    expect(first).toEqual({ inside: true, centered: true, reachable: true });
  }
  await quickTargets.first().uncheck();
  await quickDialog.getByRole("button", { name: "1x" }).click();
  await expect(quickDialog).toBeVisible();
  await expect(quickDialog.getByRole("alert")).toHaveText("Bitte mindestens eine Person auswählen.");
  await quickTargets.first().check();
  await quickTargets.nth(1).check();
  await quickDialog.getByRole("button", { name: "1x" }).click();
  const quickConfirmationDialog = page.locator("dialog#quick-confirmation-dialog");
  await expect(quickConfirmationDialog).toBeVisible();
  await expect(quickConfirmationDialog).toContainText("Marie Curie");
  await expect(quickConfirmationDialog).toContainText("Irène Curie");
  await expect(quickConfirmationDialog).toContainText("3,00 €");
  await assertNoUnexpectedOverflow(page);
  await page.route("**/kiosk/", async (route) => {
    if (route.request().method() === "POST") {
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
    await route.continue();
  });
  const confirmationPostRequests = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && new URL(request.url()).pathname === "/kiosk/") {
      confirmationPostRequests.push(request);
    }
  });
  const confirmationButton = quickConfirmationDialog.getByRole("button", { name: "Jetzt kostenpflichtig buchen" });
  const confirmationBusyState = await confirmationButton.evaluate((button) => {
    button.click();
    button.click();
    return {
      disabled: button.disabled,
      ariaBusy: document.getElementById("quick-confirmation-form")?.getAttribute("aria-busy"),
      statusHidden: document.getElementById("quick-submit-status-confirmation")?.hidden,
    };
  });
  expect(confirmationBusyState).toEqual({ disabled: true, ariaBusy: "true", statusHidden: false });
  await expect(page.getByText("Apfelsaft gebucht.")).toBeVisible();
  expect(confirmationPostRequests).toHaveLength(1);
  await page.emulateMedia({ colorScheme: "light" });
  await assertNoUnexpectedOverflow(page);
  await page.getByRole("button", { name: /Weitere Bereiche öffnen/ }).or(page.locator(".kiosk-mobile-bottom-nav").getByRole("link", { name: "Mehr" })).click();
  await page.getByRole("button", { name: "Letzte Schnellbuchungen" }).click();
  await expect(page.locator("dialog:open")).toHaveCount(1);
  await page.locator("dialog#quick-bookings-dialog [data-open-quick-cancel-dialog]").first().click();
  await expect(page.locator("dialog#quick-cancel-dialog")).toBeVisible();
  await expect(page.locator("dialog:open")).toHaveCount(1);
  await expect(page.locator("dialog#quick-cancel-dialog")).toContainText("Apfelsaft");
  await page.locator("dialog#quick-cancel-dialog").getByRole("button", { name: "Jetzt stornieren" }).click();
  await expect(page.getByText("Buchung wurde storniert.")).toBeVisible();
});

test("Kiosk quick booking becomes busy immediately and sends one rapid activation POST", async ({ page }) => {
  await setupKioskScenario(page, "Kiosk Schnellbuchung Idempotenz");
  const quickDialog = page.locator("dialog#quick-dialog");
  await page.getByRole("button", { name: "Apfelsaft" }).click();
  await page.route("**/kiosk/", async (route) => {
    if (route.request().method() === "POST") {
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
    await route.continue();
  });

  const postRequests = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && new URL(request.url()).pathname === "/kiosk/") {
      postRequests.push(request);
    }
  });
  const submitButton = quickDialog.getByRole("button", { name: "1x" });
  const busyState = await submitButton.evaluate((button) => {
    button.click();
    button.click();
    return {
      disabled: button.disabled,
      ariaBusy: document.getElementById("quick-booking-form")?.getAttribute("aria-busy"),
    };
  });

  expect(busyState).toEqual({ disabled: true, ariaBusy: "true" });
  await expect(page.getByText("Apfelsaft gebucht.")).toBeVisible();
  expect(postRequests).toHaveLength(1);
});

test("Kiosk food quick booking shows busy feedback and creates one booking after rapid activation", async ({ page }) => {
  await setupKioskScenario(page, "Kiosk Verpflegung Idempotenz");
  await page.locator("[data-food-button]").first().click();
  const foodDialog = page.locator("dialog#food-dialog");
  await expect(foodDialog).toBeVisible();
  await page.route("**/kiosk/", async (route) => {
    if (route.request().method() === "POST") {
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
    await route.continue();
  });
  const postRequests = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && new URL(request.url()).pathname === "/kiosk/") {
      postRequests.push(request);
    }
  });

  const submitButton = foodDialog.getByRole("button", { name: "Jetzt buchen" });
  const busyState = await submitButton.evaluate((button) => {
    button.click();
    button.click();
    const form = document.getElementById("quick-booking-form");
    const status = document.getElementById("quick-submit-status-food");
    return {
      disabled: button.disabled,
      ariaBusy: form?.getAttribute("aria-busy"),
      statusHidden: status?.hidden,
      statusVisible: Boolean(status?.getClientRects().length),
    };
  });

  expect(busyState).toEqual({ disabled: true, ariaBusy: "true", statusHidden: false, statusVisible: true });
  await expect(page.getByText(/Standard Frühstück.*gebucht\./)).toBeVisible();
  expect(postRequests).toHaveLength(1);
  await expect(page.locator(".quick-booking-row").filter({ hasText: "Standard Frühstück" })).toHaveCount(1);
});

test("Kiosk meal calendar saves multiple dinner dates", async ({ page }) => {
  await setupKioskScenario(page, "Kiosk Essenskalender");
  const mealCalendar = page.locator("dialog#meal-calendar-dialog");
  const bookMeal = mealCalendar.getByRole("button", { name: "Essen buchen" });
  await page.locator('[data-kiosk-card="food"]').getByRole("button", { name: /Abendessen/ }).click();
  await waitForKioskDialogReady(page, mealCalendar, "meal-calendar-dialog", bookMeal);
  await bookMeal.click();
  await expect(page.locator("dialog#meal-dialog")).toBeVisible();
  const mealDateChoices = page.locator("dialog#meal-dialog input[data-meal-date-checkbox]:not([disabled])");
  await mealDateChoices.nth(0).check();
  await mealDateChoices.nth(1).check();
  await page.locator("dialog#meal-dialog").getByRole("button", { name: "Weiter" }).click();
  await expect(page.locator("#meal-selected-date")).toContainText("2 Tage ausgewählt");
  await page.locator("dialog#meal-dialog").getByRole("button", { name: "Essensanmeldung speichern" }).click();
  await expect(page.getByText("Essensanmeldung wurde für 2 Tage und 1 Person gespeichert.")).toBeVisible();
  await expect(page).toHaveURL(/.*\/kiosk\/$/);
  await expect(page.locator("dialog#meal-calendar-dialog")).toBeVisible();
  await waitForKioskDialogReady(page, mealCalendar, "meal-calendar-dialog", bookMeal);
  await bookMeal.click();
  await expect(page.locator("dialog#meal-dialog").getByText("Gebucht für Marie Curie").first()).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("dialog#meal-calendar-dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expectModalDialogIds(page, []);
});

test("Breakfast food dialog opens the prebooking calendar", async ({ page }) => {
  await setupKioskScenario(page, "Kiosk Frühstück Dialog Vorwärts");
  await page.locator('[data-kiosk-card="food"] [data-food-button][data-meal-type="breakfast"]').click();
  const breakfastQuickDialog = page.locator("dialog#food-dialog");
  await expectOnlyModal(page, "food-dialog");
  await expect(breakfastQuickDialog.getByRole("button", { name: "Jetzt buchen" })).toBeVisible();
  const breakfastTarget = breakfastQuickDialog.locator('[data-quick-target-scope="food"]').first();
  const breakfastPrebookButton = breakfastQuickDialog.getByRole("button", { name: "Für später vorbestellen" });
  await breakfastTarget.uncheck();
  await expectButtonHitTestable(breakfastPrebookButton);
  await breakfastPrebookButton.click();
  await expect(breakfastQuickDialog.getByRole("alert")).toHaveText("Bitte mindestens eine Person auswählen.");
  await breakfastTarget.check();
  await expectButtonHitTestable(breakfastPrebookButton);
  await breakfastPrebookButton.click();
  const breakfastCalendar = page.locator("dialog#breakfast-meal-dialog");
  await expect(breakfastCalendar).toBeVisible();
  await expectModalDialogIds(page, ["breakfast-meal-dialog"]);
  await expect(page.locator("dialog:open")).toHaveCount(1);
  await expectOnlyModal(page, "breakfast-meal-dialog");
  await expect(breakfastQuickDialog).toBeHidden();
  await expect(breakfastCalendar.locator("#breakfast-booking-target-names-dialog")).toContainText("Marie Curie");
});

test("Breakfast booking cards retain their responsive grid without JavaScript dependency", async ({ browser, page }) => {
  await setupKioskScenario(page, "Kiosk Frühstück Kartenraster");
  await page.locator('[data-kiosk-card="food"] [data-food-button][data-meal-type="breakfast"]').click();
  await page.locator("dialog#food-dialog").getByRole("button", { name: "Für später vorbestellen" }).click();
  const breakfastCalendar = page.locator("dialog#breakfast-meal-dialog");
  await expectOnlyModal(page, "breakfast-meal-dialog");
  await expect(breakfastCalendar.getByRole("heading", { name: "Frühstück vorbestellen" })).toBeFocused();
  const card = breakfastCalendar.locator(".meal-booking-day").first();

  for (const viewport of [
    { width: 390, height: 844, expectedColumns: 2 },
    { width: 844, height: 390, expectedColumns: 4 },
    { width: 1280, height: 800, expectedColumns: 4 },
  ]) {
    await page.setViewportSize(viewport);
    const metrics = await card.evaluate((element) => {
      const styles = window.getComputedStyle(element);
      const date = element.querySelector(".meal-booking-day__date").getBoundingClientRect();
      const menu = element.querySelector(".meal-booking-day__menu").getBoundingClientRect();
      const price = element.querySelector(".meal-booking-day__price").getBoundingClientRect();
      return {
        display: styles.display,
        columns: styles.gridTemplateColumns.split(" ").filter(Boolean).length,
        hasOverflow: element.scrollWidth > element.clientWidth + 1,
        detailsShareColumn: Math.abs(date.left - menu.left) <= 1 && Math.abs(menu.left - price.left) <= 1,
        detailsAreOrdered: date.top <= menu.top && menu.top <= price.top,
      };
    });

    expect(metrics.display, `${viewport.width}px card layout`).toBe("grid");
    expect(metrics.columns, `${viewport.width}px card columns`).toBe(viewport.expectedColumns);
    expect(metrics.hasOverflow, `${viewport.width}px card overflow`).toBe(false);
    if (viewport.expectedColumns === 2) {
      expect(metrics.detailsShareColumn, `${viewport.width}px detail column`).toBe(true);
      expect(metrics.detailsAreOrdered, `${viewport.width}px detail order`).toBe(true);
    }
  }

  const checkbox = card.locator('input[type="checkbox"]');
  await checkbox.focus();
  await expect(checkbox).toBeFocused();
  const wasChecked = await checkbox.isChecked();
  await page.keyboard.press("Space");
  await expect(checkbox).toBeChecked({ checked: !wasChecked });

  const cookies = await page.context().cookies();
  const noJavaScriptContext = await browser.newContext({
    javaScriptEnabled: false,
    viewport: { width: 390, height: 844 },
  });
  try {
    await noJavaScriptContext.addCookies(cookies);
    const noJavaScriptPage = await noJavaScriptContext.newPage();
    await noJavaScriptPage.goto(`${new URL(page.url()).origin}/kiosk/`);
    const noJavaScriptCard = noJavaScriptPage.locator(".meal-booking-day").first();
    await expect(noJavaScriptCard).toHaveCount(1);
    await expect
      .poll(() => noJavaScriptCard.evaluate((element) => window.getComputedStyle(element).display))
      .toBe("grid");
  } finally {
    await noJavaScriptContext.close();
  }
});

test("Breakfast calendar returns to the food dialog", async ({ page }) => {
  await setupKioskScenario(page, "Kiosk Frühstück Dialog Rückweg");
  await page.locator('[data-kiosk-card="food"] [data-food-button][data-meal-type="breakfast"]').click();
  const breakfastQuickDialog = page.locator("dialog#food-dialog");
  const breakfastPrebookButton = breakfastQuickDialog.getByRole("button", { name: "Für später vorbestellen" });
  await breakfastPrebookButton.click();
  const breakfastCalendar = page.locator("dialog#breakfast-meal-dialog");
  await expect(breakfastCalendar).toBeVisible();
  await breakfastCalendar.getByRole("button", { name: "Ändern" }).click();
  await expect(breakfastQuickDialog).toBeVisible();
  await expect(page.locator("dialog:open")).toHaveCount(1);
  await expectOnlyModal(page, "food-dialog");
  await expect(breakfastCalendar).toBeHidden();
  await expectButtonHitTestable(breakfastPrebookButton);
  await breakfastPrebookButton.click();
  await expect(breakfastCalendar).toBeVisible();
  await expectModalDialogIds(page, ["breakfast-meal-dialog"]);
  await expect(page.locator("dialog:open")).toHaveCount(1);
  await expectOnlyModal(page, "breakfast-meal-dialog");
  await expect(breakfastQuickDialog).toBeHidden();
});

test("Closing breakfast dialogs releases scroll lock", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await openSeededKioskScenario(page, testInfo, "Kiosk Frühstück Dialog Schließen", "786412");
  await page.locator('[data-kiosk-card="food"] [data-food-button][data-meal-type="breakfast"]').click();
  const breakfastQuickDialog = page.locator("dialog#food-dialog");
  await breakfastQuickDialog.getByRole("button", { name: "Für später vorbestellen" }).click();
  const breakfastCalendar = page.locator("dialog#breakfast-meal-dialog");
  await expect(breakfastCalendar).toBeVisible();
  await expectOnlyModal(page, "breakfast-meal-dialog");
  await breakfastCalendar.getByRole("button", { name: "Schließen" }).click();
  await expect(breakfastCalendar).toBeHidden();
  await expect.poll(() => page.locator("dialog:open").evaluateAll((dialogs) => dialogs.map((dialog) => dialog.id))).toEqual(["food-dialog"]);
  await breakfastQuickDialog.getByRole("button", { name: "Schließen" }).click();
  await expectModalDialogIds(page, []);
  await expect.poll(() => page.locator("dialog:open").evaluateAll((dialogs) => dialogs.map((dialog) => dialog.id))).toEqual([]);
  await expect.poll(() => page.evaluate(() => ({
    scrollLockClass: document.documentElement.classList.contains("dialog-scroll-lock"),
    bodyPosition: document.body.style.position,
  }))).toEqual({ scrollLockClass: false, bodyPosition: "" });
});

test("Breakfast prebooking saves a selected date", async ({ page }) => {
  await setupKioskScenario(page, "Kiosk Frühstück Vorbestellung");
  await page.locator('[data-kiosk-card="food"] [data-food-button][data-meal-type="breakfast"]').click();
  const breakfastQuickDialog = page.locator("dialog#food-dialog");
  await breakfastQuickDialog.getByRole("button", { name: "Für später vorbestellen" }).click();
  const breakfastCalendar = page.locator("dialog#breakfast-meal-dialog");
  await breakfastCalendar.locator("input[data-breakfast-meal-date-checkbox]:not([disabled])").first().check();
  await breakfastCalendar.getByRole("button", { name: "Frühstücksvorbestellung speichern" }).click();
  await expect(page.getByText(/Essensanmeldung wurde für 1 Tag und 1 Person gespeichert\./)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("dialog#meal-calendar-dialog")).toBeHidden();
  await expectModalDialogIds(page, []);
});

async function attachBreakfastDialog(page, testInfo, name) {
  if (!process.env.CAMPTOWER_UI_EVIDENCE) return;
  if (testInfo.project.name !== "webkit") {
    await testInfo.attach(name, { body: await page.screenshot(), contentType: "image/png" });
    return;
  }

  // WebKit's page.screenshot() injects an inline style to sync animations, violating style-src.
  await waitForPageFonts(page, page.url());
  const frame = Promise.withResolvers();
  await page.screencast.start({
    size: page.viewportSize(),
    quality: 100,
    onFrame: ({ data }) => frame.resolve(data),
  });
  try {
    await testInfo.attach(name, { body: await frame.promise, contentType: "image/jpeg" });
  } finally {
    await page.screencast.stop();
  }
}

for (const preCamp of [false, true]) {
  test(`Breakfast bookings can be managed ${preCamp ? "before camp" : "during camp"}`, { tag: "@cross-browser" }, async ({ page }, testInfo) => {
    await page.setViewportSize(preCamp ? { width: 390, height: 844 } : { width: 1280, height: 800 });
    await page.emulateMedia({ colorScheme: preCamp ? "dark" : "light" });
    await openSeededKioskScenario(page, testInfo, "Frühstück verwalten", "786412", {
      preCamp,
      partnerBreakfast: true,
    });
    const { browserErrors, failedRequests } = trackPageIssues(page);
    const openBreakfast = preCamp
      ? page.locator("[data-open-breakfast-preorder]")
      : page.locator('[data-kiosk-card="food"] [data-food-button][data-meal-type="breakfast"]');
    await openBreakfast.click();
    const foodDialog = page.locator("dialog#food-dialog");
    const breakfastCalendar = page.locator("dialog#breakfast-meal-dialog");
    const management = page.locator("dialog#breakfast-bookings-dialog");
    const confirmation = page.locator("dialog#meal-retract-dialog");
    await foodDialog.getByRole("button", { name: "Für später vorbestellen" }).click();
    await expectOnlyModal(page, "breakfast-meal-dialog");
    // All legacy DOM and JS target dependencies are gone.
    await expect(page.locator("#breakfast-meal-calendar, [id^='breakfast-meal-day-detail-'], #breakfast-booking-target-names")).toHaveCount(0);
    await expect(breakfastCalendar.locator("#breakfast-booking-target-names-dialog")).toContainText("Marie Curie");
    const days = breakfastCalendar.locator("input[data-breakfast-meal-date-checkbox]:not([disabled])");
    await days.nth(0).check();
    await days.nth(1).check();
    const openManagement = breakfastCalendar.getByRole("button", { name: "Frühstücksbuchungen" });
    await openManagement.click();
    await expectOnlyModal(page, "breakfast-bookings-dialog");
    const partnerRow = management.locator(".meal-detail-row").filter({ hasText: "Grace Hopper" });
    await expect(partnerRow).toContainText("Gebucht");
    await expect(partnerRow).toContainText("5,00 €");
    const dayGap = await partnerRow.locator("xpath=ancestor::section[1]").evaluate((section) => (
      section.querySelector(".meal-detail-row").getBoundingClientRect().top
      - section.querySelector("h3").getBoundingClientRect().bottom
    ));
    expect(dayGap).toBeGreaterThanOrEqual(8 - 0.001);
    expect(dayGap).toBeLessThanOrEqual(16);
    const retractButton = partnerRow.getByRole("button", { name: "Zurücknehmen" });
    expect((await retractButton.boundingBox()).height).toBeGreaterThanOrEqual(44);
    await retractButton.click();
    await expectOnlyModal(page, "meal-retract-dialog");
    await expect(confirmation).toContainText("Grace Hopper");
    await expect(confirmation).toContainText("Betrag: 5,00 €");
    await expect(confirmation.getByRole("heading", { name: "Partner-Essensanmeldung zurücknehmen?" })).toBeVisible();
    const confirmGeometry = await confirmation.evaluate((dialog) => {
      const note = dialog.querySelector(".kiosk-note").getBoundingClientRect();
      const buttons = [...dialog.querySelectorAll("#meal-retract-form .dialog-actions > button")]
        .map((button) => button.getBoundingClientRect());
      return {
        gap: buttons[0].top - note.bottom,
        heights: buttons.map((button) => button.height),
      };
    });
    expect(confirmGeometry.gap).toBeGreaterThanOrEqual(12);
    expect(confirmGeometry.gap).toBeLessThanOrEqual(24);
    expect(confirmGeometry.heights).toHaveLength(2);
    for (const height of confirmGeometry.heights) expect(height).toBeGreaterThanOrEqual(44);
    await page.keyboard.press("Escape");
    await expectOnlyModal(page, "breakfast-bookings-dialog");
    await expect(partnerRow.getByRole("button", { name: "Zurücknehmen" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expectOnlyModal(page, "breakfast-meal-dialog");
    await expect(openManagement).toBeFocused();
    await expect(days.nth(0)).toBeChecked();
    await expect(days.nth(1)).toBeChecked();
    let discardPromptSeen = false;
    page.once("dialog", async (dialog) => {
      expect(dialog.message()).toBe("Ungespeicherte Änderungen verwerfen?");
      discardPromptSeen = true;
      await dialog.dismiss();
    });
    await page.keyboard.press("Escape");
    await expectOnlyModal(page, "breakfast-meal-dialog");
    expect(discardPromptSeen).toBe(true);
    await expect(days.nth(0)).toBeChecked();
    await expect(days.nth(1)).toBeChecked();
    await breakfastCalendar.getByRole("button", { name: "Frühstücksvorbestellung speichern" }).click();
    await expect(page.getByText("Essensanmeldung wurde für 2 Tage und 1 Person gespeichert.")).toBeVisible();
    if (await page.locator("dialog#meal-calendar-dialog").isVisible()) await page.keyboard.press("Escape");
    await expectModalDialogIds(page, []);
    const directManagement = page.locator(preCamp ? '[data-kiosk-card="preorders"]' : '[data-kiosk-card="food"]').getByRole("button", { name: "Frühstücksbuchungen", exact: true });
    await directManagement.click();
    await expectOnlyModal(page, "breakfast-bookings-dialog");
    await expect(management.locator(".meal-detail-row").filter({ hasText: "Marie Curie" })).toHaveCount(2);
    const ownRow = management.locator(".meal-detail-row").filter({ hasText: "Marie Curie" }).first();
    await expect(ownRow).toContainText("Gebucht");
    await ownRow.getByRole("button", { name: "Zurücknehmen" }).click();
    await expectOnlyModal(page, "meal-retract-dialog");
    await expect(confirmation.getByRole("heading", { name: "Essensanmeldung zurücknehmen?", exact: true })).toBeVisible();
    await expect(confirmation).toContainText("Betrag: 5,00 €");
    await attachBreakfastDialog(page, testInfo, "breakfast-retraction-confirmation");
    await confirmation.getByRole("button", { name: "Jetzt zurücknehmen" }).click();
    await expect(page.getByText("Essensanmeldung wurde zurückgenommen.")).toBeVisible();
    await directManagement.click();
    await expectOnlyModal(page, "breakfast-bookings-dialog");
    const retracted = management.locator(".meal-detail-row--retracted").filter({ hasText: "Marie Curie" });
    await expect(retracted).toHaveCount(1);
    await expect(retracted.getByRole("button", { name: "Zurücknehmen" })).toHaveCount(0);
    await assertNoUnexpectedOverflow(page);
    await attachBreakfastDialog(page, testInfo, "breakfast-bookings");
    await partnerRow.getByRole("button", { name: "Zurücknehmen" }).click();
    await expectOnlyModal(page, "meal-retract-dialog");
    await confirmation.getByRole("button", { name: "Jetzt zurücknehmen" }).click();
    await expect(page.getByText("Essensanmeldung wurde zurückgenommen.")).toBeVisible();
    await directManagement.click();
    await expect(management.locator(".meal-detail-row--retracted").filter({ hasText: "Grace Hopper" })).toHaveCount(1);
    expect(browserErrors).toHaveLength(0);
    expect(failedRequests).toHaveLength(0);
  });
}

test("Kiosk can book a drink after breakfast prebooking", async ({ page }) => {
  test.setTimeout(90_000);
  const campName = await setupKioskScenario(page, "Kiosk Nachgelagerte Getränke");
  await createKioskFamilyMember(page);
  await page.locator('[data-kiosk-card="food"] [data-food-button][data-meal-type="breakfast"]').click();
  const foodDialog = page.locator("dialog#food-dialog");
  const prebook = foodDialog.getByRole("button", { name: "Für später vorbestellen" });
  await expect(prebook).toBeVisible();
  await prebook.press("Enter");
  const breakfastCalendar = page.locator("dialog#breakfast-meal-dialog");
  await breakfastCalendar.locator("input[data-breakfast-meal-date-checkbox]:not([disabled])").first().check();
  await breakfastCalendar.getByRole("button", { name: "Frühstücksvorbestellung speichern" }).click();
  await expect(page.getByText(/Essensanmeldung wurde für 1 Tag und 1 Person gespeichert\./)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("dialog#meal-calendar-dialog")).toBeHidden();
  await expectModalDialogIds(page, []);
  await page.getByRole("button", { name: "Apfelsaft" }).click();
  await page.locator("dialog#quick-dialog").getByRole("button", { name: "1x" }).click();
  await expect(page.getByText("Apfelsaft gebucht.")).toBeVisible();
  await expect(page.locator("dialog#meal-calendar-dialog")).toBeHidden();
  await page.getByRole("button", { name: "Abmelden" }).first().click();
  await expect(page).toHaveURL(/.*\/kiosk\/login\//);
  await loginAsAdmin(page);
  await page.getByRole("link", { name: campName, exact: true }).click();
  await openCampGroup(page, "participants");
  await page.getByRole("link", { name: "Teilnehmerliste", exact: true }).click();
  const participantList = page.getByRole("region", { name: "Teilnehmerliste", exact: true });
  await participantList.getByRole("link", { name: "Marie Curie", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Marie Curie" })).toBeVisible();
  await page.locator(".participant-section-cards").getByRole("link", { name: /^Familie/ }).click();
  await expect(page.getByRole("heading", { name: "Familienmitglieder", exact: true })).toBeVisible();
  const familyMembersSection = page
    .getByRole("heading", { name: "Familienmitglieder", exact: true })
    .locator("xpath=ancestor::section[1]");
  await expect(familyMembersSection.getByRole("cell", { name: "Irène Curie", exact: true })).toBeVisible();
  const sortSelect = familyMembersSection.locator(".table-tools__sort select");
  for (const theme of ["light", "dark"]) {
    await page.locator("html").evaluate((element, nextTheme) => {
      element.dataset.theme = nextTheme;
    }, theme);
    await page.setViewportSize({ width: 1280, height: 800 });
    await expect(sortSelect).toBeHidden();
    await assertPanelGridTrackAndTableScrollerContained(familyMembersSection);
    await assertNoUnexpectedOverflow(page);
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(sortSelect).toBeVisible();
    await assertPanelGridTrackAndTableScrollerContained(familyMembersSection);
    await assertNoUnexpectedOverflow(page);
  }
});

test("Kiosk user can change their own PIN and log in with the new PIN", async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "PIN-Selbstverwaltung", 0, 4);
  await createParticipant(page, "Marie", "Curie", "", "246813");
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Marie Curie" });
  await page.getByLabel("PIN:", { exact: true }).fill("246813");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();

  const kioskMenuButton = page.getByRole("button", { name: "Weitere Bereiche öffnen" });
  await expectButtonHitTestable(kioskMenuButton);
  await kioskMenuButton.click();
  const kioskMenu = page.locator("dialog#kiosk-menu-dialog");
  await waitForKioskDialogReady(page, kioskMenu, "kiosk-menu-dialog");
  const pinChangeButton = kioskMenu.getByRole("button", { name: "Eigene PIN ändern" });
  await pinChangeButton.click();
  const pinDialog = page.locator("dialog#pin-change-dialog");
  const submitPinChange = pinDialog.getByRole("button", { name: "PIN ändern" });
  await waitForKioskDialogReady(page, pinDialog, "pin-change-dialog", submitPinChange);
  await pinDialog.getByLabel("Aktuelle PIN").fill("246813");
  await pinDialog.getByLabel("Neue PIN:", { exact: true }).fill("864297");
  await pinDialog.getByLabel("Neue PIN wiederholen").fill("864297");
  await submitKioskDialogAndExpectRedirect(
    page,
    pinDialog,
    "pin-change-dialog",
    submitPinChange,
    "pin_change",
    "/kiosk/login/",
  );

  await expect(page).toHaveURL(/\/kiosk\/login\/$/);
  await expect(page.getByText("Deine PIN wurde geändert. Bitte melde dich erneut an.")).toBeVisible();
  await expect(page.getByLabel("Teilnehmer")).toBeVisible();
  await page.getByLabel("Teilnehmer").selectOption({ label: "Marie Curie" });
  await page.getByLabel("PIN:", { exact: true }).fill("864297");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/kiosk\/$/);
});

test("Kiosk user sees validation errors when changing PIN incorrectly", async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "PIN-Fehler-Validierung", 0, 4);
  await createParticipant(page, "Marie", "Curie", "", "246813");
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Marie Curie" });
  await page.getByLabel("PIN:", { exact: true }).fill("246813");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();

  const kioskMenuButton = page.getByRole("button", { name: "Weitere Bereiche öffnen" });
  await expectButtonHitTestable(kioskMenuButton);
  await kioskMenuButton.click();
  const kioskMenu = page.locator("dialog#kiosk-menu-dialog");
  await waitForKioskDialogReady(page, kioskMenu, "kiosk-menu-dialog");
  const pinChangeButton = kioskMenu.getByRole("button", { name: "Eigene PIN ändern" });
  await pinChangeButton.click();
  const pinDialog = page.locator("dialog#pin-change-dialog");
  const submitPinChange = pinDialog.getByRole("button", { name: "PIN ändern" });
  await waitForKioskDialogReady(page, pinDialog, "pin-change-dialog", submitPinChange);
  const closePin = pinDialog.getByRole("button", { name: "Schließen", exact: true });
  await expect(closePin.locator("svg")).toBeVisible();
  for (const viewport of [{ width: 390, height: 844 }, { width: 740, height: 390 }]) {
    await page.setViewportSize(viewport);
    await expect.poll(async () => {
      const bounds = await pinDialog.boundingBox();
      if (!bounds) return Number.POSITIVE_INFINITY;
      const horizontalError = Math.abs(bounds.x + bounds.width / 2 - viewport.width / 2);
      const verticalError = Math.abs(bounds.y + bounds.height / 2 - viewport.height / 2);
      return Math.max(horizontalError, verticalError);
    }).toBeLessThan(2);
    const bounds = await pinDialog.boundingBox();
    const close = await closePin.boundingBox();
    expect(Math.abs(bounds.x + bounds.width / 2 - viewport.width / 2)).toBeLessThan(2);
    expect(Math.abs(bounds.y + bounds.height / 2 - viewport.height / 2)).toBeLessThan(2);
    expect(close.x).toBeGreaterThan(bounds.x + bounds.width / 2);
    expect(close.height).toBeGreaterThanOrEqual(43.99);
    await pinDialog.locator(".kiosk-edit-dialog__body").evaluate(body => { body.scrollTop = body.scrollHeight; });
    await expect(closePin).toBeInViewport();
  }

  await pinDialog.getByLabel("Aktuelle PIN").fill("9999");
  page.once("dialog", (prompt) => prompt.dismiss());
  await page.keyboard.press("Escape");
  await expect(pinDialog.getByLabel("Aktuelle PIN")).toHaveValue("9999");
  await pinDialog.getByLabel("Neue PIN:", { exact: true }).fill("864297");
  await pinDialog.getByLabel("Neue PIN wiederholen").fill("864297");
  await expectButtonHitTestable(submitPinChange);
  await submitPinChange.click();
  await expect(pinDialog).toBeVisible();
  await expect(page).toHaveURL(/\/kiosk\/$/);
  await expect(pinDialog.getByText("Die aktuelle PIN ist nicht korrekt.")).toBeVisible();

  await pinDialog.getByLabel("Aktuelle PIN").fill("246813");
  await pinDialog.getByLabel("Neue PIN:", { exact: true }).fill("864297");
  await pinDialog.getByLabel("Neue PIN wiederholen").fill("975319");
  await expectButtonHitTestable(submitPinChange);
  await submitPinChange.click();
  await expect(pinDialog).toBeVisible();
  await expect(page).toHaveURL(/\/kiosk\/$/);
  await expect(pinDialog.getByText("Die PINs stimmen nicht überein.")).toBeVisible();

  await pinDialog.getByRole("button", { name: "Schließen" }).click();
  await expect(pinDialog).not.toBeVisible();
});

test("Meal booking shows one contextual back action", async ({ page }) => {
  await setupFirstAdmin(page);
  const campName = await createCamp(page, "Kalender Navigation", 0, 4);
  await createParticipant(page, "Marie", "Curie", "", "123456");

  await page.getByRole("link", { name: "Fliegerlager-Abrechnung" }).click();
  await page.getByRole("link", { name: campName, exact: true }).click();
  await openCampNavigation(page);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Preise verwalten" }).first().click();
  await page.locator('input[name="meal-dinner_adult_price"]').fill("7.00");
  await page.getByRole("button", { name: "Standardpreise speichern" }).click();
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Marie Curie" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/kiosk\/$/);

  // Existing meal-deadline notifications still use the legacy hash deep link.
  await page.goto("/kiosk/#meal-calendar");
  const mealCalendarDialog = page.locator("dialog#meal-calendar-dialog");
  await expect(mealCalendarDialog).toBeVisible();
  await expect(page.locator("dialog:open")).toHaveCount(1);
  await expect(page).toHaveURL(/.*\/kiosk\/$/);
  const openMealDay = mealCalendarDialog.locator(".meal-status-day--empty").first();
  await expect(openMealDay).toContainText("7,00 €");
  await openMealDay.click();

  const mealDayDetail = page.locator('dialog[id^="meal-day-detail-"]:visible');
  await expect(mealDayDetail).toBeVisible();
  await expect(page.locator("dialog:open")).toHaveCount(1);
  await expect(mealCalendarDialog).toBeHidden();
  await mealDayDetail.getByRole("button", { name: "Essen für diesen Tag buchen" }).click();

  const mealDialog = page.locator("dialog#meal-dialog");
  await expect(page.locator("dialog:open")).toHaveCount(1);
  await expect(mealDayDetail).toBeHidden();
  await expect(mealDialog.locator("[data-meal-date-checkbox]:checked")).toHaveCount(1);
  await expect(mealDialog.locator("#meal-step-persons")).toBeVisible();
  await expect(mealDialog.getByRole("button", { name: "Schließen", exact: true })).toBeVisible();
  await expect(mealDialog.getByRole("button", { name: "Zurück", exact: true })).toHaveCount(1);
  await mealDialog.locator("#meal-back-to-dates").click();
  await expect(mealDayDetail).toBeVisible();
  await expect(page.locator("dialog:open")).toHaveCount(1);
  await expect(mealDialog).toBeHidden();

  await page.keyboard.press("Escape");
  await mealCalendarDialog.getByRole("button", { name: "Essen buchen" }).click();
  await expect(mealDialog.locator("#meal-step-date")).toBeVisible();
  await expect(page.locator("dialog:open")).toHaveCount(1);
  await expect(mealCalendarDialog).toBeHidden();
  await expect(mealDialog.locator("#meal-dialog-close")).toBeVisible();
  await mealDialog.locator("input[data-meal-date-checkbox]:not([disabled])").first().check();
  await mealDialog.getByRole("button", { name: "Weiter" }).click();
  await expect(mealDialog.getByRole("button", { name: "Schließen", exact: true })).toBeVisible();
  await expect(mealDialog.getByRole("button", { name: "Zurück", exact: true })).toHaveCount(1);
  await mealDialog.locator("#meal-back-to-dates").click();
  await expect(mealDialog.locator("#meal-step-date")).toBeVisible();
  await expect(mealDialog.locator("#meal-dialog-close")).toBeVisible();
  const closeMeal = mealDialog.getByRole("button", { name: "Schließen", exact: true });
  let confirmation;
  page.once("dialog", async (prompt) => {
    confirmation = prompt.message();
    await prompt.dismiss();
  });
  await closeMeal.click();
  await expect.poll(() => confirmation).toContain("verwerfen");
  await expect(mealDialog.locator("[data-meal-date-checkbox]:checked")).toHaveCount(1);
  const bounds = await mealDialog.boundingBox();
  page.once("dialog", (prompt) => prompt.accept());
  await page.mouse.click(2, bounds.y + bounds.height / 2);
  await expect(mealDialog).toBeHidden();
  await expect(mealCalendarDialog).toBeVisible();
  await expect(mealDialog.locator("[data-meal-date-checkbox]:checked")).toHaveCount(0);
});

test("Partner meal retraction requires explicit confirmation", async ({ page }) => {
  test.slow();
  await setupFirstAdmin(page);
  const campName = await createCamp(page, "Partner-Essen", 0, 4);
  await createParticipant(page, "Ada", "Lovelace", "", "123456");
  await page.getByRole("link", { name: "Fliegerlager-Abrechnung" }).click();
  await page.getByRole("link", { name: campName, exact: true }).click();
  await createParticipant(page, "Grace", "Hopper", "", "567812");
  await page.getByRole("link", { name: "Fliegerlager-Abrechnung" }).click();
  await page.getByRole("link", { name: campName, exact: true }).click();
  await openCampNavigation(page);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Preise verwalten" }).first().click();
  await page.locator('input[name="meal-dinner_adult_price"]').fill("7.00");
  await page.getByRole("button", { name: "Standardpreise speichern" }).click();
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Ada Lovelace" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await page.getByRole("button", { name: /Weitere Bereiche öffnen/ }).or(page.locator(".kiosk-mobile-bottom-nav").getByRole("link", { name: "Mehr" })).click();
  await page.locator("dialog#kiosk-menu-dialog").getByRole("link", { name: /Partner & Aktivitäten/ }).click();
  await page.getByLabel("Teilnehmer einladen").selectOption({ label: "Grace Hopper" });
  await page.getByRole("button", { name: "Partner einladen" }).click();
  await page.getByRole("button", { name: "Abmelden" }).first().click();

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Grace Hopper" });
  await page.getByLabel("PIN:", { exact: true }).fill("567812");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await page.getByRole("button", { name: /Weitere Bereiche öffnen/ }).or(page.locator(".kiosk-mobile-bottom-nav").getByRole("link", { name: "Mehr" })).click();
  await page.locator("dialog#kiosk-menu-dialog").getByRole("link", { name: /Partner & Aktivitäten/ }).click();
  await page.getByRole("button", { name: "Annehmen" }).click();
  await page.getByRole("link", { name: "Zurück" }).click();

  await page.locator('[data-kiosk-card="food"]').getByRole("button", { name: /Abendessen/ }).click();
  const graceMealCalendar = page.locator("dialog#meal-calendar-dialog");
  await graceMealCalendar.getByRole("button", { name: "Essen buchen" }).click();
  const graceMealDialog = page.locator("dialog#meal-dialog");
  await graceMealDialog.locator("input[data-meal-date-checkbox]:not([disabled])").first().check();
  await graceMealDialog.getByRole("button", { name: "Weiter" }).click();
  await graceMealDialog.getByRole("button", { name: "Essensanmeldung speichern" }).click();
  await expect(page.getByText("Essensanmeldung wurde für 1 Tag und 1 Person gespeichert.")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Abmelden" }).first().click();

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Ada Lovelace" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/kiosk\/$/);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/kiosk/#meal-calendar");
  const adaMealCalendar = page.locator("dialog#meal-calendar-dialog");
  await expect(adaMealCalendar).toBeVisible();
  const openPartnerMealDay = adaMealCalendar.locator(".meal-status-day--empty").first();
  await expect(openPartnerMealDay).toBeVisible();
  const { browserErrors, failedRequests } = trackPageIssues(page);
  await expect(adaMealCalendar.locator(".meal-status-day--booked")).toHaveCount(0);
  await openPartnerMealDay.click();
  const mealDayDetail = page.locator('dialog[id^="meal-day-detail-"]:visible');
  const partnerMealRow = mealDayDetail.locator(".meal-detail-row").filter({ hasText: "Grace Hopper" });
  await expect(partnerMealRow).toContainText("Gebucht");
  await partnerMealRow.getByRole("button", { name: "Zurücknehmen" }).click();

  const retractionDialog = page.locator("dialog#meal-retract-dialog");
  await expect(retractionDialog).toBeVisible();
  await expect(retractionDialog).toContainText("Grace Hopper");
  await expect(retractionDialog).toContainText("Betrag: 7,00 €");
  await assertNoUnexpectedOverflow(page);
  expect(browserErrors, `Unexpected browser errors: ${browserErrors.join(" | ")}`).toHaveLength(0);
  expect(failedRequests, `Unexpected failed requests: ${failedRequests.join(" | ")}`).toHaveLength(0);
  await retractionDialog.getByRole("button", { name: "Jetzt zurücknehmen" }).click();
  await expect(page.getByText("Essensanmeldung wurde zurückgenommen.")).toBeVisible();
  await page.emulateMedia({ colorScheme: "light" });
});

test("Kiosk masonry and expense cards stay responsive and accessible", async ({ page }) => {
  test.setTimeout(90_000);
  const { browserErrors, failedRequests } = trackPageIssues(page);

  await setupFirstAdmin(page);
  const campName = await createCamp(page, "Masonry-Lager", 0, 4);
  await createParticipant(page, "Marie", "Curie", "", "123456");
  await page.setViewportSize({ width: 1280, height: 900 });
  const adminHeaderLayout = await page.locator("header.topbar").evaluate((header) => {
    const identity = header.firstElementChild.getBoundingClientRect();
    const navigation = header.querySelector("nav").getBoundingClientRect();
    return {
      height: Math.round(header.getBoundingClientRect().height),
      identityCenter: Math.round(identity.top + identity.height / 2),
      navigationCenter: Math.round(navigation.top + navigation.height / 2),
    };
  });
  expect(adminHeaderLayout.height, "Desktop-Kopfzeile entspricht der Stitch-Höhe").toBe(76);
  expect(
    Math.abs(adminHeaderLayout.identityCenter - adminHeaderLayout.navigationCenter),
    "Lagerkontext und Navigation sind in einer Zeile ausgerichtet"
  ).toBeLessThanOrEqual(4);
  await assertNoUnexpectedOverflow(page);

  await page.setViewportSize({ width: 390, height: 844 });
  const globalMenu = page.locator(".admin-global-menu");
  await expect(globalMenu).not.toHaveAttribute("open", "");
  await expect(globalMenu.locator(":scope > summary")).toBeVisible();
  const mobileHeaderHeight = await page.locator("header.topbar").evaluate(header => header.getBoundingClientRect().height);
  expect(mobileHeaderHeight, "Mobile Kopfzeile mit geschlossenem Verwaltungsmenü bleibt kompakt").toBeLessThanOrEqual(160);
  await assertNoUnexpectedOverflow(page);
  await page.setViewportSize({ width: 1280, height: 900 });
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Marie Curie" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();

  await page.getByRole("button", { name: /Weitere Bereiche öffnen/ }).or(page.locator(".kiosk-mobile-bottom-nav").getByRole("link", { name: "Mehr" })).click();
  await page.getByRole("button", { name: "Gemeinschaftsausgaben" }).click();
  await page.getByRole("link", { name: "Antrag einreichen" }).click();
  await page.getByLabel("Kategorie").selectOption({ label: "Verbrauchsmaterial" });
  await page.getByLabel("Beschreibung").fill("Sehr langer Gemeinschaftseinkauf für das gesamte Fliegerlager");
  await page.getByLabel("Betrag").fill("42.00");
  await page.getByLabel("Zahlungsdatum").fill(dateInputValue(new Date()));
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Antrag auf Gemeinschaftsausgabe eingereicht.")).toBeVisible();
  await page.getByRole("button", { name: "Abmelden" }).first().click();

  await loginAsAdmin(page);
  await page.getByRole("link", { name: campName, exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await openCampExpenses(page);
  await expect(page.locator(".camp-expense-count").first()).toHaveText("1");
  await page.getByRole("button", { name: "Ablehnen" }).click();
  await page.getByLabel("Begründung (Pflichtfeld)").fill(
    "Der eingereichte Nachweis ist nicht lesbar. Bitte reiche einen neuen Beleg mit vollständigem Betrag ein."
  );
  await page.getByRole("button", { name: "Antrag endgültig ablehnen" }).click();
  await expect(page.getByText(/Antrag abgelehnt/)).toBeVisible();
  await expect(page).toHaveURL(/\/camps\/\d+\/expenses\/$/);
  await expect(page.locator(".camp-expense-count")).toHaveCount(0);
  await page.setViewportSize({ width: 1280, height: 900 });
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Marie Curie" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await waitForPageFonts(page, /\/kiosk\/$/);
  await expect(page.locator("[data-kiosk-masonry]")).toBeVisible();
  browserErrors.length = 0;
  failedRequests.length = 0;
  await page.setViewportSize({ width: 390, height: 844 });
  const privateBalance = await page.locator(".kiosk-summary-card").boundingBox();
  const privateDrinks = await page.locator('[data-kiosk-card="drinks"]').boundingBox();
  const privateFood = await page.locator('[data-kiosk-card="food"]').boundingBox();
  expect(privateBalance.y).toBeLessThan(privateDrinks.y);
  expect(privateBalance.y).toBeLessThan(privateFood.y);
  await page.setViewportSize({ width: 1280, height: 900 });

  const dashboard = page.locator("[data-kiosk-masonry]");
  await expect(page.locator(".meal-signup-compact")).toHaveCount(0);
  const layout = await dashboard.evaluate(element => {
    const box = selector => element.querySelector(selector).getBoundingClientRect().toJSON();
    return {
      drinks: box('[data-kiosk-card="drinks"]'),
      food: box('[data-kiosk-card="food"]'),
      balance: box(".kiosk-summary-card"),
      shifts: box('[data-kiosk-card="shifts"]'),
      checkIn: box('[data-kiosk-card="check-in"]'),
      documents: box(".kiosk-document-strip"),
    };
  });
  expect(layout.drinks.top).toBe(layout.food.top);
  expect(layout.drinks.right).toBeLessThan(layout.food.left);
  expect(layout.food.right).toBeLessThan(layout.balance.left);
  expect(layout.shifts.left).toBe(layout.balance.left);
  expect(layout.checkIn.left).toBe(layout.balance.left);
  expect(layout.documents.bottom).toBeLessThan(layout.shifts.top);
  expect(layout.shifts.bottom).toBeLessThan(layout.checkIn.top);
  expect(layout.balance.bottom).toBeLessThan(layout.documents.top);
  expect(layout.balance.left).toBe(layout.documents.left);
  await expect(dashboard.locator("progress")).toHaveCount(0);
  await assertKioskCardsDoNotOverlap(page);
  await assertNoUnexpectedOverflow(page);

  const cardOrder = await page.locator("[data-kiosk-card]").evaluateAll((cards) => cards.map((card) => card.dataset.kioskCard));
  expect(cardOrder).toEqual([
    "drinks",
    "food",
    "shifts",
    "check-in",
  ]);

  const firstCardControl = dashboard.locator('[data-kiosk-card="drinks"]').getByRole("button").first();
  await firstCardControl.focus();
  const focusedCardIndexes = [];
  for (let index = 0; index < 10; index += 1) {
    const focusedCardIndex = await page.evaluate(() => {
      const card = document.activeElement?.closest("[data-kiosk-card]");
      return card ? Array.from(document.querySelectorAll("[data-kiosk-card]")).indexOf(card) : -1;
    });
    if (focusedCardIndex < 0 && focusedCardIndexes.length) break;
    if (focusedCardIndex >= 0) focusedCardIndexes.push(focusedCardIndex);
    await page.keyboard.press("Tab");
  }
  expect(focusedCardIndexes).toEqual([...focusedCardIndexes].sort((left, right) => left - right));

  const menuButton = page.getByRole("button", { name: /Weitere Bereiche öffnen/ }).or(page.locator(".kiosk-mobile-bottom-nav").getByRole("link", { name: "Mehr" }));
  await menuButton.focus();
  await menuButton.click();
  const menuDialog = page.locator("dialog#kiosk-menu-dialog");
  const familyMenuButton = menuDialog.getByRole("button", { name: /Familie/ });
  await familyMenuButton.click();
  await expect(page.locator("dialog#family-management-dialog")).toBeVisible();
  await expect(page.locator("dialog:open")).toHaveCount(1);
  await page.keyboard.press("Escape");
  await expect(menuDialog).toBeVisible();
  await expect(familyMenuButton).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(menuButton).toBeFocused();

  await menuButton.click();
  await menuDialog.getByRole("button", { name: "Gemeinschaftsausgaben" }).click();
  const expenseSection = page.locator("dialog#shared-expenses-dialog");
  await waitForKioskDialogReady(page, expenseSection, "shared-expenses-dialog");
  const rejectionReason = expenseSection.getByText("Ablehnungsgrund anzeigen", { exact: true });
  await expect(rejectionReason).toBeVisible();
  await rejectionReason.press("Enter");
  await expect(expenseSection.locator("details")).toHaveAttribute("open", "");
  await assertNoUnexpectedOverflow(page);

  await expenseSection.getByRole("button", { name: "Schließen" }).click();
  await expect(menuDialog).toBeVisible();
  await menuDialog.getByRole("switch", { name: "Dunkles Farbschema" }).press("Enter");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await menuDialog.getByRole("button", { name: "Gemeinschaftsausgaben" }).click();
  await expect(expenseSection).toBeVisible();
  await assertKioskCardsDoNotOverlap(page);

  await expenseSection.getByRole("button", { name: "Schließen" }).click();
  await expect(menuDialog).toBeVisible();
  await page.keyboard.press("Escape");

  await page.setViewportSize({ width: 390, height: 844 });
  const mobileBalance = await dashboard.locator(".kiosk-summary-card").boundingBox();
  const mobileLayout = await dashboard.locator("[data-kiosk-card]").evaluateAll(cards =>
    cards.map(card => card.getBoundingClientRect().toJSON())
  );
  expect(mobileBalance.y + mobileBalance.height).toBeLessThan(mobileLayout[0].top);
  expect(new Set(mobileLayout.map(card => Math.round(card.left))).size).toBe(1);
  for (let index = 1; index < mobileLayout.length; index += 1) {
    expect(mobileLayout[index - 1].bottom).toBeLessThan(mobileLayout[index].top);
  }
  await assertKioskCardsDoNotOverlap(page);
  await assertNoUnexpectedOverflow(page);

  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("Appearance controls are keyboard reachable from the admin settings menu", { tag: "@cross-browser" }, async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "Header-Reihenfolge", 0, 2);

  for (const viewport of [
    { width: 390, height: 844 },
    { width: 780, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    await expect(page.locator(".admin-global-menu")).not.toHaveAttribute("open", "");
    const navigation = page.locator("header.admin-topbar > nav");
    const order = await navigation.evaluate((nav) => {
      const visibleItems = Array.from(nav.children).filter(
        (item) => window.getComputedStyle(item).display !== "none"
      );
      const key = (item) => item.textContent.trim();
      return {
        dom: visibleItems.map(key),
        visual: [...visibleItems]
          .sort((left, right) => {
            const leftRect = left.getBoundingClientRect();
            const rightRect = right.getBoundingClientRect();
            return leftRect.top - rightRect.top || leftRect.left - rightRect.left;
          })
          .map(key),
      };
    });
    expect(order.visual, `Visuelle Reihenfolge bei ${viewport.width}px`).toEqual(order.dom);

    const menuToggle = navigation.locator(".admin-global-menu > summary");
    await menuToggle.focus();
    await page.keyboard.press("Enter");
    const settings = navigation.locator(".admin-global-menu__items");
    const themeSwitch = settings.getByRole("switch", { name: "Dunkles Farbschema" });
    await expect(themeSwitch).toBeVisible();
    await themeSwitch.focus();
    await page.keyboard.press("Tab");
    await expect(settings.getByRole("switch", { name: "Hoher Kontrast" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(menuToggle).toBeFocused();
    await expect(navigation.locator(".admin-global-menu")).not.toHaveAttribute("open", "");
  }
});

test("Theme switch persists across kiosk and admin layouts", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await openKiosk(page, "/kiosk/login/");

  const themeToggle = await openAppearanceSwitch(page, "Dunkles Farbschema");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(page.getByLabel("Teilnehmer")).toHaveValue("");
  await expect(page.getByLabel("Teilnehmer").locator("option").first()).toHaveText("Bitte Teilnehmer auswählen");
  await expect(themeToggle).toHaveAttribute("role", "switch");
  await expect(themeToggle).toHaveAttribute("aria-checked", "false");

  await themeToggle.click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(themeToggle).toHaveAttribute("aria-checked", "true");

  await page.goto("/login/");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("[data-theme-toggle]")).toHaveAttribute("aria-checked", "true");

  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("Theme follows the system preference without a saved selection", { tag: "@cross-browser" }, async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await openKiosk(page, "/kiosk/login/");
  expect(await page.evaluate(() => matchMedia("(prefers-color-scheme: dark)").matches)).toBe(true);

  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("[data-theme-toggle]")).toHaveAttribute("aria-checked", "true");
});

test("Dark theme keeps contextual surfaces readable and responsive", async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "Dark-Mode-Lager");
  const campId = new URL(page.url()).pathname.match(/\/camps\/(\d+)\//)[1];
  await (await openAppearanceSwitch(page, "Dunkles Farbschema")).click();
  await openKiosk(page, "/kiosk/login/");
  await page.evaluate(() => document.fonts.ready);
  const { browserErrors, failedRequests } = trackPageIssues(page);

  const surfaces = [
    { path: "/help/admin/", selector: ".info-callout" },
    { path: "/help/", selector: ".info-callout" },
    { path: `/camps/${campId}/`, selector: '[data-chart="finance"]' },
    { path: `/camps/${campId}/finance-details/`, selector: "#settlement-runs .info-callout" },
    { path: `/camps/${campId}/prices/`, selector: ".info-callout" },
    { path: `/camps/${campId}/import/`, selector: ".info-callout" },
    { path: `/camps/${campId}/shifts/report/`, selector: ".shift-stat-card" },
  ];

  for (const surface of surfaces) {
    await page.goto(surface.path);
    await page.evaluate(() => document.fonts.ready);
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await expect(page.locator(surface.selector).first()).toBeVisible();
    await assertReadableContrast(page.locator(surface.selector).first());
    await assertNoUnexpectedOverflow(page);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  for (const path of ["/help/", `/camps/${campId}/`, `/camps/${campId}/finance-details/`, `/camps/${campId}/shifts/report/`]) {
    await page.goto(path);
    await page.evaluate(() => document.fonts.ready);
    await assertNoUnexpectedOverflow(page);
  }

  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("Import flow: upload CSV and confirm", async ({ page }) => {
  await setupFirstAdmin(page);
  const campName = await createCamp(page, "Sommerlager Import");

  await openCampGroup(page, "participants");
  await page.getByRole("link", { name: "Teilnehmer importieren" }).click();

  const csvContent = "first_name,last_name,arrival_date,departure_date,hilfssatz,berufssatz\nImport,Test,01.07.2026,10.07.2026,0.15,0.08\n";
  await page.getByLabel("Importdatei").setInputFiles({
    name: "test.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(csvContent),
  });
  await page.getByRole("button", { name: "Vorschau" }).click();

  await expect(page.getByText("Import Test")).toBeVisible();
  await page.getByRole("button", { name: "Gültige Zeilen importieren" }).click();

  await expect(page.getByText("1 Teilnehmer wurde importiert.")).toBeVisible();
  await expect(page.locator(".status-badge").first()).toContainText("Sommerlager Import");
});

test("Finance flow: payments and expenses", async ({ page }) => {
  await setupFirstAdmin(page);
  const campName = await createCamp(page, "Sommerlager Finance");
  await createParticipant(page, "Marie", "Curie");

  const primaryFigures = page.locator(".participant-finances__primary .metric");
  await expect(primaryFigures).toHaveCount(3);
  await expect(primaryFigures.locator("dt")).toHaveText(["Offen", "Soll gesamt", "Gezahlt"]);
  await page.getByRole("link", { name: "Zahlung erfassen", exact: true }).press("Enter");
  const paymentDialog = page.getByRole("dialog", { name: "Zahlung erfassen" });
  await paymentDialog.getByLabel("Betrag").fill("50.00");
  await paymentDialog.locator('[name="paid_on"]').fill("2026-07-01");
  await paymentDialog.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Zahlung wurde gespeichert.")).toBeVisible();

  // Create an expense
  await page.getByRole("link", { name: "Fliegerlager-Abrechnung" }).click();
  await page.getByRole("link", { name: campName, exact: true }).click();
  await openCampExpenses(page);
  await page.getByRole("link", { name: "Auslage erfassen" }).click();
  const expenseDialog = page.getByRole("dialog", { name: "Auslage erfassen" });
  await expenseDialog.getByLabel("Teilnehmer").selectOption({ label: "Marie Curie" });
  await expenseDialog.getByLabel("Kategorie").selectOption({ label: "Verbrauchsmaterial" });
  await expenseDialog.getByLabel("Beschreibung").fill("Stifte");
  await expenseDialog.getByLabel("Betrag").fill("15.50");
  await expenseDialog.getByLabel("Zahlungsdatum").fill("2026-07-01");
  await expenseDialog.getByRole("button", { name: "Speichern" }).click();

  await expect(page.getByText("Auslage wurde gespeichert.")).toBeVisible();
});

test("Export flow: downloading CSV and XLSX returns 200 without deep parsing", async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "Sommerlager Export");
  await createParticipant(page, "Marie", "Curie");

  await page.getByRole("link", { name: "Fliegerlager-Abrechnung" }).click();
  await page.getByText("Sommerlager Export").click();

  await openCampGroup(page, "reports");
  const downloads = page.locator(".camp-task-nav").getByRole("link", { name: "Downloads", exact: true });
  await expect(downloads).toBeVisible();
  await downloads.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Downloads", exact: true })).toBeVisible();

  const csvLink = page.getByRole("link", { name: "Abrechnung als CSV herunterladen" });
  const csvHref = await csvLink.getAttribute("href");
  const csvResponse = await page.request.get(csvHref);
  expect(csvResponse.ok()).toBeTruthy();
  expect(csvResponse.headers()['content-disposition']).toContain('.csv');

  const xlsxLink = page.getByRole("link", { name: "Arbeitsmappe herunterladen", exact: true });
  const xlsxHref = await xlsxLink.getAttribute("href");
  const xlsxResponse = await page.request.get(xlsxHref);
  expect(xlsxResponse.ok()).toBeTruthy();
  expect(xlsxResponse.headers()['content-disposition']).toContain('.xlsx');
});

test("Role flow: editor cannot see admin functions", { tag: "@cross-browser" }, async ({ page }) => {
  await setupFirstAdmin(page);

  await page.locator(".admin-topbar .admin-global-menu > summary").click();
  await page.locator("#admin-sidebar-items").getByRole("link", { name: "Nutzer", exact: true }).click();
  await page.getByRole("link", { name: "Nutzer anlegen" }).click();
  await page.getByLabel("Benutzername").fill("editor");
  await page.getByLabel("E-Mail").fill("editor@example.test");
  await page.getByLabel("Rolle").selectOption("Bearbeiter");
  await page.locator("#id_password1").fill("editor-pass-123");
  await page.locator("#id_password2").fill("editor-pass-123");
  await page.getByRole("button", { name: "Speichern" }).click();

  await logout(page);

  await page.goto("/login/");
  await page.locator("#id_username").fill("editor@example.test");
  await page.locator("#id_password").fill("editor-pass-123");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();

  await expect(page.getByRole("link", { name: "Lager anlegen" })).toBeHidden();
  await expect(page.getByRole("link", { name: "Nutzer", exact: true })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "E-Mail", exact: true })).toHaveCount(0);
});

test("Admin configures SMTP and manually confirms exact information recipients", async ({ page }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);

  await setupFirstAdmin(page);
  await page.locator(".admin-topbar .admin-global-menu > summary").click();
  await page.locator("#admin-sidebar-items").getByRole("link", { name: "E-Mail", exact: true }).click();
  await expect(page.getByRole("heading", { name: "E-Mail & SMTP" })).toBeVisible();
  await page.getByLabel("E-Mail-Versand aktivieren").check();
  await page.getByLabel("SMTP-Host").fill("smtp.example.test");
  await page.getByLabel("SMTP-Benutzername").fill("mailer");
  await page.getByLabel("SMTP-Passwort").fill("browser-test-secret");
  await page.getByLabel("Absendername").fill("Fliegerlager");
  await page.getByLabel("Absenderadresse").fill("lager@example.test");
  await page.getByRole("button", { name: "Einstellungen speichern" }).click();
  await expect(page.getByText("E-Mail-Einstellungen wurden gespeichert.")).toBeVisible();
  await expect(page.getByLabel("SMTP-Passwort")).toHaveValue("");
  await assertNoUnexpectedOverflow(page);

  await page.getByRole("link", { name: "Fliegerlager-Abrechnung" }).click();
  const campName = await createCamp(page, "Sommerlager E-Mail");
  await createParticipant(page, "Ada", "Lovelace", "Family@example.test");
  await page.getByRole("link", { name: "Fliegerlager-Abrechnung" }).click();
  await page.getByRole("link", { name: campName, exact: true }).click();
  await page.getByRole("link", { name: "Information versenden" }).click();
  await expect(page.getByRole("heading", { name: "Information versenden" })).toBeVisible();
  await page.getByRole("radio", { name: "Nur E-Mail", exact: true }).check();
  await page.getByRole("checkbox", { name: /Ada Lovelace/ }).check();
  await page.getByLabel("Nachricht").fill("Treffpunkt ist morgen um 8 Uhr.");
  await page.getByRole("button", { name: "Versandvorschau anzeigen" }).click();
  await expect(page.getByRole("heading", { name: "Versandvorschau" })).toBeVisible();
  await expect(page.getByText("family@example.test", { exact: true })).toBeVisible();
  await expect(page.getByText("Ada Lovelace", { exact: true })).toBeVisible();
  await assertNoUnexpectedOverflow(page);

  await page.setViewportSize({ width: 430, height: 932 });
  await (await openAppearanceSwitch(page, "Dunkles Farbschema")).click();
  await page.keyboard.press("Escape");
  await assertNoUnexpectedOverflow(page);
  await page.getByRole("button", { name: "Versand verbindlich bestätigen" }).click();

  await expect(page.getByRole("heading", { name: "Information · Versandauftrag" })).toBeVisible();
  await expect(page.getByText("Ausstehend", { exact: true }).first()).toBeVisible();

  await page.getByRole("link", { name: "Zur Lagerübersicht" }).click();
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Abrechnungsläufe & Kostenstellen", exact: true }).click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Abrechnungslauf erstellen" }).click();
  await expect(page.getByRole("heading", { name: /Abrechnung .* · V1/ })).toBeVisible();
  await page.getByRole("link", { name: "Rechnungen versenden" }).click();
  await expect(page.getByRole("heading", { name: "Rechnungen versenden" })).toBeVisible();
  await page.getByRole("checkbox", { name: /Ada Lovelace/ }).check();
  await page.getByRole("button", { name: "Versandvorschau anzeigen" }).click();
  await expect(page.getByRole("heading", { name: "Versandvorschau" })).toBeVisible();
  await expect(page.getByText("family@example.test", { exact: true })).toBeVisible();
  await expect(page.getByText(/abrechnung-\d+-v1\.pdf/)).toBeVisible();
  await assertNoUnexpectedOverflow(page);
  await page.getByRole("button", { name: "Versand verbindlich bestätigen" }).click();
  await expect(page.getByRole("heading", { name: "Rechnung · Versandauftrag" })).toBeVisible();

  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("Daily shift template and kiosk shift flow", async ({ page }) => {
  test.setTimeout(60_000);
  const shiftDescription = [
    "Spülmaschine einräumen und ausräumen.",
    `Materialliste: ${"Reinigungsequipment".repeat(12)}`,
  ].join("\n");
  await setupFirstAdmin(page);
  await createCamp(page, "Sommerlager Dienste", 0, 2);
  await createParticipant(page, "Albert", "Einstein", "", "123456");

  // Create a daily shift template via Frontend
  await page.getByRole("link", { name: "Fliegerlager-Abrechnung" }).click();
  await page.getByRole("link", { name: "Sommerlager Dienste" }).click();
  await openCampGroup(page, "shifts");
  await page.getByRole("link", { name: "Dienstpläne", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Dienste & Essen heute" })).toBeVisible();
  await page.getByRole("link", { name: "Vorlagen", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Tägliche Dienstvorlagen" })).toBeVisible();
  await page.getByRole("button", { name: "Vorlage anlegen" }).click();
  await expect(page.locator("dialog#template-dialog")).toBeVisible();
  await page.getByLabel("Name / Bezeichnung").fill("Spüldienst");
  await page.getByLabel("Beschreibung / Aufgaben").fill(shiftDescription);
  await page.getByLabel("Benötigte Personen").fill("2");
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByText("Spüldienst").first()).toBeVisible();

  // Generate shifts
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "Dienste generieren" }).click();
  await expect(page.getByText("Dienste generiert")).toBeVisible();

  await logout(page);

  // Login to kiosk
  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Albert Einstein" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();

  // Go to Shifts
  await page.getByRole("link", { name: "Dienstplan" }).click();
  await expect(page.getByRole("heading", { name: "Dienstplan" })).toBeVisible();

  // This camp has no mandatory shifts. Voluntary shifts are still available.
  const progress = page.getByRole("region", { name: "Dein Fortschritt" });
  await expect(progress.getByText("Für dich sind keine Pflichtdienste vorgesehen.")).toBeVisible();

  // Every shift exposes its own description through the native kiosk help dialog.
  const shiftInfoButton = page.getByRole("button", { name: "Informationen zu Spüldienst" }).first();
  await expect(shiftInfoButton).toBeVisible();
  await shiftInfoButton.click();
  const shiftInfoDialog = page.locator("dialog#kiosk-help-dialog");
  await expect(shiftInfoDialog).toBeVisible();
  await expect(shiftInfoDialog.getByRole("heading", { name: "Informationen zu Spüldienst" })).toBeVisible();
  const shiftInfoContent = shiftInfoDialog.locator(".kiosk-dialog-help");
  await expect(shiftInfoContent).toHaveText(shiftDescription);
  await expect(shiftInfoContent).toHaveCSS("white-space", "pre-wrap");
  await expect(shiftInfoContent).toHaveJSProperty("innerText", shiftDescription);
  await page.keyboard.press("Escape");
  await expect(shiftInfoDialog).toBeHidden();
  await expect(shiftInfoButton).toBeFocused();

  // Sign up for a shift
  await page.getByRole("button", { name: "Eintragen" }).first().click();
  await expect(page.getByText("Du hast dich für 'Spüldienst' eingetragen.")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  // Mobile shift pages expose appearance settings through the More menu.
  await page.getByRole("link", { name: "Mehr", exact: true }).click();
  const kioskMenu = page.locator("#kiosk-menu-dialog");
  await expect(kioskMenu).toBeVisible();
  await kioskMenu.getByRole("switch", { name: "Dunkles Farbschema", exact: true }).click();
  await page.keyboard.press("Escape");
  await expect(kioskMenu).toBeHidden();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByRole("link", { name: "Dienste", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Dienstplan" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await assertNoUnexpectedOverflow(page);
  await shiftInfoButton.click();
  await expect(shiftInfoDialog).toBeVisible();
  await expect(shiftInfoContent).toHaveText(shiftDescription);
  await expect(shiftInfoContent).toHaveJSProperty("innerText", shiftDescription);
  const helpContentWidth = await shiftInfoContent.evaluate((element) => ({
    clientWidth: element.clientWidth,
    scrollWidth: element.scrollWidth,
  }));
  expect(helpContentWidth.scrollWidth).toBeLessThanOrEqual(helpContentWidth.clientWidth + 1);
  const dialogBounds = await shiftInfoDialog.boundingBox();
  expect(dialogBounds).not.toBeNull();
  expect(dialogBounds.x).toBeGreaterThanOrEqual(0);
  expect(dialogBounds.y).toBeGreaterThanOrEqual(0);
  expect(dialogBounds.x + dialogBounds.width).toBeLessThanOrEqual(391);
  expect(dialogBounds.y + dialogBounds.height).toBeLessThanOrEqual(845);
  await page.keyboard.press("Escape");
  await expect(shiftInfoDialog).toBeHidden();
  await expect(shiftInfoButton).toBeFocused();
  await page.setViewportSize({ width: 1280, height: 800 });

  // "Austragen" should not exist, only "Zum Tausch anbieten"
  await expect(page.getByRole("button", { name: "Austragen" })).toBeHidden();
  await page.getByRole("button", { name: "Zum Tausch anbieten" }).first().click();
  await expect(page.getByText("wird nun zum Tausch angeboten.")).toBeVisible();

  // The shift should now be in the "Meine übernommenen Dienste" and have "Angebot zurückziehen"
  await expect(page.getByRole("button", { name: "Angebot zurückziehen" })).toBeVisible();

  await page.getByRole("link", { name: "Zurück" }).click();
  await page.getByRole("button", { name: "Abmelden" }).first().click();
});

test("Layout has no unexpected overflow across all admin viewports", async ({ page }) => {
  const [initialViewport] = VIEWPORTS;
  await page.setViewportSize({ width: initialViewport.width, height: initialViewport.height });
  await setupFirstAdmin(page);
  await createCamp(page);
  const campUrl = page.url();

  for (const viewport of VIEWPORTS) {
    await test.step(viewport.name, async () => {
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      // Reopen the overview to reset focus, scroll, and navigation state for this size.
      await page.goto(campUrl);
      await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
      await assertNoUnexpectedOverflow(page);

      await page.locator('[data-kpi="people"]').click();
      await page.getByRole("link", { name: "Teilnehmer anlegen" }).click();
      await expect(page.getByRole("heading", { name: "Teilnehmer anlegen" })).toBeVisible();
      await assertNoUnexpectedOverflow(page);
    });
  }
});

for (const viewport of [
  { name: "mobile portrait", width: 430, height: 932 },
  { name: "mobile landscape", width: 932, height: 430 },
]) {
  test(`Kiosk meal and drink layout has no overflow in ${viewport.name}`, { tag: "@cross-browser" }, async ({ page }, testInfo) => {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    const portrait = viewport.name === "mobile portrait";
    const firstName = portrait ? "MobilePortrait" : "MobileLandscape";
    const lastName = "ExtremLangerUngetrennterTeilnehmername";
    const participantName = `${firstName} ${lastName}`;
    await openSeededKioskScenario(page, testInfo, "Sommerlager Kiosk Mobile", portrait ? "786413" : "786414", {
      firstName, lastName,
    });

    await expect(page.getByRole("heading", { name: "Getränk buchen" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Verpflegung buchen" })).toBeVisible();
    const participantHeading = page.getByRole("heading", { name: participantName, exact: true });
    await expect(participantHeading).toBeVisible();
    if (viewport.name === "mobile portrait") {
      for (const width of [320, viewport.width]) {
        await page.setViewportSize({ width, height: viewport.height });
        expect(await participantHeading.evaluate(heading =>
          heading.scrollWidth <= heading.clientWidth && heading.scrollHeight <= heading.clientHeight
        )).toBe(true);
        await assertNoUnexpectedOverflow(page);
        const documents = page.locator(".kiosk-document-strip");
        const documentsToggle = documents.locator(":scope > summary");
        await documentsToggle.press("Enter");
        await expect(documents.getByRole("link", { name: "Aktuelle Live-Abrechnung (PDF)" })).toBeVisible();
        await assertNoUnexpectedOverflow(page);
        await documentsToggle.press("Enter");
        await expect(documents).not.toHaveAttribute("open", "");
      }
    }

    if (viewport.name === "mobile portrait") {
      // In mobile portrait, use the bottom navigation to open the Essen menu
      const bottomNav = page.locator(".kiosk-mobile-bottom-nav");
      await bottomNav.getByRole("link", { name: "Essen" }).click({ force: true });
      await expect(page.locator("dialog#meal-calendar-dialog")).toBeVisible();
      await page.locator("dialog#meal-calendar-dialog").getByRole("button", { name: "Essen buchen" }).click();
    } else {
      // In mobile landscape, bottom nav is hidden, grid is visible. Open via food card button.
      await page.getByRole("button", { name: /Abendessen (?:heute|\(Kalender\))/ }).click();
      await expect(page.locator("dialog#meal-calendar-dialog")).toBeVisible();
      await page.locator("dialog#meal-calendar-dialog").getByRole("button", { name: "Essen buchen" }).click();
    }
    await expect(page.locator("dialog#meal-dialog")).toBeVisible();
    await assertNoUnexpectedOverflow(page);
  });
}

test("Admin can batch delete and restore booking charges via table checkboxes", async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "Batch-Lager");
  const serviceDate = dateInputValue(addDays(new Date(), 2));

  await openCampNavigation(page);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Preise verwalten" }).first().click();
  await page.getByRole("button", { name: "Getränk anlegen" }).click();
  const priceDialog = page.locator("dialog#price-rule-dialog");
  await priceDialog.getByLabel("Name / Bezeichnung").fill("Cola");
  await priceDialog.getByLabel("Einzelpreis (EUR)").fill("2.50");
  await priceDialog.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Preisregel wurde gespeichert.");
  await page.getByRole("link", { name: "Zurück zum Lager" }).click();

  await createParticipant(page, "Batch", "Tester");
  await page.locator(".participant-section-cards").getByRole("link", { name: /^Buchungen/ }).click();

  // Add 2 manual charges
  const manualChargeDialog = page.getByRole("dialog", { name: "Manuelle Buchung" });

  await page.getByRole("button", { name: "Buchung hinzufügen" }).click();
  await manualChargeDialog.getByLabel("Preisregel auswählen").selectOption({ index: 0 });
  await manualChargeDialog.getByLabel("Leistungsdatum").fill(serviceDate);
  await manualChargeDialog.getByLabel("Notiz (optional)").fill("Batch Pos 1");
  await manualChargeDialog.getByRole("button", { name: "Buchen" }).click();

  await page.getByRole("button", { name: "Buchung hinzufügen" }).click();
  await manualChargeDialog.getByLabel("Preisregel auswählen").selectOption({ index: 0 });
  await manualChargeDialog.getByLabel("Leistungsdatum").fill(serviceDate);
  await manualChargeDialog.getByLabel("Notiz (optional)").fill("Batch Pos 2");
  await manualChargeDialog.getByRole("button", { name: "Buchen" }).click();

  const chargeCell1 = page.locator('td[data-label="Beschreibung"]').filter({ hasText: "Batch Pos 1" });
  const chargeCell2 = page.locator('td[data-label="Beschreibung"]').filter({ hasText: "Batch Pos 2" });

  await expect(chargeCell1).toBeVisible();
  await expect(chargeCell2).toBeVisible();

  // Select all via header checkbox
  const selectAllCharges = page.locator("#select-all-charges");
  await selectAllCharges.check();

  const batchDeleteBtn = page.locator("#btn-batch-delete-charges");
  await expect(batchDeleteBtn).toBeEnabled();
  await expect(page.locator("#selected-charges-count")).toHaveText("2");

  // Accept confirm dialog and click batch delete
  page.once("dialog", (dialog) => dialog.accept());
  await batchDeleteBtn.click();

  await expect(page.getByText("2 Buchung(en) wurden gelöscht")).toBeVisible();
  await expect(chargeCell1).toHaveCount(0);
  await expect(chargeCell2).toHaveCount(0);

  // Select all audit logs via header checkbox and batch restore
  await openCampGroup(page, "participants");
  await page.locator("[data-person-navigation]").getByRole("link", { name: "Änderungsprotokoll" }).click();
  const selectAllAudit = page.locator("#select-all-audit-logs");
  await selectAllAudit.check();

  const batchRestoreBtn = page.locator("#btn-batch-restore-audit");
  await expect(batchRestoreBtn).toBeEnabled();
  await expect(page.locator("#selected-audit-count")).toHaveText("2");

  page.once("dialog", (dialog) => dialog.accept());
  await batchRestoreBtn.click();

  await expect(page.getByText("2 Buchung(en) wurden wiederhergestellt")).toBeVisible();
  await page.locator("[data-person-navigation]").getByRole("link", { name: /^Buchungen/ }).click();
  await expect(chargeCell1).toBeVisible();
  await expect(chargeCell2).toBeVisible();
});

test("Admin participant profile edits inline and preserves the profile section", async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "Profil inline");
  await createParticipant(page, "Ada", "Lovelace", "ada@example.test");
  await page.locator(".participant-section-cards").getByRole("link", { name: /Stammdaten und Aufenthalt/ }).click();
  await expect(page).toHaveURL(/\?section=profile$/);
  const profile = page.locator("#participant-profile");
  const edit = profile.getByRole("link", { name: "Bearbeiten", exact: true });
  const cancel = profile.getByRole("link", { name: "Abbrechen" });
  const save = profile.getByRole("button", { name: "Speichern" });
  const phone = profile.getByLabel("Telefon");
  const email = profile.getByLabel("E-Mail-Adresse");
  const profileUrl = page.url();

  for (const viewport of [
    { width: 1280, height: 800 },
    { width: 844, height: 390 },
    { width: 390, height: 844 },
  ]) {
    await page.setViewportSize(viewport);
    await expect(phone).toBeHidden();
    await edit.press("Enter");
    await expect(email).toBeFocused();
    await expect(page).toHaveURL(profileUrl);
    for (const label of ["Telefon", "Geburtsdatum", "PLZ", "Geschlecht", "Anreise", "Abreise"]) {
      await expect(profile.getByLabel(label)).toBeVisible();
    }
    await expect(profile.getByLabel("Vorname")).toHaveCount(0);
    await expect(profile.getByLabel("Nachname")).toHaveCount(0);
    await assertNoUnexpectedOverflow(page);
    expect(await profile.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);

    const previous = await phone.inputValue();
    await phone.fill("0201 555");
    await cancel.click();
    await expect(edit).toBeFocused();
    await expect(phone).toBeHidden();
    await edit.click();
    await expect(phone).toHaveValue(previous);
    const number = "0201 " + viewport.width;
    await phone.fill(number);
    await email.fill("ada.updated@example.test");
    await save.click();
    await expect(profile.getByText(number, { exact: true })).toBeVisible();
    await expect(profile.getByText("ada.updated@example.test", { exact: true })).toBeVisible();
    await expect(page).toHaveURL(profileUrl);
  }

  await edit.click();
  await profile.getByLabel("Anreise").fill("2026-07-12");
  await profile.getByLabel("Abreise").fill("2026-07-10");
  await save.click();
  const departure = profile.getByLabel("Abreise");
  await expect(departure).toHaveAttribute("aria-invalid", "true");
  await expect(departure).toBeFocused();
  await expect(departure).toHaveValue("2026-07-10");
  const error = profile.getByText("Die Abreise muss nach der Anreise liegen.");
  await expect(error).toBeVisible();
  await expect(page.locator(".admin-bottom-nav")).toBeVisible();
  await expect.poll(() => error.evaluate(el =>
    el.getBoundingClientRect().bottom <= document.querySelector(".admin-bottom-nav").getBoundingClientRect().top
  )).toBe(true);
  await cancel.click();
  await expect(edit).toBeVisible();
  await expect(page).toHaveURL(profileUrl);
});

test("Price rule checkbox and radio labels are touch-sized in portrait and landscape", async ({ page }) => {
  await setupFirstAdmin(page);
  await createCamp(page, "Touchziel-Preisregel");
  await openCampNavigation(page);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Preise verwalten" }).first().click();
  const priceManageUrl = page.url();
  const priceRuleUrl = priceManageUrl.replace(/\/prices\/?$/, "/prices/new/");

  for (const viewport of [
    { name: "portrait", width: 390, height: 844 },
    { name: "landscape", width: 844, height: 390 },
  ]) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });

    const assertTouchTarget = async (locator, description) => {
      await expect(locator, `${viewport.name}: ${description} is visible`).toBeVisible();
      expectMinimumTouchSize(await locator.boundingBox(), `${viewport.name}: ${description}`);
    };

    await page.goto(priceManageUrl);
    await assertTouchTarget(await openAppearanceSwitch(page, "Dunkles Farbschema"), "theme toggle");
    await page.keyboard.press("Escape");
    await assertTouchTarget(page.getByRole("button", { name: "Einzelpreis anlegen" }), "action button");
    await page.getByRole("button", { name: "Einzelpreis anlegen" }).click();
    const priceDialog = page.locator("#price-rule-dialog");
    await expect(priceDialog).toBeVisible();
    await assertTouchTarget(priceDialog.getByRole("button", { name: "Schließen" }), "dialog close");
    await priceDialog.getByRole("button", { name: "Schließen" }).click();

    await page.goto(priceRuleUrl);
    await expect(page.getByRole("heading", { name: "Preisregel anlegen" })).toBeVisible();
    await assertTouchTarget(page.locator("#id_name"), "text input");
    await assertTouchTarget(page.locator("#id_meal_type"), "select");

    const controls = [page.locator("#id_applies_to_children"), page.locator('input[name="kind"]').first()];
    for (const control of controls) {
      await expect(control, `${viewport.name}: input is visible`).toBeVisible();
      const id = await control.getAttribute("id");
      const label = page.locator(`label[for="${id}"]`);
      await expect(label, `${viewport.name}: label for ${id} is visible`).toBeVisible();

      expectMinimumTouchSize(await control.boundingBox(), `${viewport.name}: ${id} input`);
      expectMinimumTouchSize(await label.boundingBox(), `${viewport.name}: ${id} label`);

      await control.focus();
      await expect(control).toBeFocused();
      expect(await control.evaluate((element) => getComputedStyle(element).outlineStyle)).not.toBe("none");
    }

    await page.emulateMedia({ colorScheme: "dark" });
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await assertNoUnexpectedOverflow(page);
    await page.emulateMedia({ colorScheme: "light" });
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    await assertNoUnexpectedOverflow(page);
  }
});

test("Login rate limiting blocks user after repeated failed attempts", async ({ page }, testInfo) => {
  await setupFirstAdmin(page);
  await logout(page);

  await page.goto("/login/");
  await expect(page.getByRole("heading", { name: "CampTower" })).toBeVisible();

  // Submit 5 failed password attempts
  for (let i = 0; i < 5; i++) {
    await page.locator("#id_username").fill("admin");
    await page.locator("#id_password").fill("wrong-password");
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
    await expect(page.locator("#id_password")).toBeEmpty();
  }

  // 6th attempt should show rate limit error message
  await page.locator("#id_username").fill("admin");
  await page.locator("#id_password").fill("wrong-password");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();

  await expect(page.getByText("Zu viele Fehlversuche. Bitte versuche es in fünf Minuten erneut.")).toBeVisible();

  // Clear rate limits so we don't break subsequent tests on the same IP
  runDjangoShell(testInfo.workerIndex, "from billing.models import LoginAttempt; LoginAttempt.objects.all().delete()");
});

test("Admin can unlock participant PIN timeout after kiosk lockout", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await setupFirstAdmin(page);
  const campName = await createCamp(page, "PIN Unlock Camp");
  await createParticipant(page, "Lockout", "Test", "", "432187");
  const participantUrl = page.url();
  await logout(page);

  // Model earlier account failures separately from this kiosk's per-source limit.
  runDjangoShell(testInfo.workerIndex, `
import os
from billing.models import ParticipantPin

pin = ParticipantPin.objects.get(participant__camp__name=os.environ["E2E_CAMP_NAME"])
pin.failed_attempts = pin.MAX_FAILED_ATTEMPTS - 2
pin.save(update_fields=["failed_attempts"])
`, { E2E_CAMP_NAME: campName });

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Lockout Test" });
  const pinField = page.getByLabel("PIN:", { exact: true });
  const signIn = page.getByRole("button", { name: "Anmelden", exact: true });

  await pinField.fill("9999");
  await signIn.click();
  await expect(page.getByText("Teilnehmer oder PIN ist ungültig.")).toBeVisible();
  await expect(pinField).toBeFocused();
  await expect(pinField).toHaveAccessibleDescription("Teilnehmer oder PIN ist ungültig.");

  // The account lock takes effect on the attempt that reaches the threshold.
  await pinField.fill("9999");
  await signIn.click();
  await expect(page.getByText("Zu viele Fehlversuche. Bitte warte fünf Minuten und versuche es erneut.")).toBeVisible();
  await expect(pinField).not.toHaveAttribute("aria-describedby", "kiosk-pin-login-errors");

  // Admin logs in and unlocks participant
  await loginAsAdmin(page);
  await page.goto(participantUrl);
  await page.locator(".participant-more-actions > summary").click();
  await expect(page.getByRole("button", { name: "Timeout zurücksetzen" })).toBeVisible();
  await page.getByRole("button", { name: "Timeout zurücksetzen" }).click();
  await expect(page.getByText("Timeout wurde zurückgesetzt.")).toBeVisible();
  await logout(page);

  // Kiosk PIN login succeeds with correct PIN now
  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Lockout Test" });
  await pinField.fill("432187");
  await signIn.click();
  await expect(page).toHaveURL(/\/kiosk\/$/);
  await expect(page.getByRole("button", { name: "Abmelden", exact: true })).toBeVisible();
});

test("Mobile Kiosk: summary invoice dialog and archived settlements do not overflow viewport and are scrollable", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 667 });
  await setupFirstAdmin(page);
  await createCamp(page, "Rechnung Mobile Camp", 0, 4);
  await createParticipant(page, "Invoice", "Tester", "", "123456");
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Invoice Tester" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/.*\/kiosk\//);

  // Open summary invoice dialog
  await page.getByRole("button", { name: "Details öffnen" }).click();
  const summaryDialog = page.locator("dialog#summary-dialog");
  await expect(summaryDialog).toBeVisible();

  // Verify no horizontal overflow beyond viewport
  const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  const clientWidth = await page.evaluate(() => document.documentElement.clientWidth);
  expect(scrollWidth).toBeLessThanOrEqual(clientWidth);

  // Verify dialog is constrained in height
  const dialogBox = await summaryDialog.boundingBox();
  expect(dialogBox.height).toBeLessThanOrEqual(667);
});

test("Mobile Kiosk: partner authorization text does not overflow container on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 667 });
  await setupFirstAdmin(page);
  const campName = await createCamp(page, "Partner Mobile Camp", 0, 4);
  const campUrl = page.url();
  await createParticipant(page, "Alice", "Partner", "", "123456");
  await page.goto(campUrl);
  await createParticipant(page, "Bob", "Partner", "", "567812");

  // Invite Bob from Alice
  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Alice Partner" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/.*\/kiosk\//);
  await page.goto("/kiosk/partners/");
  await page.locator("select[name='link-participant']").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Partner einladen" }).click();
  await page.getByRole("button", { name: "Abmelden" }).first().click();

  // Login Bob to see pending invitation
  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Bob Partner" });
  await page.getByLabel("PIN:", { exact: true }).fill("567812");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/.*\/kiosk\//);

  await page.goto("/kiosk/partners/");
  const authScope = page.locator(".kiosk-partner-authorization").first();
  await expect(authScope).toBeVisible();

  // Verify container bounds and no horizontal overflow out of screen
  const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  const clientWidth = await page.evaluate(() => document.documentElement.clientWidth);
  expect(scrollWidth).toBeLessThanOrEqual(clientWidth);

  // Accept invitation
  await page.getByRole("button", { name: "Annehmen" }).click();
  await expect(page.getByRole("button", { name: "Vollmacht widerrufen" })).toBeVisible();

  // Verify accepted state overflow
  const acceptedScroll = await page.evaluate(() => document.documentElement.scrollWidth);
  const acceptedClient = await page.evaluate(() => document.documentElement.clientWidth);
  expect(acceptedScroll).toBeLessThanOrEqual(acceptedClient);
});

test("Mobile Kiosk: check-in date selection does not overflow container on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 667 });
  await setupFirstAdmin(page);
  await createCamp(page, "Checkin Mobile Camp", 0, 4);
  await createParticipant(page, "Checkin", "Tester", "", "123456");
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Checkin Tester" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/.*\/kiosk\//);

  await page.getByRole("button", { name: "Eintragen" }).click();
  const checkinDialog = page.locator("dialog#checkin-dialog");
  await expect(checkinDialog).toBeVisible();

  // Verify check-in target row and date inputs do not exceed container width on mobile
  const targetRow = page.locator(".target-row--checkin").first();
  await expect(targetRow).toBeVisible();
  const dateInput = page.locator("#checkin-dialog input[type='date']").first();
  await expect(dateInput).toBeVisible();
  const inputBox = await dateInput.boundingBox();
  const containerBox = await targetRow.boundingBox();
  expect(inputBox.x + inputBox.width).toBeLessThanOrEqual(containerBox.x + containerBox.width + 2);

  const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  const clientWidth = await page.evaluate(() => document.documentElement.clientWidth);
  expect(scrollWidth).toBeLessThanOrEqual(clientWidth);
});

test("Mobile Kiosk: checkmark for completed shifts is not horizontally distorted on mobile", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 375, height: 667 });
  await setupFirstAdmin(page);
  const campName = await createCamp(page, "Shifts Mobile Camp", 0, 4);
  await createParticipant(page, "Shift", "Master", "", "123456");
  // A positive target must be met before the completion icon can appear.
  runDjangoShell(testInfo.workerIndex, `
import os
from decimal import Decimal
from billing.models import Camp, Shift

camp = Camp.objects.get(name=os.environ["E2E_CAMP_NAME"])
camp.shift_ratio_per_night = Decimal("0.5000")
camp.save(update_fields=["shift_ratio_per_night"])
participant = camp.participants.get(first_name="Shift", last_name="Master")
participant.booked_nights = 2
participant.save(update_fields=["booked_nights"])
Shift.objects.create(camp=camp, name="Testdienst", date=camp.starts_on)
`, { E2E_CAMP_NAME: campName });
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Shift Master" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/.*\/kiosk\//);

  await page.goto("/kiosk/shifts/");
  const progress = page.getByRole("region", { name: "Dein Fortschritt" });
  await expect(progress).toContainText("0 von 1 Pflichtdiensten");
  await page.getByRole("button", { name: "Eintragen", exact: true }).click();
  await expect(progress).toContainText("Super! Du hast alle Pflichtdienste übernommen.");
  const checkIcon = progress.locator(".shift-progress__check");
  await expect(checkIcon).toBeVisible();

  // Assert checkmark circle is perfectly 1:1 ratio and not squished horizontally
  const checkBox = await checkIcon.boundingBox();
  expect(Math.abs(checkBox.width - checkBox.height)).toBeLessThan(0.5);
  expect(Math.round(checkBox.width)).toBe(32);
});

test("Mobile Kiosk: fixed bottom navigation bar is present and functional on mobile", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 667 });
  await setupFirstAdmin(page);
  await createCamp(page, "Bottom Nav Mobile Camp", 0, 4);
  await createParticipant(page, "Nav", "Tester", "", "123456");
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Nav Tester" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/.*\/kiosk\//);

  const bottomNav = page.locator(".kiosk-mobile-bottom-nav");
  await expect(bottomNav).toBeVisible();

  await page.evaluate(() => {
    document.documentElement.style.setProperty("--test-safe-area-bottom", "34px");
    document.documentElement.style.setProperty("--test-safe-area-left", "0px");
    document.documentElement.style.setProperty("--test-safe-area-right", "0px");
    document.documentElement.style.setProperty("--mobile-safe-area-bottom", "var(--test-safe-area-bottom)");
    document.documentElement.style.setProperty("--mobile-safe-area-left", "var(--test-safe-area-left)");
    document.documentElement.style.setProperty("--mobile-safe-area-right", "var(--test-safe-area-right)");
  });

  // Verify fixed position at bottom
  const position = await bottomNav.evaluate((el) => window.getComputedStyle(el).position);
  expect(position).toBe("fixed");

  const bottomSpacing = await bottomNav.evaluate((el) => {
    const styles = window.getComputedStyle(el);
    const bounds = el.getBoundingClientRect();
    const safeArea = Number.parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--test-safe-area-bottom"));
    return {
      paddingBottom: Number.parseFloat(styles.paddingBottom),
      bottom: bounds.bottom,
      safeArea,
      viewportHeight: window.innerHeight,
      items: [...el.querySelectorAll(".kiosk-mobile-bottom-nav__item")].map((item) => {
        const itemBounds = item.getBoundingClientRect();
        return { width: itemBounds.width, height: itemBounds.height, bottom: itemBounds.bottom };
      }),
    };
  });
  expect(bottomSpacing.bottom).toBe(bottomSpacing.viewportHeight);
  for (const item of bottomSpacing.items) {
    expect(item.width).toBeGreaterThanOrEqual(44);
    expect(item.height).toBeGreaterThanOrEqual(44);
    expect(item.bottom).toBeLessThanOrEqual(bottomSpacing.viewportHeight - bottomSpacing.safeArea);
  }

  const topNav = page.locator(".kiosk-live-header .kiosk-nav");
  await expect(topNav.getByRole("button", { name: "Abmelden" })).toBeVisible();
  await expect(topNav.getByRole("button", { name: "Weitere Bereiche öffnen" })).toBeHidden();

  // Verify navigation items exist
  await expect(bottomNav.getByRole("link", { name: "Kiosk" })).toBeVisible();
  await expect(bottomNav.getByRole("link", { name: "Dienste" })).toBeVisible();
  await expect(bottomNav.getByRole("link", { name: "Essen" })).toBeVisible();
  await expect(bottomNav.getByRole("link", { name: "Mehr" })).toBeVisible();
  await expect(bottomNav.getByRole("button", { name: "Abmelden" })).toHaveCount(0);
  await expect(page.locator('a[href="/kiosk/shifts/"]:visible')).toHaveCount(1);

  // Test toggling the "Mehr" menu
  const mehrButton = bottomNav.getByRole("link", { name: "Mehr" });
  await mehrButton.click();
  const menuDialog = page.locator("dialog#kiosk-menu-dialog");
  await expect(menuDialog).toBeVisible();

  const menuBox = await menuDialog.boundingBox();
  expect(menuBox.y).toBeGreaterThanOrEqual(0);
  expect(menuBox.y + menuBox.height).toBeLessThanOrEqual(844);
  const menuHeading = await menuDialog.getByRole("heading", { name: "Weitere Bereiche" }).boundingBox();
  const menuClose = await menuDialog.getByRole("button", { name: "Schließen" }).boundingBox();
  expect(menuClose.x).toBeGreaterThanOrEqual(menuHeading.x + menuHeading.width);
  expect(menuClose.y).toBeLessThanOrEqual(menuHeading.y);
  expect(await menuDialog.locator(".kiosk-menu__item small:visible").evaluateAll(descriptions =>
    descriptions.every(description => description.getBoundingClientRect().bottom <=
      description.closest(".kiosk-menu__item").getBoundingClientRect().bottom)
  )).toBe(true);
  const backdropY = menuBox.y + 12;
  await page.mouse.move(menuHeading.x + 8, menuHeading.y + 8);
  await page.mouse.down();
  await page.mouse.move(2, backdropY, { steps: 10 });
  await page.mouse.up();
  await expect(menuDialog).toBeVisible();
  await page.mouse.click(2, backdropY);
  await expect(menuDialog).not.toBeVisible();
  await expect(mehrButton).toBeFocused();
  await expect(page.locator("#meal-calendar-dialog")).toBeHidden();
  await mehrButton.click();
  await menuDialog.getByRole("button", { name: "Schließen" }).click();
  await expect(menuDialog).not.toBeVisible();
  await expect(mehrButton).toBeFocused();

  const essenButton = bottomNav.getByRole("link", { name: "Essen" });
  await essenButton.click();
  const mealDialog = page.locator("dialog#meal-calendar-dialog");
  await expect(mealDialog).toBeVisible();
  await mealDialog.getByRole("button", { name: "Schließen" }).click();
  await expect(mealDialog).not.toBeVisible();
});

test("Issues #417/#461/#505/#506: Admin attendance matrix/export and accessible kiosk profile layout", async ({ browser, baseURL }) => {
  test.slow();
  const context = await browser.newContext({ baseURL, locale: "de-DE", serviceWorkers: "block" });
  const page = await context.newPage();
  await setupFirstAdmin(page);
  const campName = await createCamp(page, "Anwesenheit Profile", 0, 4);
  await createParticipant(page, "Marie", "Curie", "marie@example.test", "864297");

  const arrivalDate = dateInputValue(new Date());
  const departureDate = dateInputValue(addDays(new Date(), 3));
  await page.getByRole("link", { name: "Teilnehmer bearbeiten" }).click();
  await page.getByLabel("Anreise").fill(arrivalDate);
  await page.getByLabel("Abreise").fill(departureDate);
  await page.locator('input[name="birth_date"]').fill("1990-01-02");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: "Marie Curie" })).toBeVisible();
  await page.locator(".participant-section-cards").getByRole("link", { name: /^Anwesenheit/ }).click();
  await expect(page).toHaveURL(/\?section=attendance$/);
  await expect(page.locator("#attendance-title")).toHaveText("Tägliche Anwesenheit");
  const originalViewport = page.viewportSize();
  const participantAttendance = page.locator(".attendance-person-card").filter({ hasText: "Marie Curie" });
  await expect(participantAttendance).toBeVisible();
  const personSearch = page.getByRole("searchbox", { name: /Person, Status oder Kommentar/ });
  await personSearch.fill("Kein Treffer");
  await expect(participantAttendance).toBeHidden();
  await expect(page.locator(".attendance-search [role=status]")).toHaveText("Keine passende Person gefunden.");
  await personSearch.fill("Curie");
  await expect(participantAttendance).toBeVisible();
  const participantDays = participantAttendance.locator(".attendance-night[data-status]");
  await expect(participantDays.first()).toContainText(/Anwesend|Abwesend|Außerhalb des Aufenthalts/);
  await expect(participantAttendance).toContainText(/\d{2}\.\d{2}\.\d{4}/);
  for (const viewport of [{ width: 1280, height: 800 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    expect(await participantAttendance.locator(".attendance-nights").evaluate((grid) =>
      getComputedStyle(grid).gridTemplateColumns.split(" ").length
    )).toBe(7);
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `${viewport.width}px participant attendance overflow`)
      .toBeLessThanOrEqual(viewport.width + 1);
  }
  await page.setViewportSize(originalViewport);

  await page.getByRole("link", { name: "Fliegerlager-Abrechnung" }).click();
  await page.getByRole("link", { name: campName, exact: true }).click();

  await openCampGroup(page, "reports");
  await page.locator('#admin-sidebar-items').getByRole("link", { name: "Downloads", exact: true }).click();
  const xlsxLink = page.getByRole("link", { name: "Anwesenheit als Arbeitsmappe herunterladen" });
  await expect(xlsxLink).toBeVisible();
  const xlsxResponsePromise = page.waitForResponse(
    (response) => response.url().includes("/attendance/export.xlsx") && response.status() === 200,
  );
  await xlsxLink.click();
  const xlsxResponse = await xlsxResponsePromise;
  expect(xlsxResponse.headers()["content-type"]).toContain("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
  expect(xlsxResponse.headers()["content-disposition"]).toContain(".xlsx");

  await openCampGroup(page, "participants");
  await page.getByRole("link", { name: "Anwesenheit", exact: true }).click();
  await expect(page.getByRole("heading", { name: `Anwesenheit: ${campName}` })).toBeVisible();

  const matrix = page.getByRole("region", { name: "Anwesenheitsmatrix" });
  await expect(matrix).toBeVisible();
  await expect(matrix.getByRole("table")).toBeVisible();
  await expect(page.getByText("Legende", { exact: true })).toBeVisible();
  const legend = page.locator(".attendance-legend");
  await expect(legend.locator("dt", { hasText: "Anwesend" })).toBeVisible();
  await expect(legend.locator("dt", { hasText: "Abwesend" })).toBeVisible();
  await expect(legend.locator("dt", { hasText: "Außerhalb des Aufenthalts" })).toBeVisible();

  const participantRow = matrix.getByRole("row", { name: /Marie Curie/ });
  await expect(participantRow).toBeVisible();
  expect(await participantRow.locator('[data-status="present"]').count()).toBeGreaterThan(0);
  expect(await participantRow.locator('[data-status="disabled"]').count()).toBeGreaterThan(0);
  await expect(matrix.getByRole("columnheader").first()).toHaveText("Person");
  const firstNameColumn = matrix.locator("tbody th[scope='row']").first();
  await expect(firstNameColumn).toHaveText("Marie Curie");
  expect(await firstNameColumn.evaluate((cell) => getComputedStyle(cell).position)).toBe("sticky");
  await page.setViewportSize({ width: 390, height: 844 });
  const firstNameColumnX = await firstNameColumn.evaluate((cell) => cell.getBoundingClientRect().x);
  const startOffset = await matrix.evaluate((element) => element.scrollLeft);
  await matrix.evaluate((element) => { element.scrollLeft = element.scrollWidth; });
  await expect.poll(() => matrix.evaluate((element) => element.scrollLeft)).toBeGreaterThan(startOffset);
  await expect.poll(async () => Math.abs(await firstNameColumn.evaluate((cell) => cell.getBoundingClientRect().x) - firstNameColumnX))
    .toBeLessThan(1);

  await expect(page.locator(".admin-global-menu")).not.toHaveAttribute("open", "");
  const matrixLayout = await matrix.evaluate((region) => ({
    clientWidth: region.clientWidth,
    scrollWidth: region.scrollWidth,
    tabIndex: region.tabIndex,
    pageScrollWidth: document.documentElement.scrollWidth,
    viewportWidth: document.documentElement.clientWidth,
  }));
  expect(matrixLayout.pageScrollWidth).toBeLessThanOrEqual(matrixLayout.viewportWidth + 1);
  expect(matrixLayout.scrollWidth).toBeGreaterThan(matrixLayout.clientWidth);
  expect(matrixLayout.tabIndex).toBeGreaterThanOrEqual(0);
  const totals = page.locator(".attendance-totals");
  await totals.locator("summary").press("Enter");
  await expect(totals.getByRole("table")).toBeHidden();
  await totals.locator("summary").press("Enter");
  await totals.getByRole("button", { name: /^Anwesend/ }).click();
  await expect(totals.locator("thead th").nth(1)).toHaveAttribute("aria-sort", "ascending");
  await matrix.focus();
  await expect.poll(() => matrix.evaluate((region) => document.activeElement === region)).toBe(true);

  await logout(page);
  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Marie Curie" });
  await page.getByLabel("PIN:", { exact: true }).fill("864297");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/kiosk\/$/);

  const openKioskMenu = page.getByRole("button", { name: /Weitere Bereiche öffnen/ }).or(
    page.locator(".kiosk-mobile-bottom-nav").getByRole("link", { name: "Mehr" }),
  );
  await openKioskMenu.click();
  const kioskMenu = page.locator("dialog#kiosk-menu-dialog");
  const privateProfileLink = kioskMenu.getByRole("link", { name: "Mein Profil" });
  await expect(privateProfileLink).toHaveAttribute("href", /\/kiosk\/profile\/\d+\/$/);
  await privateProfileLink.click();
  await expect(page).toHaveURL(/\/kiosk\/profile\/\d+\/$/);

  // The mobile profile shares its appearance controls with the More menu.
  for (const scheme of ["light", "dark"]) {
    await expect(page.locator(".kiosk-site-footer")).toBeHidden();
    await openKioskMenu.click();
    const themeToggle = kioskMenu.getByRole("switch", { name: "Dunkles Farbschema" });
    await expect(themeToggle).toBeVisible();
    if (await themeToggle.isChecked() !== (scheme === "dark")) await themeToggle.click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", scheme);
    await privateProfileLink.click();
    await expect(page).toHaveURL(/\/kiosk\/profile\/\d+\/$/);
    await expect(page.locator("html")).toHaveAttribute("data-theme", scheme);
    await assertKioskProfileLayout(page, 390);
  }
  const profileFields = ["first_name", "last_name", "email", "phone", "birth_date", "postal_code", "gender"];
  for (const fieldName of profileFields) {
    await expect(page.locator(`#id_${fieldName}`)).not.toHaveAttribute("aria-invalid", "true");
    await expect(page.locator(`label[for=id_${fieldName}]`)).toBeVisible();
  }
  await expect(page.locator("#id_birth_date")).toHaveAttribute("type", "date");
  await expect(page.locator("#id_birth_date")).toHaveAttribute("value", "1990-01-02");
  await expect(page.locator("#id_birth_date")).toHaveValue("1990-01-02");
  expect(await page.evaluate(() => navigator.language)).toBe("de-DE");
  expect(await page.locator("html").getAttribute("lang")).toBe("de");
  await page.locator("#id_first_name").focus();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Tab");
  const tabOrder = [];
  // The native date picker has internal tab stops that share the input's ID.
  for (let index = 0; index < profileFields.length + 6 && tabOrder.length < profileFields.length + 2; index += 1) {
    const focusState = await page.evaluate(() => {
      const element = document.activeElement;
      return {
        isControl: element.matches("input, select, button, a[href]"),
        key: element.id || element.textContent.trim(),
        outlineStyle: getComputedStyle(element).outlineStyle,
      };
    });
    if (focusState.isControl && tabOrder.at(-1) !== focusState.key) {
      tabOrder.push(focusState.key);
      expect(focusState.outlineStyle).not.toBe("none");
    }
    await page.keyboard.press("Tab");
  }
  expect(tabOrder).toEqual([
    "id_first_name",
    "id_last_name",
    "id_birth_date",
    "id_gender",
    "id_email",
    "id_phone",
    "id_postal_code",
    "Abbrechen",
    "Speichern",
  ]);

  await page.setViewportSize({ width: 1280, height: 800 });
  await assertKioskProfileLayout(page, 1280);
  await page.setViewportSize({ width: 390, height: 844 });

  await page.locator('input[name="phone"]').fill("+49 201 417");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page).toHaveURL(/\/kiosk\/$/);

  await openKioskMenu.click();
  await kioskMenu.getByRole("link", { name: "Mein Profil" }).click();
  const birthDate = page.locator('input[name="birth_date"]');
  await expect(birthDate).toHaveValue("1990-01-02");
  await birthDate.fill("2999-01-01");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(birthDate).toHaveAttribute("aria-invalid", "true");
  const describedBy = await birthDate.getAttribute("aria-describedby");
  expect(describedBy).toBeTruthy();
  for (const id of describedBy.split(/\s+/)) {
    await expect(page.locator(`#${id}`)).toBeVisible();
  }
  await expect(page.getByText("Das Geburtsdatum darf nicht in der Zukunft liegen.", { exact: true })).toBeVisible();
  const errorLayout = await page.locator("#id_birth_date_error").evaluate((error) => {
    const errorRect = error.getBoundingClientRect();
    const actionsRect = document.querySelector(".kiosk-profile-form__actions").getBoundingClientRect();
    return { errorBottom: errorRect.bottom, actionsTop: actionsRect.top };
  });
  expect(errorLayout.actionsTop - errorLayout.errorBottom).toBeGreaterThanOrEqual(12);
  await assertKioskProfileLayout(page, 390);

  await page.getByRole("button", { name: "Abmelden", exact: true }).first().click();
  await expect(page).toHaveURL(/\/kiosk\/login\/$/);
  // The central kiosk intentionally has no private mobile bottom navigation.
  // Use its desktop top navigation for the central-surface profile check.
  await page.setViewportSize({ width: 1280, height: 800 });
  await openKiosk(page, "/central/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Marie Curie" });
  await page.getByLabel("PIN:", { exact: true }).fill("864297");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/central\/kiosk\/$/);
  await page.setViewportSize({ width: 390, height: 844 });
  const centralBalance = await page.locator(".kiosk-summary-card").boundingBox();
  const centralDrinks = await page.locator('[data-kiosk-card="drinks"]').boundingBox();
  const centralFood = await page.locator('[data-kiosk-card="food"]').boundingBox();
  expect(centralBalance.y).toBeLessThan(centralDrinks.y);
  expect(centralBalance.y).toBeLessThan(centralFood.y);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.getByRole("button", { name: /Weitere Bereiche öffnen/ }).click();
  await expect(page.locator("dialog#kiosk-menu-dialog").getByRole("link", { name: "Mein Profil" })).toHaveAttribute(
    "href",
    /\/central\/kiosk\/profile\/\d+\/$/,
  );
  await context.close();
});

test("Kiosk announcements share a desktop row without squeezing the only drink", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  const campName = await setupKioskScenario(page, "Kiosk mit Hinweisen");
  runDjangoShell(testInfo.workerIndex, `
import os
from billing.models import Camp, CampAnnouncement
camp = Camp.objects.get(name=os.environ["E2E_CAMP_NAME"], is_active=True)
CampAnnouncement.objects.create(camp=camp, title="Morgenrunde", body="Wir treffen uns vor dem Lagerhaus.")
CampAnnouncement.objects.create(camp=camp, title="Trinkwasser", body="Bitte die Flaschen auffüllen.")
CampAnnouncement.objects.create(camp=camp, title="Zurückgezogen", body="Alter Hinweis", is_active=False)
`, { E2E_CAMP_NAME: campName });
  await page.reload();
  const notices = page.locator(".kiosk-announcements article");
  await expect(notices).toHaveCount(2);
  await expect(notices.first()).toContainText("Bitte die Flaschen auffüllen.");
  await expect(notices.last()).toContainText("Wir treffen uns vor dem Lagerhaus.");
  const first = await notices.first().boundingBox();
  const second = await notices.last().boundingBox();
  expect(first.y).toBe(second.y);
  expect(first.x + first.width).toBeLessThan(second.x);
  const drinks = page.getByRole("group", { name: "Getränke auswählen" });
  const drink = drinks.getByRole("button", { name: /Apfelsaft/ });
  const tile = await drink.boundingBox();
  const drinksBox = await drinks.boundingBox();
  expect(tile).not.toBeNull();
  expect(drinksBox).not.toBeNull();
  expect(Math.abs(tile.width - drinksBox.width)).toBeLessThan(0.1);
  expect(tile.y + tile.height).toBeLessThan(page.viewportSize().height / 2);
  expectMinimumTouchSize(tile, "Einzelnes Getränk");

  await page.setViewportSize({ width: 390, height: 844 });
  const balance = await page.locator(".kiosk-summary-card").boundingBox();
  const announcement = await notices.first().boundingBox();
  const mobileDrinks = await page.locator('[data-kiosk-card="drinks"]').boundingBox();
  const mobileFood = await page.locator('[data-kiosk-card="food"]').boundingBox();
  expect(balance.y).toBeLessThan(announcement.y);
  expect(announcement.y).toBeLessThan(mobileDrinks.y);
  expect(mobileDrinks.y).toBeLessThan(mobileFood.y);
  const top = await notices.first().boundingBox();
  expect(top.y + top.height).toBeLessThan((await notices.last().boundingBox()).y);
  await assertNoUnexpectedOverflow(page);
});

test("Desktop Kiosk: top navigation is present and bottom navigation is hidden", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await setupFirstAdmin(page);
  await createCamp(page, "Desktop Nav Camp", 0, 4);
  await createParticipant(page, "DeskNav", "Tester", "", "123456");
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "DeskNav Tester" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/.*\/kiosk\//);

  const topNav = page.locator(".kiosk-nav");
  await expect(topNav).toBeVisible();

  const bottomNav = page.locator(".kiosk-mobile-bottom-nav");
  await expect(bottomNav).toBeHidden();
});

test("Mobile Kiosk: bottom navigation bar hides shifts in post-camp mode", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 667 });
  await setupFirstAdmin(page);
  // Create a camp that ended in the past (offset -10 days, duration 5 days -> ended 5 days ago)
  await createCamp(page, "Post Nav Mobile Camp", -10, 5);
  await createParticipant(page, "PostNav", "Tester", "", "123456");
  await logout(page);

  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "PostNav Tester" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/.*\/kiosk\//);

  const bottomNav = page.locator(".kiosk-mobile-bottom-nav");
  await expect(bottomNav).toBeVisible();

  // Verify "Dienste" and "Essen" are hidden since the camp is over
  await expect(bottomNav.getByRole("link", { name: "Kiosk" })).toBeVisible();
  await expect(bottomNav.getByRole("link", { name: "Dienste" })).toHaveCount(0);
  await expect(bottomNav.getByRole("link", { name: "Essen" })).toHaveCount(0);
  await expect(bottomNav.getByRole("link", { name: "Mehr" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Abmelden" })).toHaveCount(1);
  await bottomNav.getByRole("link", { name: "Mehr" }).click();
  const menu = page.getByRole("dialog", { name: "Weitere Bereiche" });
  await expect(menu.getByRole("switch", { name: /Dunkles Farbschema/ })).toHaveCount(1);
  await expect(menu.getByRole("switch", { name: /Hoher Kontrast/ })).toHaveCount(1);
  await menu.getByRole("link", { name: /Mein Profil/ }).click();
  await expect(page.locator(".kiosk-profile-form")).toBeVisible();
  await expect(bottomNav.getByRole("link", { name: /Dienste|Essen/ })).toHaveCount(0);
});

test("Kiosk: Participant can donate with one celebration only when motion is allowed", { tag: "@cross-browser" }, async ({ page }) => {
  await setupFirstAdmin(page);
  const campName = await createCamp(page, "Donate Camp", -10, 5); // post-camp
  await createParticipant(page, "Donate", "Tester", "", "123456");
  await logout(page);

  await page.addInitScript(() => {
    window.celebrations = 0;
    window.addEventListener("pagehide", () => { window.celebrations = 0; });
    new MutationObserver((records) => {
      for (const { addedNodes } of records) {
        for (const node of addedNodes) {
          if (node.matches?.(".donation-confetti") && node.getAnimations({ subtree: true }).length) {
            window.celebrations++;
          }
        }
      }
    }).observe(document, { childList: true, subtree: true });
  });
  const celebrations = () => page.evaluate(() => window.celebrations);
  await openKiosk(page, "/kiosk/login/");
  await page.getByLabel("Teilnehmer").selectOption({ label: "Donate Tester" });
  await page.getByLabel("PIN:", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/.*\/kiosk\//);

  const dialog = page.locator("#donate-dialog");
  const donationAmount = dialog.getByLabel("Betrag in €");
  const submit = dialog.getByRole("button", { name: "Spenden eintragen" });
  async function openDonationDialog() {
    await page.getByRole("button", { name: "Spenden" }).click();
    await expect(dialog).toBeVisible();
    await waitForKioskDialogReady(page, dialog, "donate-dialog", donationAmount);
  }

  const postedAmounts = [];
  page.on("request", (request) => {
    if (request.method() !== "POST" || new URL(request.url()).pathname !== "/kiosk/") return;
    const data = new URLSearchParams(request.postData());
    if (data.get("action") === "donate") postedAmounts.push(data.get("donation_amount"));
  });

  for (const [reducedMotion, amount, formattedAmount] of [
    ["no-preference", "10.50", "10,50"],
    ["reduce", "5.25", "5,25"],
  ]) {
    await page.emulateMedia({ reducedMotion });
    await openDonationDialog();
    if (reducedMotion === "no-preference") {
      await donationAmount.fill("0");
      expect(await donationAmount.evaluate((input) => input.validity.rangeUnderflow)).toBe(true);
      await submit.click();
      expect(postedAmounts).toEqual([]);
      await expect(dialog).toBeVisible();
      expect(await celebrations()).toBe(0);
      await donationAmount.evaluate((input) => input.form.submit());
      await expect(page.locator(".message.error")).toContainText("größer als 0");
      expect(await celebrations()).toBe(0);
      expect(postedAmounts).toEqual(["0"]);
      await openDonationDialog();
    }
    await donationAmount.click();
    await page.keyboard.type(amount);
    await expect(donationAmount).toHaveValue(amount);
    if (reducedMotion === "no-preference") await page.keyboard.press("Tab");
    else await dialog.getByRole("heading").click();
    await expect(donationAmount).not.toBeFocused();
    await expect(donationAmount).toHaveValue(amount);
    expect(await donationAmount.evaluate((input) => input.validity.valid)).toBe(true);
    await submit.click();

    await expect(page.locator(".message.success")).toContainText(`Vielen Dank für deine Spende von ${formattedAmount} €!`);
    expect(await celebrations()).toBe(reducedMotion === "reduce" ? 0 : 1);
    await expect(page.locator(".donation-confetti")).toHaveCount(0);
    await expect(page.locator(".message.success[role=status]")).toBeVisible();
    await expect(page.locator("canvas")).toHaveCount(0);
    if (reducedMotion === "no-preference") {
      await page.goto("/kiosk/");
      await page.goBack();
      expect(await celebrations()).toBe(0);
    }
    await page.reload();
    expect(await celebrations()).toBe(0);
  }
  expect(postedAmounts).toEqual(["0", "10.50", "5.25"]);
  runDjangoShell(test.info().workerIndex, `
from decimal import Decimal
from billing.models import Charge
donations = Charge.objects.filter(participant__camp__name=${JSON.stringify(campName)}, kind=Charge.Kind.DONATION)
assert list(donations.order_by("pk").values_list("quantity", "unit_price")) == [(1, Decimal("10.50")), (1, Decimal("5.25"))]
`);
});

test.describe("Kiosk emergency procedure", () => {
  test.use({ serviceWorkers: "allow" });

  test("Kiosk lost response after commit requires checking history without replay", async ({ browserName, page, context }, testInfo) => {
    test.skip(browserName !== "chromium", "Worker request interception");
    test.setTimeout(60_000);
    const campName = await setupKioskScenario(page, "Kiosk Netzausfall");
    await page.evaluate(() => navigator.serviceWorker.ready);
    let commits = 0;
    await context.route("**/kiosk/", async route => {
      const request = route.request();
      if (!request.serviceWorker() || request.method() !== "POST") return route.continue();
      const response = await route.fetch({ maxRedirects: 0 });
      expect(response.status()).toBe(302);
      commits++;
      await route.abort();
    });
    await page.getByRole("button", { name: "Apfelsaft" }).click();
    await page.locator("#quick-dialog").getByRole("button", { name: "1x" }).click();
    await expect(page.getByText(/nicht erneut senden/i)).toBeVisible();
    await expect(page.getByText("Apfelsaft gebucht.")).toHaveCount(0);
    await page.getByRole("link", { name: "Kiosk öffnen" }).click();
    await page.getByRole("button", { name: "Weitere Bereiche öffnen" }).click();
    await page.getByRole("button", { name: "Letzte Schnellbuchungen" }).click();
    await expect(page.locator("dialog[open]")).toContainText("Apfelsaft");
    expect(commits).toBe(1);
    runDjangoShell(testInfo.workerIndex, `
from billing.finance_export import build_finance_export_data
from billing.models import Charge
charge = Charge.objects.get(participant__camp__name=${JSON.stringify(campName)}, kind=Charge.Kind.DRINK)
assert charge.quantity == 1 and charge.unit_price * 100 == 150
camp = charge.participant.camp
report = build_finance_export_data(camp=camp, period_start=camp.starts_on, period_end=camp.ends_on)
row, = [r for r in report.rows if r.reference == charge.booking_reference]
assert row.id == f"charge:{charge.pk}" and row.currency == "EUR" and row.amount * 100 == 150
`);
  });
});

for (const javaScriptEnabled of [true, false]) {
  test.describe(javaScriptEnabled ? "modal family confirmation" : "family confirmation without scripts", () => {
    test.use({ javaScriptEnabled, hasTouch: true, viewport: { width: 390, height: 844 } });

    test("a settlement change returns to the bound family form or saves once", { tag: "@cross-browser" }, async ({ page }, info) => {
      const { browserErrors, failedRequests } = trackPageIssues(page);
      await setupFirstAdmin(page);
      const record = JSON.parse(runDjangoShell(info.workerIndex, `
import json
from billing.models import Camp
from tests.factories import CampFactory, ParticipantFactory, ParticipantFamilyMemberFactory
camp = CampFactory(name=f"Familienlager {Camp.objects.count()}", is_active=True)
guardian = ParticipantFactory(camp=camp, first_name="Mira", last_name="Wiesental")
member = ParticipantFamilyMemberFactory(guardian=guardian, first_name="Alex", last_name="Wiesental",
                                        role="child", is_active=True)
print(json.dumps(dict(person=guardian.pk, member=member.pk)))
`));
      const checkMember = active => runDjangoShell(info.workerIndex, `
import os
from billing.models import ParticipantFamilyMember
member = ParticipantFamilyMember.objects.get(pk=os.environ["E2E_MEMBER"])
assert member.is_active == (os.environ["E2E_ACTIVE"] == "yes")
assert member.first_name == ("Alex" if member.is_active else "Alexandra")
`, { E2E_MEMBER: String(record.member), E2E_ACTIVE: active ? "yes" : "no" });

      await page.goto(`/participants/${record.person}/`);
      await page.getByRole("link", { name: /Familie 1 verknüpfte Person/ }).click();
      await page.locator(`a[href*="/family/${record.member}/edit/"]`).click();
      const editor = page.locator("#family-member-edit-form");
      await editor.locator("#id_first_name").fill("Alexandra");
      await editor.locator("#id_is_active").uncheck();
      const save = editor.getByRole("button", { name: "Speichern" });
      const decision = page.getByRole(javaScriptEnabled ? "dialog" : "region", { name: "Änderung der Abrechnung bestätigen" });
      const back = decision.getByRole("button", { name: "Zurück" });
      const confirm = decision.getByRole("button", { name: "Änderung bestätigen" });
      for (const cancel of javaScriptEnabled ? ["Escape", "Schließen", "Zurück"] : ["Zurück"]) {
        await save.click();
        await expect(decision).toBeVisible();
        await expect(decision).toContainText("Mira Wiesental");
        await expect(decision).toContainText("Alex Wiesental");
        await expect(decision).toContainText(/Aktiv.*Bisher.*Ja.*Neu.*Nein/s);
        if (javaScriptEnabled) {
          await expectOnlyModal(page, "family-confirmation");
          await expect(back).toBeFocused();
          if (cancel === "Schließen") await page.emulateMedia({ forcedColors: "active" });
          await page.keyboard.press("Tab");
          await expect(confirm).toBeFocused();
          await page.keyboard.press("Shift+Tab");
          await expect(back).toBeFocused();
          await expect(back).toHaveCSS("outline-style", "solid");
          await expect(back).toHaveCSS("outline-width", "3px");
          assertColorContrast(await back.evaluate(button => ({
            foreground: getComputedStyle(button).outlineColor,
            background: getComputedStyle(button.closest("dialog")).backgroundColor,
          })), 3);
          if (cancel === "Schließen") await page.emulateMedia({ forcedColors: "none" });
          await page.keyboard.press("Shift+Tab");
          const close = decision.getByRole("button", { name: "Schließen" });
          await expect(close).toBeFocused();
          await expectButtonHitTestable(close);
          const heading = await decision.getByRole("heading").boundingBox();
          expect((await close.boundingBox()).x - heading.x - heading.width).toBeGreaterThanOrEqual(8);
        } else {
          await expect(editor).toBeHidden();
          await expect(page.locator("dialog[open]")).toHaveCount(0);
        }
        const a = await back.boundingBox();
        const b = await confirm.boundingBox();
        expect(Math.max(b.y - a.y - a.height, b.x - a.x - a.width)).toBeGreaterThanOrEqual(8);
        expect(Math.min(a.height, b.height)).toBeGreaterThanOrEqual(44);
        if (cancel === "Escape") await page.keyboard.press("Escape");
        else await decision.getByRole("button", { name: cancel }).tap();
        await expect(decision).toBeHidden();
        await expect(editor.locator("#id_is_active")).not.toBeChecked();
        await expect(editor.locator("#id_first_name")).toHaveValue("Alexandra");
        if (javaScriptEnabled) await expect(save).toBeFocused();
        checkMember(true);
      }

      await page.setViewportSize({ width: 1280, height: 1024 });
      await save.click();
      await expect(decision).toBeVisible();
      await confirm.click();
      await expect(page).toHaveURL(`/participants/${record.person}/?section=family`);
      checkMember(false);
      expect(browserErrors).toEqual([]);
      expect(failedRequests).toEqual([]);
    });
  });
}
