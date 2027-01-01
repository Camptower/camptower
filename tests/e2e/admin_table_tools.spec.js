const { writeFile } = require("node:fs/promises");
const { fillSetupToken, expect, test: base, runDjangoShell, openAdmin } = require("./fixtures");
const { isBenignPageRequestFailure, requestFailureDetails } = require("./requestFailureFilter");

// Creating camps for the tables changes the active camp. Give this spec its own worker database.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});

test.use({ serviceWorkers: "block" });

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

async function waitForPageFonts(page) {
  // A visible control can precede the first layout that requests its webfont.
  await page.waitForLoadState("load");
  await page.evaluate(async () => {
    document.body.getBoundingClientRect();
    await document.fonts.ready;
  });
}

async function setupAdminWithCamp(page) {
  await page.goto("/setup/");
  if (page.url().includes("/login/")) {
    await page.locator("#id_username").fill("admin@example.test");
    await page.locator("#id_password").fill("strong-test-pass-123");
    await waitForPageFonts(page);
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  } else {
    await expect(page.getByRole("heading", { name: "Ersteinrichtung" })).toBeVisible();
    await page.locator("#id_username").fill("admin");
    await page.locator("#id_email").fill("admin@example.test");
    await page.locator("#id_password1").fill("strong-test-pass-123");
    await page.locator("#id_password2").fill("strong-test-pass-123");
    await waitForPageFonts(page);
    await fillSetupToken(page);
    await page.getByRole("button", { name: "Admin anlegen" }).click();
  }
  await expect(page.getByRole("heading", { name: "Lager" })).toBeVisible();
  await waitForPageFonts(page);

  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await expect(page.getByRole("heading", { name: "Lager anlegen" })).toBeVisible();
  const campName = `Sortierlager ${Date.now()}`;
  const year = new Date().getFullYear();
  await page.getByLabel("Name").fill(campName);
  await page.getByLabel("Jahr").fill(String(year));
  await waitForPageFonts(page);
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
  // Setup immediately leaves the page. Let its first-use fonts settle before navigating.
  await waitForPageFonts(page);
  return { campName, campUrl: page.url() };
}

async function createParticipant(page, campUrl, firstName, lastName) {
  await page.goto(campUrl);
  await waitForPageFonts(page);
  await page.locator('[data-kpi="people"]').click();
  await waitForPageFonts(page);
  await page.getByRole("link", { name: "Teilnehmer anlegen" }).click();
  await expect(page.getByRole("heading", { name: "Teilnehmer anlegen" })).toBeVisible();
  await page.getByLabel("Vorname").fill(firstName);
  await page.getByLabel("Nachname").fill(lastName);
  await waitForPageFonts(page);
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: `${firstName} ${lastName}` })).toBeVisible();
  await waitForPageFonts(page);
}

function settlementTable(page) {
  return page.locator(".participant-settlements table");
}

function participantColumn(page) {
  return settlementTable(page).locator("tbody tr:visible td:first-child");
}

test("sorting a column toggles order and aria-sort", async ({ page }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  const { campUrl } = await setupAdminWithCamp(page);
  await createParticipant(page, campUrl, "Zora", "Zulu");
  await createParticipant(page, campUrl, "Anton", "Alpha");
  await createParticipant(page, campUrl, "Berta", "Beta");
  await page.goto(campUrl);
  await waitForPageFonts(page);
  await page.goto(new URL("participant-settlements/", campUrl).href);
  const table = settlementTable(page);
  const header = table.locator("th", { hasText: "Teilnehmer" });
  const sortButton = header.getByRole("button", { name: "Teilnehmer" });
  await expect(sortButton).toBeVisible();

  const target = await sortButton.boundingBox();
  expect(target.height).toBeGreaterThanOrEqual(44);
  expect(target.width).toBeGreaterThanOrEqual(44);
  await sortButton.click({ position: { x: 8, y: 4 } });
  await expect(header).toHaveAttribute("aria-sort", "ascending");
  await expect(participantColumn(page).first()).toHaveText("Anton Alpha");
  await expect(participantColumn(page).last()).toHaveText("Zora Zulu");

  await sortButton.click();
  await expect(header).toHaveAttribute("aria-sort", "descending");
  await expect(participantColumn(page).first()).toHaveText("Zora Zulu");

  const statusHeader = table.locator("th", { hasText: "Status" });
  await statusHeader.getByRole("button").click();
  await expect(statusHeader).toHaveAttribute("aria-sort", "ascending");
  await expect(header).not.toHaveAttribute("aria-sort", /.+/);

  await waitForPageFonts(page);
  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("filtering hides non-matching rows and shows a count", async ({ page }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  const { campUrl } = await setupAdminWithCamp(page);
  await createParticipant(page, campUrl, "Zora", "Zulu");
  await createParticipant(page, campUrl, "Anton", "Alpha");
  await createParticipant(page, campUrl, "Berta", "Beta");
  await page.goto(campUrl);
  await waitForPageFonts(page);
  await page.goto(new URL("participant-settlements/", campUrl).href);
  const section = page.locator(".participant-settlements");
  const filterInput = section.locator(".table-tools input[type=search]");
  await expect(filterInput).toBeVisible();

  await filterInput.fill("berta");
  await expect(participantColumn(page)).toHaveCount(1);
  await expect(participantColumn(page).first()).toHaveText("Berta Beta");
  await expect(section.locator(".table-tools__count")).toHaveText("1 von 3 Zeilen");

  await filterInput.fill("");
  await expect(participantColumn(page)).toHaveCount(3);
  await expect(section.locator(".table-tools__count")).toBeHidden();

  await waitForPageFonts(page);
  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("empty table keeps its placeholder row under sort and filter", async ({ page }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  const { campUrl } = await setupAdminWithCamp(page);
  await page.goto(campUrl);

  await waitForPageFonts(page);
  await page.locator('[data-chart="finance"]').click();
  await waitForPageFonts(page);
  const runsTable = page.locator("table", { hasText: "Noch keine Abrechnungsläufe gespeichert." }).first();
  await runsTable.locator("th", { hasText: "Version" }).getByRole("button").click();
  await expect(runsTable.getByText("Noch keine Abrechnungsläufe gespeichert.")).toBeVisible();

  await page.goto(new URL("participant-settlements/", campUrl).href);
  const settlementsSection = page.locator(".participant-settlements");
  await settlementsSection.locator(".table-tools input[type=search]").fill("niemand");
  await expect(settlementsSection.getByText("Noch keine Teilnehmer vorhanden.")).toBeVisible();

  await waitForPageFonts(page);
  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("responsive table offers a sort select on mobile", async ({ page }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  const { campUrl } = await setupAdminWithCamp(page);
  await createParticipant(page, campUrl, "Mia", "Mobil");
  await waitForPageFonts(page);
  await page.locator(".participant-section-cards").getByRole("link", { name: /^Buchungen/ }).click();
  await waitForPageFonts(page);

  await page.setViewportSize({ width: 390, height: 844 });
  const bookingsSection = page.locator("section", { hasText: "Buchungen" }).filter({ has: page.locator("table[data-sortable]") }).first();
  const sortSelect = bookingsSection.locator(".table-tools__sort select");
  await expect(sortSelect).toBeVisible();
  await expect(bookingsSection.locator(".table-tools input[type=search]")).toBeVisible();

  const optionLabels = await sortSelect.locator("option").allTextContents();
  expect(optionLabels).toContain("Standard");
  expect(optionLabels).toContain("Datum (aufsteigend)");
  expect(optionLabels).toContain("Summe (absteigend)");

  await sortSelect.selectOption({ label: "Datum (aufsteigend)" });
  await expect(bookingsSection.locator("th", { hasText: "Datum" })).toHaveAttribute("aria-sort", "ascending");

  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(sortSelect).toBeHidden();

  await waitForPageFonts(page);
  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("enhanced admin page keeps ARIA references intact and uses real buttons", async ({ page }) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  const { campUrl } = await setupAdminWithCamp(page);
  await createParticipant(page, campUrl, "Aria", "Check");
  await page.goto(campUrl);

  const violations = await page.evaluate(() => {
    const ids = new Set([...document.querySelectorAll("[id]")].map((element) => element.id));
    const found = [];
    for (const element of document.querySelectorAll("[aria-describedby], [aria-labelledby]")) {
      for (const attribute of ["aria-describedby", "aria-labelledby"]) {
        for (const reference of (element.getAttribute(attribute) || "").split(/\s+/).filter(Boolean)) {
          if (!ids.has(reference)) found.push(`${attribute} -> ${reference}`);
        }
      }
    }
    return found;
  });
  expect(violations).toEqual([]);

  await waitForPageFonts(page);
  await page.locator('[data-chart="finance"]').click();
  await waitForPageFonts(page);
  const sortControls = page.locator("table[data-sortable] th .table-sort-button");
  expect(await sortControls.count()).toBeGreaterThan(0);
  const nonButtonControls = await page.evaluate(
    () => [...document.querySelectorAll(".table-sort-button")].filter((el) => el.tagName !== "BUTTON").length,
  );
  expect(nonButtonControls).toBe(0);

  await waitForPageFonts(page);
  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

async function captureComparisonEvidence(page, testInfo, name) {
  if (!process.env.CAMPTOWER_UI_EVIDENCE) return;
  if (testInfo.project.name !== "webkit") {
    await page.screenshot({ path: testInfo.outputPath(`${name}.png`), caret: "initial" });
    return;
  }
  // WebKit's screenshot API injects an inline style to sync animations. A native
  // screencast frame preserves the real surface and the strict style-src policy.
  const frame = Promise.withResolvers();
  await page.screencast.start({
    size: page.viewportSize(),
    quality: 100,
    onFrame: ({ data }) => frame.resolve(data),
  });
  try {
    await writeFile(testInfo.outputPath(`${name}.jpeg`), await frame.promise);
  } finally {
    await page.screencast.stop();
  }
}

// A3: keep the identity visible while comparing the final amount of a row.
test("participant settlement identity stays visible during horizontal scrolling", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  const { browserErrors, failedRequests } = trackPageIssues(page);
  const { campUrl } = await setupAdminWithCamp(page);
  await createParticipant(page, campUrl, "Anna", "Alphabeispiel");
  await createParticipant(page, campUrl, "Alexandria-Maria", "Sehrlanger-Testfamilienname");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(new URL("participant-settlements/", campUrl).href);
  await waitForPageFonts(page);
  const region = page.getByRole("region", { name: "Teilnehmerabrechnungen" });
  const table = settlementTable(page);
  await expect(region).toHaveAttribute("tabindex", "0");
  await expect(table.locator("tbody tr")).toHaveCount(2);
  await region.scrollIntoViewIfNeeded();
  for (const fraction of [1, 0.5, 0]) {
    await region.evaluate((el, f) => { el.scrollLeft = f * (el.scrollWidth - el.clientWidth); }, fraction);
    const geometry = await region.evaluate(el => {
      const viewport = el.getBoundingClientRect();
      const cells = [...el.querySelectorAll("thead th:first-child, tbody tr td:first-child:not([colspan])")];
      const last = el.querySelector("tbody tr td:last-child").getBoundingClientRect();
      return {
        maxScroll: el.scrollWidth - el.clientWidth,
        scroll: el.scrollLeft,
        viewportLeft: viewport.left,
        viewportRight: viewport.right,
        identity: cells.map(cell => {
          const { left, right } = cell.getBoundingClientRect();
          return { left, right, text: cell.textContent.trim() };
        }),
        lastLeft: last.left,
        lastRight: last.right,
      };
    });
    if (fraction === 1) await captureComparisonEvidence(page, testInfo, "a3-settlements-mobile-end");
    expect(geometry.maxScroll).toBeGreaterThan(0);
    expect(Math.abs(geometry.scroll - fraction * geometry.maxScroll)).toBeLessThanOrEqual(1);
    for (const identity of geometry.identity) {
      expect(identity.left, `${fraction}: ${identity.text} left`).toBeGreaterThanOrEqual(geometry.viewportLeft - 1);
      expect(identity.right, `${fraction}: ${identity.text} right`).toBeLessThanOrEqual(geometry.viewportRight + 1);
    }
    if (fraction === 1) {
      expect(geometry.lastLeft).toBeGreaterThanOrEqual(Math.max(...geometry.identity.map(cell => cell.right)) - 1);
      expect(geometry.lastRight).toBeLessThanOrEqual(geometry.viewportRight + 1);
    }
  }
  // Check real keyboard scrolling last. Its native animation must not race the
  // deliberate endpoint/midpoint measurements above.
  await region.focus();
  await page.keyboard.press("ArrowRight");
  await expect.poll(() => region.evaluate(el => el.scrollLeft)).toBeGreaterThan(0);
  await expect(page.locator("html")).toHaveJSProperty("scrollWidth", 390);
  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

// Each group uses its own synthetic camp in the isolated worker database.
const comparisonGroups = {
  "finance": ids => [
    [`/camps/${ids.camp}/finance-details/`, "Gespeicherte Abrechnungsläufe", "Version"],
    [`/camps/${ids.camp}/finance-details/`, "Kostenstellenauswertung", "Kostenstelle"],
    [`/settlements/runs/${ids.run}/`, "Teilnehmerabrechnungen", "Teilnehmer"],
    [`/participants/${ids.person}/?section=automatic`, "Automatische Abrechnungspositionen", "Position"],
  ],
  "meals and reports": ids => [
    [`/camps/${ids.camp}/meals/`, "Caterer-Abendessen", "Datum"],
    [`/camps/${ids.camp}/meals/`, "Frühstücksvorbestellungen", "Datum"],
    [`/camps/${ids.camp}/auswertung/`, "Buchungen je Artikel", "Beschreibung"],
    [`/camps/${ids.camp}/auswertung/`, "Mahlzeiten gesamt", "Mahlzeit"],
    [`/camps/${ids.camp}/auswertung/`, "Anwesenheit pro Tag", "Tag"],
  ],
  "accounts, dispatch and shifts": ids => [
    ["/users/", "Nutzerkonten", "Benutzer"],
    [`/emails/batches/${ids.batch}/`, "Empfänger", "Adresse"],
    [`/camps/${ids.camp}/shifts/`, "Alle Dienste", "Name"],
  ],
};

async function checkCostCenterAmount(region) {
  const view = await region.evaluate(viewport => {
    const row = viewport.querySelector("tbody tr");
    const amount = row.querySelector(".cost-center-result");
    const right = viewport.getBoundingClientRect().left + viewport.clientLeft + viewport.clientWidth;
    // Bring the result column into view, as when comparing balances before scrolling on to Details.
    viewport.scrollLeft += amount.closest("td").getBoundingClientRect().right - right;
    const value = amount.getBoundingClientRect();
    const identity = row.cells[0].getBoundingClientRect();
    return { left: viewport.getBoundingClientRect().left, right, id: identity.left,
      idRight: identity.right, amountLeft: value.left, amountRight: value.right };
  });
  expect(view.id).toBeGreaterThanOrEqual(view.left - 1);
  expect(view.amountLeft).toBeGreaterThanOrEqual(view.idRight - 1);
  expect(view.amountRight).toBeLessThanOrEqual(view.right + 1);
}

async function checkComparisonViewport(region, heading, { card = false } = {}) {
  const table = region.locator("table").first();
  const header = table.locator("thead th").filter({ hasText: new RegExp(`^${heading}$`) });
  await expect(header, heading).toHaveCount(1);
  const col = await header.evaluate(cell => cell.cellIndex);
  const rows = table.locator("tbody tr:visible").filter({ has: table.page().locator("td:not([colspan])") });
  expect(await rows.count()).toBeGreaterThan(0);
  await rows.first().scrollIntoViewIfNeeded();
  const m = await region.evaluate((viewport, index) => {
    viewport.scrollLeft = 0;
    const start = viewport.scrollLeft;
    viewport.scrollLeft = viewport.scrollWidth;
    const rect = viewport.getBoundingClientRect();
    const rowGeometry = [...viewport.querySelectorAll("tbody > tr")].filter(
      row => row.getClientRects().length && !row.cells[0].hasAttribute("colspan"),
    ).map(row => {
      const id = row.cells[index].getBoundingClientRect();
      const last = row.cells[row.cells.length - 1].getBoundingClientRect();
      return { idLeft: id.left, idRight: id.right, lastLeft: last.left, lastRight: last.right };
    });
    const scroll = viewport.scrollLeft;
    // scrollWidth and clientWidth are rounded to integers, but scrollLeft
    // can retain subpixels. Prove that the measured position is already at
    // the browser's actual right scroll limit by requesting further movement.
    viewport.scrollLeft = scroll + viewport.scrollWidth;
    return {
      left: rect.left + viewport.clientLeft,
      right: rect.left + viewport.clientLeft + viewport.clientWidth,
      viewportWidth: document.documentElement.clientWidth,
      overflowWidth: viewport.scrollWidth - viewport.clientWidth,
      overflowX: getComputedStyle(viewport).overflowX,
      start,
      scroll,
      endpoint: viewport.scrollLeft,
      rows: rowGeometry,
    };
  }, col);
  expect(m.left, heading).toBeGreaterThanOrEqual(-1);
  expect(m.right, heading).toBeLessThanOrEqual(m.viewportWidth + 1);
  expect(m.start, `${heading}: scroll starts at the left edge`).toBe(0);
  expect(m.scroll, `${heading}: geometry measured at the right scroll limit`).toBe(m.endpoint);
  if (card) expect(m.overflowWidth, "Each record fits without horizontal scrolling").toBeLessThanOrEqual(1);
  for (const cell of m.rows) {
    expect(cell.idLeft, heading).toBeGreaterThanOrEqual(m.left - 1);
    expect(cell.idRight, heading).toBeLessThanOrEqual(m.right + 1);
    expect(cell.lastRight, heading).toBeLessThanOrEqual(m.right + 1);
    if (!card) expect(cell.lastLeft, heading).toBeGreaterThanOrEqual(cell.idRight - 1);
  }
  if (m.overflowWidth > 1) {
    expect(["auto", "scroll"], `${heading}: horizontal scrolling is enabled`).toContain(m.overflowX);
    expect(m.scroll, `${heading}: full horizontal movement`).toBeGreaterThan(m.start);
    await expect(region).toHaveAttribute("tabindex", "0");
  }
}

// The viewport and its content can have fractional CSS-pixel widths. At an
// actual scroll endpoint Gecko can report 333.5 while the integer DOM widths
// subtract to 334. Exercise the same geometry helper on that minimal layout.
test("A3 comparison viewport reaches a fractional scroll endpoint", { tag: "@cross-browser" }, async ({ browser }) => {
  const page = await browser.newPage({ viewport: { width: 390, height: 300 }, deviceScaleFactor: 2 });
  try {
    await page.setContent(`
      <style>
        section { width: 102px; overflow-x: auto; }
        table { width: 435.5px; table-layout: fixed; border-spacing: 0; }
        th, td { padding: 0; }
        th:first-child, td:first-child { position: sticky; left: 0; background: white; }
      </style>
      <section role="region" aria-label="Comparison" tabindex="0">
        <table>
          <colgroup><col style="width: 40px"><col style="width: 355.5px"><col style="width: 40px"></colgroup>
          <thead><tr><th>Who</th><th>Middle</th><th>Sum</th></tr></thead>
          <tbody><tr><td>Ada</td><td>Middle</td><td>20 €</td></tr></tbody>
        </table>
      </section>`);
    await checkComparisonViewport(page.getByRole("region", { name: "Comparison" }), "Who");
  } finally {
    await page.close();
  }
});

for (const [group, makeRoutes] of Object.entries(comparisonGroups)) {
  test(`A3 comparison row identities: ${group}`, { tag: "@cross-browser" }, async ({ page }, testInfo) => {
    await openAdmin(page);
    await waitForPageFonts(page);
    const { browserErrors, failedRequests } = trackPageIssues(page);
    const ids = JSON.parse(runDjangoShell(testInfo.workerIndex, [
      "import json",
      "from tests.e2e.row_identity_data import row_identity_cases",
      "print(json.dumps(row_identity_cases()))",
    ].join("\n")).trim());
    let lastPath;
    for (const [url, label, heading] of makeRoutes(ids)) {
      if (url !== lastPath) {
        await page.goto(url);
        await waitForPageFonts(page);
        lastPath = url;
      }
      const region = page.getByRole("region", { name: label, exact: true });
      const cards = heading === "Benutzer" || heading === "Adresse";
      if (heading === "Benutzer") {
        await page.getByRole("searchbox").fill(ids.locked);
        await expect(region.getByRole("button", { name: "Timeout zurücksetzen" })).toBeVisible();
      }
      for (const [width, scheme] of [[390, "light"], [320, "dark"], [1440, "light"]]) {
        await page.setViewportSize({ width, height: width === 1440 ? 900 : 844 });
        await page.emulateMedia({ colorScheme: scheme });
        await expect(page.locator("html")).toHaveAttribute("data-theme", scheme);
        await checkComparisonViewport(region, heading, { card: cards && width < 781 });
        if (width < 781 && (heading === "Name" || heading === "Beschreibung")) {
          // A repeated shift name or article description is not a unique identity by itself.
          const context = region.locator("tbody tr:visible .row-identity-context");
          expect(new Set(await context.allInnerTexts()).size).toBeGreaterThanOrEqual(2);
          await expect(context.first()).toBeVisible();
        }
        if (heading === "Name" && width === 320) {
          const action = region.getByRole("link", { name: "Bearbeiten" }).first();
          await action.focus();
          await expect(action).toBeFocused();
          const focusVisible = await action.evaluate(link => {
            const rect = link.getBoundingClientRect();
            const top = document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2);
            return top === link || link.contains(top);
          });
          expect(focusVisible, "Focused edit action is not covered by the fixed name").toBe(true);
        }
        if (process.env.CAMPTOWER_UI_EVIDENCE) {
          const slug = (label || heading).replace(/[^a-z0-9]/gi, "-");
          await region.locator("tbody tr:visible").first().evaluate(row => {
            const rect = row.getBoundingClientRect();
            window.scrollBy(0, rect.top - Math.max(75, (innerHeight - rect.height) / 2));
          });
          await captureComparisonEvidence(page, testInfo, `a3-${slug}-${width}-${scheme}`);
        }
        if (heading === "Kostenstelle" && width < 781) {
          await checkCostCenterAmount(region);
          if (process.env.CAMPTOWER_UI_EVIDENCE) {
            await captureComparisonEvidence(page, testInfo, `a3-Kostenstelle-und-Ergebnis-${width}-${scheme}`);
          }
        }
      }
      if (heading === "Name") {
        await region.getByRole("checkbox", { name: "Alle Dienste auswählen" }).check();
        expect(await region.locator("tbody input:checked").count()).toBe(2);
        await region.getByRole("button", { name: /^Name/ }).click();
        await expect(region.getByRole("columnheader", { name: /^Name/ })).toHaveAttribute("aria-sort", "ascending");
        await expect(region.getByRole("link", { name: "Bearbeiten" })).toHaveCount(2);
      }
    }
    if (group === "accounts, dispatch and shifts") {
      // Technical price input tables keep their controls; do not make every first cell sticky.
      await page.setViewportSize({ width: 320, height: 844 });
      await page.goto(`/camps/${ids.camp}/prices/`);
      await waitForPageFonts(page);
      const prices = page.getByRole("region", { name: "Lagerpauschalen" });
      await expect(prices.locator("tbody tr").first().locator("td").first()).not.toHaveCSS("position", "sticky");
      const price = prices.getByRole("spinbutton").first();
      await price.focus();
      await expect(price).toBeFocused();
    }
    expect(browserErrors).toEqual([]);
    expect(failedRequests).toEqual([]);
  });
}

async function expectContextForOverflow(region, overflow) {
  await expect.poll(() => region.evaluate(viewport => {
    return viewport.querySelector("table").scrollWidth > viewport.clientWidth + 1;
  })).toBe(overflow);
  await expect(region).toHaveAttribute("tabindex", overflow ? "0" : "-1");
  const contexts = region.locator("tbody tr:visible .row-identity-context");
  expect(await contexts.count()).toBeGreaterThan(0);
  for (const context of await contexts.all()) {
    if (overflow) await expect(context).toBeVisible();
    else await expect(context).toBeHidden();
  }
}

test("A3 row context follows real table overflow at tablet widths", { tag: "@cross-browser" }, async ({ page, browser }, testInfo) => {
  await openAdmin(page);
  await waitForPageFonts(page);
  const { browserErrors, failedRequests } = trackPageIssues(page);
  const ids = JSON.parse(runDjangoShell(testInfo.workerIndex, `
import json
from billing.models import Camp, Participant, ShiftAssignment
from tests.e2e.row_identity_data import row_identity_cases
ids = row_identity_cases()
p = Participant.objects.get(pk=ids["person"])
p.last_name = "S" * 100
p.full_clean()
p.save(update_fields=["last_name"])
ShiftAssignment.objects.create(shift=Camp.objects.get(pk=ids["camp"]).shifts.order_by("start_time").first(), participant=p)
print(json.dumps(ids))
`).trim());
  await page.setViewportSize({ width: 1024, height: 844 });
  await page.goto(`/camps/${ids.camp}/shifts/`);
  await waitForPageFonts(page);
  const shiftsUrl = page.url();
  const shifts = page.getByRole("region", { name: "Alle Dienste", exact: true });
  expect(await shifts.evaluate(el => el.clientWidth)).toBeGreaterThan(54 * 16);
  await checkComparisonViewport(shifts, "Name");
  await captureComparisonEvidence(page, testInfo, "a3-shifts-tablet-overflow");
  await expectContextForOverflow(shifts, true);
  const names = shifts.locator("tbody tr:visible td:first-child");
  await expect(names.nth(0)).toContainText("07:00");
  await expect(names.nth(1)).toContainText("14:00");
  expect(new Set(await names.allInnerTexts()).size).toBe(2);
  for (const width of [970, 1060]) {
    await page.setViewportSize({ width, height: 844 });
    await checkComparisonViewport(shifts, "Name");
    await expectContextForOverflow(shifts, true);
  }
  await page.setViewportSize({ width: 1024, height: 844 });

  // Sorting changes the row order, not the identity associated with its action.
  const timeSort = shifts.getByRole("button", { name: /^Zeit/ });
  await timeSort.click();
  await timeSort.click();
  await expect(names.nth(0)).toContainText("14:00");
  await expect(names.nth(1)).toContainText("07:00");
  const editLinks = shifts.getByRole("link", { name: "Bearbeiten" });
  expect(await editLinks.nth(0).getAttribute("href")).not.toBe(await editLinks.nth(1).getAttribute("href"));
  await checkComparisonViewport(shifts, "Name");
  await expectContextForOverflow(shifts, true);

  // The same viewport may fit or overflow when filtering removes a long entry.
  const filter = page.getByRole("searchbox");
  await filter.fill("Niemand");
  await expect(names).toHaveCount(1);
  await expectContextForOverflow(shifts, false);
  await page.setViewportSize({ width: 1440, height: 900 });
  await expectContextForOverflow(shifts, false);
  await page.setViewportSize({ width: 1024, height: 844 });
  await filter.clear();
  await expect(names).toHaveCount(2);
  await expectContextForOverflow(shifts, true);

  // A content-driven size change (e.g. font/layout changes) may occur without a resize event.
  const assigned = shifts.getByRole("link", { name: /Ada S{50,}/ });
  const longName = await assigned.textContent();
  await assigned.evaluate(link => { link.textContent = "Ada Beispiel"; });
  await expectContextForOverflow(shifts, false);
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(names).toHaveCount(2);
  await expectContextForOverflow(shifts, false);
  await captureComparisonEvidence(page, testInfo, "a3-shifts-wide-without-overflow");
  await page.setViewportSize({ width: 1024, height: 844 });
  await shifts.getByRole("link", { name: "Ada Beispiel", exact: true }).evaluate((link, text) => { link.textContent = text; }, longName);
  await expectContextForOverflow(shifts, true);
  await shifts.evaluate(el => { el.scrollLeft = 0; });
  await shifts.focus();
  await page.keyboard.press("ArrowRight");
  await expect.poll(() => shifts.evaluate(el => el.scrollLeft)).toBeGreaterThan(0);

  // The shared rule also applies to equal article descriptions with different booking types.
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/camps/${ids.camp}/auswertung/`);
  await waitForPageFonts(page);
  const articles = page.getByRole("region", { name: "Buchungen je Artikel", exact: true });
  await expectContextForOverflow(articles, false);
  await page.setViewportSize({ width: 390, height: 844 });
  await checkComparisonViewport(articles, "Beschreibung");
  await expectContextForOverflow(articles, true);
  expect(new Set(await articles.locator("tbody .row-identity-context").allInnerTexts()).size).toBe(2);

  // Without JS (or before it has loaded), identity must still be preserved.
  const noJs = await browser.newContext({
    javaScriptEnabled: false,
    serviceWorkers: "block",
    viewport: { width: 1024, height: 844 },
    storageState: await page.context().storageState(),
  });
  try {
    const noJsPage = await noJs.newPage();
    await noJsPage.goto(shiftsUrl);
    const region = noJsPage.getByRole("region", { name: "Alle Dienste", exact: true });
    await checkComparisonViewport(region, "Name");
    await expectContextForOverflow(region, true);
    expect(new Set(await region.locator("tbody td:first-child").allInnerTexts()).size).toBe(2);
  } finally {
    await noJs.close();
  }
  expect(browserErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

function edgeCases(info) {
  return JSON.parse(runDjangoShell(info.workerIndex, [
    "import json",
    "from tests.e2e.row_identity_data import row_identity_edge_cases",
    "print(json.dumps(row_identity_edge_cases()))",
  ].join("\n")));
}

test("A3 signed balances fit beside long names at larger text sizes", { tag: "@cross-browser" }, async ({ page }, info) => {
  await openAdmin(page);
  const ids = edgeCases(info);
  await page.goto(`/camps/${ids.camp}/participant-settlements/`);
  const region = page.getByRole("region", { name: "Teilnehmerabrechnungen" });
  expect(await region.locator("tbody td:last-child").allTextContents()).toEqual(expect.arrayContaining([
    "-39,90 €", "39,90 €", "-1.234,56 €", "-1.234.567,89 €",
  ]));
  for (const [width, zoom] of [[320, 1], [390, 1], [640, 2], [780, 2]]) {
    await page.setViewportSize({ width, height: 844 });
    await page.evaluate(scale => { document.documentElement.style.zoom = scale; }, zoom);
    for (const size of [24, 20, 16]) {
      await page.evaluate(px => { document.documentElement.style.fontSize = px + "px"; }, size);
      await waitForPageFonts(page);
      // Let the resize observer and its scheduled table refresh run.
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      const clipped = await region.evaluate((viewport, scale) => {
        viewport.scrollLeft = viewport.scrollWidth;
        const left = viewport.getBoundingClientRect().left + viewport.clientLeft * scale;
        const right = left + viewport.clientWidth * scale;
        return [...viewport.querySelectorAll("tbody tr")].flatMap(row => {
          const name = row.cells[0].getBoundingClientRect();
          const balance = row.lastElementChild;
          const text = document.createRange();
          text.selectNodeContents(balance);
          const rect = text.getBoundingClientRect();
          const previous = balance.previousElementSibling.getBoundingClientRect();
          if (name.left >= left - scale && rect.left >= name.right && rect.right <= right + scale
              && previous.right <= name.right + 3 * scale) return [];
          return [{
            value: balance.textContent, start: rect.left - name.right,
            end: right - rect.right, bleed: previous.right - name.right,
          }];
        });
      }, zoom);
      expect.soft(clipped, `${width}px at ${zoom}× zoom with ${size}px text`).toEqual([]);
    }
  }
});

test("A3 keyboard sorting keeps the full focused control beside the name", { tag: "@cross-browser" }, async ({ page }, info) => {
  await openAdmin(page);
  const ids = edgeCases(info);
  await page.setViewportSize({ width: 320, height: 844 });
  await page.goto(`/camps/${ids.camp}/participant-settlements/`);
  await waitForPageFonts(page);
  const region = page.getByRole("region", { name: "Teilnehmerabrechnungen" });
  const buttons = region.locator("thead button");
  await region.focus();
  for (let i = 0; i <= 7; i++) await page.keyboard.press("Tab");
  await expect(region.locator("tbody a").first()).toBeFocused();
  for (const key of ["Shift+Tab", "Tab"]) {
    const indices = key === "Tab" ? [1, 2, 3, 4, 5, 6] : [6, 5, 4, 3, 2, 1, 0];
    for (const i of indices) {
      await page.keyboard.press(key);
      const button = buttons.nth(i);
      await expect(button).toBeFocused();
      const box = await button.evaluate(async el => {
        await new Promise(requestAnimationFrame);
        const viewport = el.closest("[role=region]");
        const first = el.closest("tr").cells[0].getBoundingClientRect();
        const left = viewport.getBoundingClientRect().left + viewport.clientLeft;
        const rect = el.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return {
          label: el.textContent, width: rect.width, hit: el.contains(hit),
          start: rect.left - (el.closest("th").cellIndex ? first.right : left),
          end: left + viewport.clientWidth - rect.right,
        };
      });
      expect.soft(box.hit && box.start >= -1 && box.end >= -1, JSON.stringify(box)).toBe(true);
    }
  }
});

test("A3 retry actions and recipients fit together above the card breakpoint", { tag: "@cross-browser" }, async ({ page }, info) => {
  await openAdmin(page);
  const ids = edgeCases(info);
  await page.goto(`/emails/batches/${ids.batch}/`);
  await waitForPageFonts(page);
  const region = page.getByRole("region", { name: "Empfänger" });
  const actions = region.getByRole("button", { name: "Erneut versuchen" });
  await expect(actions).toHaveCount(2);
  for (const width of [800, 781, 1024, 1440]) {
    await page.setViewportSize({ width, height: 844 });
    await actions.last().focus();
    const overflow = await region.evaluate(viewport => {
      viewport.scrollLeft = viewport.scrollWidth;
      const left = viewport.getBoundingClientRect().left + viewport.clientLeft;
      return [...viewport.querySelectorAll("tbody tr")].map(row => {
        const address = document.createRange();
        address.selectNodeContents(row.cells[0]);
        return Math.max(0, left - address.getBoundingClientRect().left,
          row.querySelector("button").getBoundingClientRect().right - left - viewport.clientWidth,
          document.documentElement.scrollWidth - document.documentElement.clientWidth);
      });
    });
    expect.soft(Math.max(...overflow), `address and retry at ${width}px`).toBeLessThanOrEqual(1);
  }
});

test("A3 shift identity distinguishes a start from an end at the same time", { tag: "@cross-browser" }, async ({ page }, info) => {
  await openAdmin(page);
  const ids = edgeCases(info);
  await page.setViewportSize({ width: 320, height: 844 });
  await page.goto(`/camps/${ids.camp}/shifts/`);
  const region = page.getByRole("region", { name: "Alle Dienste" });
  const rows = region.locator("tbody tr").filter({ hasText: "Abenddienst" });
  await expect(rows).toHaveCount(4);
  const identity = rows.locator(".row-identity-context");
  await expect(identity.first()).toBeVisible();
  expect.soft(new Set(await identity.allInnerTexts()).size).toBe(4);
  expect.soft(await rows.locator("td:nth-child(4)").allInnerTexts()).toEqual(
    expect.arrayContaining(["ab 13:30", "bis 13:30", "00:00 – 14:00", ""]),
  );
  for (const label of ["ab 13:30", "bis 13:30"]) {
    expect.soft(await identity.filter({ hasText: label }).count()).toBe(1);
    expect.soft(await region.getByRole("row", { name: new RegExp("Abenddienst.*" + label) }).count()).toBe(1);
  }
});

// Measure actual text, including any neighbouring amount that peeks out
// from behind the name. A focused action must also leave the result in view.
function unreadableMoney(view, fraction) {
  if (fraction !== null) {
    view.scrollLeft = fraction === 1 ? view.scrollWidth : fraction * (view.scrollWidth - view.clientWidth);
  }
  const left = view.getBoundingClientRect().left + view.clientLeft;
  const right = left + view.clientWidth;
  const problems = [];
  for (const row of view.querySelectorAll("tbody tr")) {
    const name = row.cells[0].getBoundingClientRect();
    const amounts = [...row.cells].slice(1).filter(cell => cell.textContent.includes("€"));
    for (const cell of amounts) {
      const range = document.createRange();
      range.selectNodeContents(cell.querySelector(".cost-center-result") || cell);
      const text = range.getBoundingClientRect();
      const result = (fraction === 1 || fraction === null) && cell === amounts.at(-1);
      const visible = text.right > name.right + 1 && text.left < right - 1;
      if ((result || visible) && (!text.width || text.left < name.right - 1 || text.right > right + 1)) {
        problems.push([cell.textContent.trim(), text.left - name.right, right - text.right]);
      }
    }
  }
  return problems;
}

async function checkMoneyAtEdge(region, description, action = null) {
  if (action) {
    await action.blur();
    await region.evaluate(view => { view.scrollLeft = 0; });
    await action.focus();
    await expect(action).toBeFocused();
    await expect.poll(() => action.evaluate(el => {
      const view = el.closest("[role=region]");
      const left = view.getBoundingClientRect().left + view.clientLeft;
      const rect = el.getBoundingClientRect();
      return rect.left >= el.closest("tr").cells[0].getBoundingClientRect().right - 1
        && rect.right <= left + view.clientWidth + 1;
    })).toBe(true);
  }
  expect.soft(await region.evaluate(unreadableMoney, action ? null : 1), description).toEqual([]);
}

test("A3 saved V1 and cost results keep their sign at the true end and on action focus",
  { tag: "@cross-browser" }, async ({ page }, info) => {
    await openAdmin(page);
    const ids = edgeCases(info);
    for (const [url, title, role, name] of [
      [`/settlements/runs/${ids.run}/`, "Teilnehmerabrechnungen", "link", "PDF"],
      [`/camps/${ids.camp}/finance-details/`, "Kostenstellenauswertung", "button", "Details"],
    ]) {
      await page.goto(url);
      const region = page.getByRole("region", { name: title });
      const row = region.locator("tbody tr").filter({ hasText: "-39,90 €" }).first();
      await expect(row).toBeVisible();
      if (name === "PDF") {
        await expect(page.getByRole("heading", { level: 1 })).toContainText("V1");
        expect(await region.locator("tbody td:nth-last-child(2)").allTextContents()).toEqual(
          expect.arrayContaining(["-39,90 €", "39,90 €", "-1.234,56 €", "-1.234.567,89 €"]),
        );
      }
      for (const [width, size] of [[320, 16], [320, 20], [320, 24], [360, 24], [390, 24], [768, 20]]) {
        await page.emulateMedia({ forcedColors: size === 20 ? "active" : "none", reducedMotion: "reduce" });
        await page.setViewportSize({ width, height: 844 });
        await page.evaluate(px => { document.documentElement.style.fontSize = px + "px"; }, size);
        await waitForPageFonts(page);
        const label = `${name} at ${width}px, ${size}px text`;
        await checkMoneyAtEdge(region, label);
        await checkMoneyAtEdge(region, label + " focused", row.getByRole(role, { name, exact: true }));
      }
      const header = region.getByRole("columnheader", { name: name === "PDF" ? "Offen" : "Ergebnis" });
      await header.getByRole("button").click();
      await expect(header).toHaveAttribute("aria-sort", "ascending");
      await checkMoneyAtEdge(region, name + " after sorting");
    }
  });

test("A3 no-script amounts and meal plan inputs remain fully readable beside their identity",
  { tag: "@cross-browser" }, async ({ page, browser }, info) => {
    await openAdmin(page);
    const ids = edgeCases(info);
    const plain = await browser.newContext({
      javaScriptEnabled: false, serviceWorkers: "block", storageState: await page.context().storageState(),
      baseURL: new URL(page.url()).origin,
    });
    try {
      const tab = await plain.newPage();
      await tab.goto(`/camps/${ids.camp}/participant-settlements/`);
      const region = tab.getByRole("region", { name: "Teilnehmerabrechnungen" });
      await expect(region.locator("tbody")).toContainText("-39,90 €");
      for (const width of [320, 368, 370, 390]) {
        await tab.setViewportSize({ width, height: 844 });
        await checkMoneyAtEdge(region, `no JS at ${width}px`);
      }
      await tab.setViewportSize({ width: 320, height: 844 });
      await tab.goto(`/camps/${ids.camp}/meals/`);
      await tab.evaluate(() => { document.documentElement.style.fontSize = "24px"; });
      const dinner = tab.getByRole("region", { name: "Caterer-Abendessen" });
      const field = dinner.getByRole("textbox").first();
      await dinner.getByRole("button").first().press("Tab");
      await expect(field).toBeFocused();
      const gap = await field.evaluate(input => {
        const view = input.closest("[role=region]");
        const rect = input.getBoundingClientRect();
        return Math.min(rect.left - input.closest("tr").cells[0].getBoundingClientRect().right,
          view.getBoundingClientRect().right - view.clientLeft - rect.right);
      });
      expect(gap).toBeGreaterThanOrEqual(0);
      await tab.goto(`/camps/${ids.camp}/auswertung/`);
      const items = tab.getByRole("region", { name: "Buchungen je Artikel" });
      await expect(items.locator("tbody")).toContainText("€");
      await checkMoneyAtEdge(items, "no JS article totals");

      await tab.setViewportSize({ width: 640, height: 844 });
      await tab.goto(`/camps/${ids.camp}/shifts/`);
      await tab.evaluate(() => { document.documentElement.style.zoom = "2"; });
      const shifts = tab.getByRole("region", { name: "Alle Dienste" });
      const rows = shifts.locator("tbody tr");
      await rows.first().getByRole("checkbox").focus();
      for (const target of [rows.first().getByRole("link", { name: "Bearbeiten" }), rows.nth(1).getByRole("checkbox")]) {
        await tab.keyboard.press("Tab");
        await expect(target).toBeFocused();
        const visible = await target.evaluate(el => {
          const box = el.getBoundingClientRect();
          const view = el.closest("[role=region]").getBoundingClientRect();
          return box.left >= el.closest("tr").cells[0].getBoundingClientRect().right - 1 && box.right <= view.right;
        });
        expect.soft(visible, "No-script shift action and next checkbox at 200% CSS zoom").toBe(true);
      }
    } finally {
      await plain.close();
    }
  });

test("A3 equal shift names give each checkbox its own date and time",
  { tag: "@cross-browser" }, async ({ page }, info) => {
    await openAdmin(page);
    const ids = edgeCases(info);
    await page.goto(`/camps/${ids.camp}/shifts/`);
    const region = page.getByRole("region", { name: "Alle Dienste" });
    for (const time of ["ab 13:30", "bis 13:30"]) {
      expect.soft(await region.getByRole("checkbox", {
        name: new RegExp("Abenddienst.*[0-9]{2}\\.[0-9]{2}\\.[0-9]{4}.*" + time),
      }).count()).toBe(1);
    }
    const duplicates = region.locator("tbody tr").filter({ hasText: "Küchendienst" });
    await expect(duplicates).toHaveCount(2);
    const labels = duplicates.getByRole("checkbox");
    const numbers = await labels.evaluateAll(inputs => inputs.map(input => input.value));
    for (const [i, number] of numbers.entries()) {
      await expect.soft(labels.nth(i)).toHaveAccessibleName(new RegExp(`Küchendienst.*Nr\\. ${number}\\b`));
      await expect.soft(duplicates.nth(i).locator("td").first()).toContainText("Nr. " + number);
    }
    await expect(region.getByRole("button", { name: /^Name/ })).toBeVisible();
    await region.getByRole("button", { name: /^Name/ }).click();
    for (const number of numbers) {
      await expect(duplicates.locator(`input[value="${number}"]`)).toHaveAccessibleName(new RegExp(`Nr\\. ${number}\\b`));
    }
  });

test("A3 recipients and retries fit at 200% CSS zoom with large text",
  { tag: "@cross-browser" }, async ({ page }, info) => {
    await openAdmin(page);
    const ids = edgeCases(info);
    await page.setViewportSize({ width: 1600, height: 1200 });
    await page.goto(`/emails/batches/${ids.batch}/`);
    await page.evaluate(() => {
      document.documentElement.style.fontSize = "24px";
      document.documentElement.style.zoom = "2";
    });
    await waitForPageFonts(page);
    const region = page.getByRole("region", { name: "Empfänger" });
    const actions = region.getByRole("button", { name: "Erneut versuchen" });
    await expect(actions).toHaveCount(2);
    await actions.last().focus();
    const unreadable = await actions.evaluateAll(buttons => buttons.flatMap(button => {
      const text = document.createRange();
      text.selectNodeContents(button);
      const lines = [...text.getClientRects()].filter(rect => rect.width > 0);
      const address = button.closest("tr").cells[0];
      const fits = address.scrollWidth <= address.clientWidth + 1 && button.scrollWidth <= button.clientWidth + 1;
      return fits && lines.length > 0 && lines.length <= 2 ? [] : [lines.length];
    }));
    expect(unreadable, "The retry label fits as two whole words").toEqual([]);
    expect(await region.evaluate(view => view.scrollWidth - view.clientWidth)).toBeLessThanOrEqual(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1601);
  });

test("A3 comparing money at intermediate scroll positions never exposes a numeric fragment",
  { tag: "@cross-browser" }, async ({ page }, info) => {
    await openAdmin(page);
    const ids = edgeCases(info);
    for (const [url, title] of [
      [`/camps/${ids.camp}/participant-settlements/`, "Teilnehmerabrechnungen"],
      [`/camps/${ids.camp}/finance-details/`, "Gespeicherte Abrechnungsläufe"],
      [`/camps/${ids.camp}/auswertung/`, "Buchungen je Artikel"],
      [`/participants/${ids.person}/?section=automatic`, "Automatische Abrechnungspositionen"],
    ]) {
      await page.goto(url);
      const view = page.getByRole("region", { name: title, exact: true });
      await expect(view.locator("tbody")).toContainText("€");
      for (const [width, size] of [[320, 16], [390, 16], [768, 16], [768, 24]]) {
        await page.setViewportSize({ width, height: 844 });
        await page.evaluate(px => { document.documentElement.style.fontSize = px + "px"; }, size);
        await waitForPageFonts(page);
        await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
        for (const fraction of [0, .17, .48, .72, .91, 1]) {
          const clipped = await view.evaluate(unreadableMoney, fraction);
          expect.soft(clipped, `${title} at ${width}px, ${size}px text, ${fraction}`).toEqual([]);
        }
      }
    }
  });

test("A3 saved runs keep every tabbed PDF and sort button above the bottom navigation",
  { tag: "@cross-browser" }, async ({ page }, info) => {
    await openAdmin(page);
    const ids = edgeCases(info);
    for (const [width, height] of [[320, 568], [320, 844], [1024, 768]]) {
      await page.setViewportSize({ width, height });
      await page.goto(`/settlements/runs/${ids.run}/`);
      await waitForPageFonts(page);
      const region = page.getByRole("region", { name: "Teilnehmerabrechnungen" });
      await expect(region.getByRole("link", { name: "PDF", exact: true })).toHaveCount(5);
      await expect(region.locator("thead button")).toHaveCount(6);
      const controls = region.locator("thead button, tbody a[data-pdf-preview]");
      const total = await controls.count();
      const visited = [];
      // Start at the document entry. Locator.focus() and automatic scrolling
      // before a click would skip the native Tab path that exposed this issue.
      for (let step = 0; step < 50 && visited.length < total; step++) {
        await page.keyboard.press("Tab");
        const current = await controls.evaluateAll(async elements => {
          const index = elements.indexOf(document.activeElement);
          if (index < 0) return null;
          await new Promise(requestAnimationFrame);
          const el = elements[index];
          const box = el.getBoundingClientRect();
          const bar = document.querySelector(".admin-bottom-nav").getBoundingClientRect();
          const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
          return { index, label: el.textContent.trim(), hit: el.contains(hit), bottom: box.bottom, bar: bar.top };
        });
        if (!current) continue;
        visited.push(current.index);
        // Leave room for the focus ring, allowing one pixel for rounding.
        expect.soft(current.hit && current.bottom <= current.bar - 4,
          `${width}×${height}, Tab ${step + 1}: ${JSON.stringify(current)}`).toBe(true);
      }
      expect(visited).toEqual(Array.from({ length: total }, (_, index) => index));
    }
  });

test("A3 meal plan keyboard focus keeps the saved multiline dinner field above the mobile bar at double zoom",
  { tag: "@cross-browser" }, async ({ page }, info) => {
    await openAdmin(page);
    const ids = edgeCases(info);
    await page.setViewportSize({ width: 640, height: 844 });
    await page.goto(`/camps/${ids.camp}/meals/`);
    const plan = page.getByRole("region", { name: "Caterer-Abendessen" }).getByRole("textbox").nth(1);
    const menu = "Suppe\nSalat\nObst";
    await plan.fill(menu);
    await page.getByRole("button", { name: "Speiseplan speichern", exact: true }).click();
    await expect(page.getByRole("status").filter({ hasText: "Speiseplan wurde gespeichert." })).toBeVisible();
    await expect(plan).toHaveValue(menu);
    await page.reload();
    await expect(plan).toHaveValue(menu);
    await page.evaluate(() => {
      document.documentElement.style.fontSize = "24px";
      document.documentElement.style.zoom = "2";
    });
    await expect(page.locator("html")).toHaveCSS("font-size", "24px");
    await waitForPageFonts(page);

    // Start at the document entry. Focusing the field directly changes native scrolling.
    for (let i = 0; i < 62; i++) {
      await page.keyboard.press("Tab");
      if (await plan.evaluate(el => el === document.activeElement)) break;
    }
    await expect(plan).toBeFocused();
    const overlap = () => plan.evaluate(el => {
      const field = el.getBoundingClientRect();
      const bar = document.querySelector(".admin-bottom-nav").getBoundingClientRect();
      return field.bottom - bar.top;
    });
    await expect.poll(overlap).toBeLessThanOrEqual(0);
    await page.keyboard.press("Control+End");
    await expect.poll(overlap).toBeLessThanOrEqual(0);
    await expect(plan).toBeFocused();
    await expect(plan).toHaveValue(menu);
  });
