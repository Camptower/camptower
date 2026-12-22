const fs = require("fs");
const { fillSetupToken, expect, test, waitForPageFonts } = require("./fixtures");
const { openAppearanceSwitch, openCampGroup } = require("./kioskAccess");
const {
  isAllowedAdminMobileCancelledFailure,
  isBenignPageRequestFailure,
  requestFailureDetails,
} = require("./requestFailureFilter");

const { syntheticPdfBuffer } = require("./syntheticPdf");

test.use({ serviceWorkers: "block" });

function trackBrowserIssues(page) {
  const consoleErrors = [];
  const pageErrors = [];
  const failedRequests = [];
  const badResponses = [];

  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });
  page.on("pageerror", (error) => pageErrors.push(error.message));
  page.on("requestfailed", (request) => {
    const details = requestFailureDetails(request);
    if (!isAllowedAdminMobileCancelledFailure(details) && !isBenignPageRequestFailure(details)) {
      failedRequests.push(`${details.method} ${details.url} (${details.errorText})`);
    }
  });
  page.on("response", (response) => {
    if (response.status() >= 400 && !response.url().endsWith("/favicon.ico")) {
      badResponses.push(`${response.status()} ${response.url()}`);
    }
  });

  return { consoleErrors, pageErrors, failedRequests, badResponses };
}

async function setupFirstAdmin(page) {
  await page.goto("/setup/");
  if (page.url().includes("/login/")) {
    await page.locator("#id_username").fill("admin@example.test");
    await page.locator("#id_password").fill("strong-test-pass-123");
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
    await expect(page).toHaveURL(/\/camps\/?$/);
    await page.waitForLoadState("load");
    return;
  }
  await expect(page).toHaveURL(/\/setup\/?$/);
  await page.locator("#id_username").fill("admin");
  await page.locator("#id_email").fill("admin@example.test");
  await page.locator("#id_password1").fill("strong-test-pass-123");
  await page.locator("#id_password2").fill("strong-test-pass-123");
  await fillSetupToken(page);
  await page.getByRole("button", { name: "Admin anlegen" }).click();
  await expect(page).toHaveURL(/\/camps\/?$/);
  await page.waitForLoadState("load");
}

async function createParticipant(page, campId, data) {
  await page.goto(`/camps/${campId}/participants/new/`);
  await page.locator("#id_first_name").fill(data.firstName);
  await page.locator("#id_last_name").fill(data.lastName);
  await page.locator("#id_birth_date").fill(data.birthDate);
  if (data.postalCode !== undefined) {
    await page.locator("#id_postal_code").fill(data.postalCode);
  }
  if (data.gender) {
    await page.locator("#id_gender").selectOption(data.gender);
  }
  if (data.kjfpRole) {
    await page.locator("#id_kjfp_role").selectOption(data.kjfpRole);
  }
  await page.locator("#id_arrival_date").fill(data.arrivalDate);
  await page.locator("#id_departure_date").fill(data.departureDate);
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: `${data.firstName} ${data.lastName}` })).toBeVisible();
  await page.waitForLoadState("load");
  return page.url().match(/\/participants\/(\d+)\//)[1];
}

async function createAndApproveExpense(page, campId, { category, description, amount, paidOn, costCenter, withReceipt }) {
  const expensesUrl = new RegExp(`/camps/${campId}/expenses/$`);
  await expect(page).toHaveURL(expensesUrl);
  await waitForPageFonts(page, expensesUrl);
  const createLink = page.getByRole("link", { name: "Auslage erfassen" });
  await page.goto(await createLink.getAttribute("href"));
  await page.locator("#id_category").selectOption(category);
  await page.locator("#id_description").fill(description);
  await page.locator("#id_amount").fill(amount);
  await page.locator("#id_paid_on").fill(paidOn);
  if (withReceipt) {
    await page.locator("#id_receipt").setInputFiles({
      name: "beleg-beispiel.pdf",
      mimeType: "application/pdf",
      buffer: syntheticPdfBuffer(),
    });
  }
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page).toHaveURL(expensesUrl);
  await waitForPageFonts(page, expensesUrl);

  const approveRow = page.locator("tr", { hasText: description });
  await approveRow.getByRole("link", { name: "Genehmigen & Umlegen" }).click();
  await page.waitForLoadState("load");
  await page.locator("#id_allocation_method").selectOption("cost_center");
  await page.locator("#id_cost_center").selectOption(costCenter);
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page).toHaveURL(expensesUrl);
  await waitForPageFonts(page, expensesUrl);
}

async function setTheme(page, targetTheme) {
  const current = await page.evaluate(() => document.documentElement.dataset.theme);
  if (current !== targetTheme) {
    await (await openAppearanceSwitch(page, "Dunkles Farbschema")).click();
    await page.keyboard.press("Escape");
  }
  await expect(page.locator("html")).toHaveAttribute("data-theme", targetTheme);
}

test("KJFP export and pre-check view supports desktop, mobile, light/dark themes, keyboard focus, and valid downloads", { tag: "@cross-browser" }, async ({ page }) => {
  test.slow();
  const issues = trackBrowserIssues(page);
  await setupFirstAdmin(page);
  await waitForPageFonts(page, /\/camps\/?$/);

  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await page.waitForLoadState("load");
  const campName = `Sommerlager Beispielhausen ${Date.now()}`;
  await page.getByLabel("Name").fill(campName);
  await page.getByLabel("Jahr").fill("2026");
  await page.getByLabel("Beginn").fill("2026-07-01");
  await page.getByLabel(/^Ende:?$/).fill("2026-07-05");
  await page.locator("#id_is_active").uncheck();
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page).toHaveURL(/\/camps\/(\d+)\/$/);
  await waitForPageFonts(page, /\/camps\/\d+\/$/);
  const campId = page.url().match(/\/camps\/(\d+)\//)[1];

  // Avoid canceling the overview's late-loading font when navigating to participant creation.
  await page.evaluate(async () => {
    await document.fonts.ready;
  });
  await createParticipant(page, campId, {
    firstName: "Mia",
    lastName: "Beispiel",
    birthDate: "2012-05-10",
    postalCode: "12345",
    gender: "w",
    arrivalDate: "2026-07-01",
    departureDate: "2026-07-05",
  });
  const missingPlzId = await createParticipant(page, campId, {
    firstName: "Jonas",
    lastName: "Muster",
    birthDate: "2010-08-20",
    postalCode: "",
    gender: "m",
    arrivalDate: "2026-07-01",
    departureDate: "2026-07-05",
  });
  await createParticipant(page, campId, {
    firstName: "Laura",
    lastName: "Leitung",
    birthDate: "1995-03-15",
    postalCode: "12345",
    gender: "w",
    kjfpRole: "L",
    arrivalDate: "2026-07-01",
    departureDate: "2026-07-05",
  });
  const guardianId = await createParticipant(page, campId, {
    firstName: "Sabine",
    lastName: "Beispiel",
    birthDate: "1985-04-01",
    postalCode: "12345",
    gender: "w",
    arrivalDate: "2026-07-01",
    departureDate: "2026-07-05",
  });

  // Add eligible child family member via Django Admin
  await page.goto("/admin/billing/participantfamilymember/add/", { waitUntil: "networkidle" });
  await page.locator("#id_guardian").selectOption(guardianId);
  await page.locator("#id_first_name").fill("Lukas");
  await page.locator("#id_last_name").fill("Beispiel");
  await page.locator("#id_role").selectOption("child");
  await page.locator("#id_birth_date").fill("2015-06-12");
  await page.locator("#id_postal_code").fill("12345");
  await page.locator("#id_gender").selectOption("m");
  await page.locator('input[name="_save"]').click();
  await expect(page).toHaveURL(/\/admin\/billing\/participantfamilymember\/$/);
  await page.waitForLoadState("networkidle");

  await page.goto(`/camps/${campId}/`);
  await openCampGroup(page, "finance");
  await page.locator('details[data-camp-nav-group="finance"]').getByRole("link", { name: /^Auslagen(?:\s|$)/ }).click();

  await createAndApproveExpense(page, campId, {
    category: "Miete/sonstiges",
    description: "Leitungsvergütung Beispielhausen",
    amount: "200.00",
    paidOn: "2026-07-02",
    costCenter: "leader_compensation",
    withReceipt: true,
  });
  await createAndApproveExpense(page, campId, {
    category: "Verbrauchsmaterial",
    description: "Bastelmaterial Beispiel",
    amount: "85.00",
    paidOn: "2026-07-03",
    costCenter: "materials",
    withReceipt: true,
  });
  await createAndApproveExpense(page, campId, {
    category: "Unterkunft/Verpflegung",
    description: "Brötchen ohne Beleg",
    amount: "45.00",
    paidOn: "2026-07-04",
    costCenter: "food_breakfast",
    withReceipt: false,
  });

  await page.goto(`/camps/${campId}/`);
  const reports = page.locator('#admin-sidebar-items [data-camp-nav-group="reports"]');
  await reports.locator("summary").press("Enter");
  await expect(reports).toHaveAttribute("open", "");
  const kjfpLink = reports.getByRole("link", { name: "KJFP-Export", exact: true });
  await expect(kjfpLink).toBeVisible();
  await kjfpLink.click();
  await expect(page).toHaveURL(new RegExp(`/camps/${campId}/export/kjfp/$`));
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("heading", { name: "KJFP-Export & Vorab-Prüfung" })).toBeVisible();

  const viewports = [
    { width: 1280, height: 900 },
    { width: 390, height: 844 },
  ];
  for (const viewport of viewports) {
    await page.setViewportSize(viewport);
    for (const theme of ["light", "dark"]) {
      await setTheme(page, theme);

      const overflow = await page.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
      }));
      expect(overflow.scrollWidth, `${viewport.width}px ${theme} horizontal overflow`).toBeLessThanOrEqual(
        overflow.innerWidth + 1,
      );

      // KPI metrics visible
      const metrics = page.locator('[aria-label="KJFP-Kennzahlen"]');
      await expect(metrics).toBeVisible();
      await expect(metrics.locator(".metric")).toHaveCount(4);
      await expect(metrics.getByText("Förderfähige TN (6–20 J.)", { exact: true })).toBeVisible();
      await expect(metrics.getByText("Teilnehmertage", { exact: true })).toBeVisible();
      await expect(metrics.getByText("Förderfähige Ausgaben", { exact: true })).toBeVisible();
      await expect(metrics.getByText("Rechnerischer Höchstzuschuss", { exact: true })).toBeVisible();

      // Vorab-Prüfung badges including intentional missing PLZ warning
      await expect(page.locator("#kjfp-checks").getByRole("heading", { name: "Vorab-Prüfung (Plausibilität)" })).toBeVisible();
      await expect(page.locator("#kjfp-checks .status-badge--warning").first()).toBeVisible();
      await expect(page.locator("#kjfp-checks")).toContainText("PLZ");

      // All 5 KJFP categories visible
      const categoriesRegion = page.getByRole("region", { name: "KJFP-Ausgabenkategorien" });
      await expect(categoriesRegion).toBeVisible();
      for (const categoryLabel of [
        "Unterkunft und Verpflegung",
        "Leiter/innen-Vergütung",
        "Fahrtkosten",
        "Verbrauchsmaterial",
        "Miete, Sonstiges",
      ]) {
        await expect(categoriesRegion).toContainText(categoryLabel);
      }

      // Belegliste & Teilnahmeliste & direct edit links
      const receiptsSection = page.locator("#kjfp-receipts");
      await expect(receiptsSection.getByRole("heading", { name: "Belegliste", exact: true })).toBeVisible();
      await expect(receiptsSection).toContainText("Leitungsvergütung Beispielhausen");
      await expect(receiptsSection.getByText("Beleg fehlt", { exact: true }).first()).toBeVisible();

      const participantsSection = page.locator("#kjfp-participants");
      await expect(participantsSection.getByRole("heading", { name: "Teilnahmeliste (Vorschau)", exact: true })).toBeVisible();
      await expect(participantsSection).toContainText("Mia Beispiel");
      await expect(participantsSection).toContainText("Lukas Beispiel");
      await expect(participantsSection).toContainText("Laura Leitung");
      await expect(participantsSection.locator(`a[href="/participants/${missingPlzId}/edit/"]`)).toBeVisible();
      await expect(participantsSection.locator(`a[href^="/participants/${guardianId}/family/"]`)).toBeVisible();
    }
  }

  // Keyboard focus visibility on download actions via Tab navigation
  await page.setViewportSize({ width: 1280, height: 900 });
  await setTheme(page, "light");
  const toolbarActions = page.locator(".camp-overview > .toolbar .actions");
  const backLink = page.getByRole("navigation", { name: "Lagerbereich" }).getByRole("link", { name: /Zur Lagerübersicht/ });
  const xlsxButton = toolbarActions.getByRole("link", { name: /Excel-Arbeitsmappe/ });
  const zipButton = toolbarActions.getByRole("link", { name: /KJFP-Paket herunterladen/ });
  await xlsxButton.focus();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Tab");
  await expect(xlsxButton).toBeFocused();
  expect(await xlsxButton.evaluate((el) => getComputedStyle(el).outlineStyle)).not.toBe("none");

  await page.keyboard.press("Tab");
  await expect(zipButton).toBeFocused();
  expect(await zipButton.evaluate((el) => getComputedStyle(el).outlineStyle)).not.toBe("none");
  await expect(backLink).toHaveAttribute("href", `/camps/${campId}/`);

  // Zero failed requests or console/HTTP errors across all desktop/mobile light/dark interactions
  expect(issues.consoleErrors).toEqual([]);
  expect(issues.pageErrors).toEqual([]);
  expect(issues.failedRequests).toEqual([]);
  expect(issues.badResponses).toEqual([]);

  // Verify XLSX and ZIP downloads return HTTP 200, are non-empty, and start with PK magic bytes
  const [xlsxResponse, xlsxDownload] = await Promise.all([
    page.waitForResponse((response) => response.url().endsWith("/export/kjfp/workbook.xlsx")),
    page.waitForEvent("download"),
    xlsxButton.click(),
  ]);
  expect(xlsxResponse.status()).toBe(200);
  expect(xlsxDownload.suggestedFilename()).toBe("kjfp-daten-2026.xlsx");
  const xlsxBytes = fs.readFileSync(await xlsxDownload.path());
  expect(xlsxBytes.length).toBeGreaterThan(500);
  expect(xlsxBytes[0]).toBe(0x50);
  expect(xlsxBytes[1]).toBe(0x4b);

  const [zipResponse, zipDownload] = await Promise.all([
    page.waitForResponse((response) => response.url().endsWith("/export/kjfp/paket.zip")),
    page.waitForEvent("download"),
    zipButton.click(),
  ]);
  expect(zipResponse.status()).toBe(200);
  expect(zipDownload.suggestedFilename()).toBe("kjfp-paket-2026.zip");
  const zipBytes = fs.readFileSync(await zipDownload.path());
  expect(zipBytes.length).toBeGreaterThan(500);
  expect(zipBytes[0]).toBe(0x50);
  expect(zipBytes[1]).toBe(0x4b);

  const unexpectedDownloadFailures = issues.failedRequests.filter(
    (entry) =>
      !/\/export\/kjfp\/(workbook\.xlsx|paket\.zip)\b.*\((?:net::)?(?:ERR_ABORTED|NS_BINDING_ABORTED|Frame load interrupted)\)/.test(
        entry,
      ),
  );
  expect(issues.consoleErrors).toEqual([]);
  expect(issues.pageErrors).toEqual([]);
  expect(unexpectedDownloadFailures).toEqual([]);
  expect(issues.badResponses).toEqual([]);
});
