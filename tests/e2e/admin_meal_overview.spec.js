const { openCampGroup } = require("./kioskAccess");
const { fillSetupToken, expect, test, waitForPageFonts } = require("./fixtures");
const { configureCampKioskAccess, openKiosk } = require("./kioskAccess");
const {
  isAllowedAdminMobileCancelledFailure,
  isBenignPageRequestFailure,
  requestFailureDetails,
} = require("./requestFailureFilter");

test.use({ serviceWorkers: "block" });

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

function germanDateValue(date) {
  const { year, month, day } = berlinDateParts(date);
  return `${day}.${month}.${year}`;
}

test("date helpers use the Europe/Berlin calendar date", () => {
  const instant = new Date("2026-08-17T22:30:00Z");

  expect(dateInputValue(instant)).toBe("2026-08-18");
  expect(germanDateValue(instant)).toBe("18.08.2026");
});

async function setupFirstAdmin(page) {
  await page.goto("/setup/");
  if (page.url().includes("/login/")) {
    // The setup redirect has already loaded the login form.
    await page.locator("#id_username").fill("admin");
    await page.locator("#id_password").fill("strong-test-pass-123");
    await waitForPageFonts(page, /\/login\/$/);
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
    return;
  }
  await expect(page).toHaveURL(/\/setup\/?$/);
  await page.locator("#id_username").fill("admin");
  await page.locator("#id_email").fill("admin@example.test");
  await page.locator("#id_password1").fill("strong-test-pass-123");
  await page.locator("#id_password2").fill("strong-test-pass-123");
  await fillSetupToken(page);
  await page.getByRole("button", { name: "Admin anlegen" }).click();
}

test("meal overview highlights separate breakfast and dinner totals before daily controls", async ({ page }) => {
  await setupFirstAdmin(page);
  await createMealScenario(page, `Übersichtslager ${Date.now()}`);
  await openCampGroup(page, "participants");
  await page.getByRole("link", { name: "Essensübersicht" }).first().click();

  const summary = page.getByRole("region", { name: "Mahlzeiten für den nächsten Tag" });
  await expect(summary.getByText("Frühstück", { exact: true })).toBeVisible();
  await expect(summary.getByText("Abendessen", { exact: true })).toBeVisible();
  await expect(summary.getByText("Noch zu bestellen", { exact: true })).toBeVisible();
  await expect(summary).toContainText("0 Portionen");
  await expect(page.getByRole("heading", { name: "Abendessen · Tagessteuerung" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Caterer-Abendessen" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Frühstücksvorbestellungen" })).toBeVisible();
});

async function createMealScenario(page, campName = `Detail-Lager ${Date.now()}`) {
  const startDate = new Date();
  const endDate = addDays(startDate, 2);
  await waitForPageFonts(page, /\/camps\/$/);
  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await page.getByLabel("Name").fill(campName);
  await page.getByLabel("Jahr").fill(dateInputValue(startDate).slice(0, 4));
  await page.getByLabel("Beginn").fill(dateInputValue(startDate));
  await page.getByLabel(/^Ende:?$/).fill(dateInputValue(endDate));
  await page.getByRole("button", { name: "Speichern" }).click();
  await configureCampKioskAccess(page);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Preise verwalten" }).first().click();
  await page.locator('input[name="meal-breakfast_adult_price"]').fill("5.00");
  await page.locator('input[name="meal-dinner_adult_price"]').fill("7.00");
  await page.getByRole("button", { name: "Standardpreise speichern" }).click();
  await expect(page.getByText("Standardpreise für Verpflegung wurden gespeichert.")).toBeVisible();
  await waitForPageFonts(page, /\/prices\/$/);
  await page.getByRole("link", { name: "Fliegerlager-Abrechnung" }).click();
  await waitForPageFonts(page, /\/camps\/$/);
  await page.getByRole("link", { name: campName, exact: true }).click();
  await waitForPageFonts(page, /\/camps\/\d+\/$/);
  return { campName, bookingDate: addDays(startDate, 1) };
}

test("Admin meal overview keeps dinner and breakfast details separate and keyboard accessible", async ({ page }) => {
  await setupFirstAdmin(page);

  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await page.getByLabel("Name").fill("Detail-Lager");
  await page.getByLabel("Jahr").fill("2026");
  await page.getByLabel("Beginn").fill("2026-07-01");
  await page.getByLabel(/^Ende:?$/).fill("2026-07-02");
  await page.getByRole("button", { name: "Speichern" }).click();
  await openCampGroup(page, "participants");
  await page.getByRole("link", { name: "Essensübersicht" }).first().click();

  const dinner = page.locator('[data-meal-section="dinner"]');
  const breakfast = page.locator('[data-meal-section="breakfast"]');
  await expect(dinner).toBeVisible();
  await expect(breakfast).toBeVisible();
  await expect(dinner.getByRole("heading", { name: "Caterer-Abendessen" })).toBeVisible();
  await expect(breakfast.getByRole("heading", { name: "Frühstücksvorbestellungen" })).toBeVisible();
  await expect(dinner.locator("[data-meal-section='breakfast']")).toHaveCount(0);
  await expect(breakfast.locator("[data-meal-section='dinner']")).toHaveCount(0);
  await expect(page.locator('[data-meal-section="combined"]')).toHaveCount(0);
  await expect(page.locator('[data-meal-calendar="dinner"]')).toHaveCount(1);

  const breakfastDay = breakfast.getByRole("button", { name: /01\.07\.2026/ }).first();
  await breakfastDay.focus();
  await expect(breakfastDay).toBeFocused();
  await page.keyboard.press("Enter");
  const dialog = page.locator("#breakfast-detail-20260701");
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Schließen" })).toBeFocused();
  await expect(dialog.getByText("Keine Buchungen für diesen Tag.")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(breakfastDay).toBeFocused();

  const dinnerDay = dinner.getByRole("button", { name: /01\.07\.2026/ }).first();
  await dinnerDay.click();
  const dinnerDialog = page.locator("#dinner-detail-20260701");
  await expect(dinnerDialog).toBeVisible();
  await expect(dinnerDialog.getByText("Keine Buchungen für diesen Tag.")).toBeVisible();
  await dinnerDialog.getByRole("button", { name: "Schließen" }).click();
  await expect(dinnerDialog).toBeHidden();
  await expect(dinnerDay).toBeFocused();
});

test("Admin meal overview locks a dynamic dinner day without breakfast controls", async ({ page }) => {
  await setupFirstAdmin(page);
  const today = new Date();
  const startDate = addDays(today, -1);
  const endDate = addDays(today, 1);
  const campName = `Dynamisches Essenslager ${Date.now()}`;
  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await page.getByLabel("Name").fill(campName);
  await page.getByLabel("Jahr").fill(dateInputValue(startDate).slice(0, 4));
  await page.getByLabel("Beginn").fill(dateInputValue(startDate));
  await page.getByLabel(/^Ende:?$/).fill(dateInputValue(endDate));
  await page.getByRole("button", { name: "Speichern" }).click();
  await openCampGroup(page, "participants");
  await page.getByRole("link", { name: "Essensübersicht" }).first().click();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ colorScheme: "dark" });

  const dinner = page.locator('[data-meal-calendar="dinner"]');
  await expect(dinner).toContainText("Vergangen");
  await expect(dinner).toContainText("Offen");
  const currentDate = germanDateValue(today);
  const lock = dinner.getByRole("button", { name: new RegExp(`${currentDate}.*Sperren|Sperren.*${currentDate}`) });
  await expect(lock).toBeVisible();
  await lock.click();
  await expect(dinner).toContainText("Gesperrt");
  await expect(dinner.getByRole("button", { name: new RegExp(`${currentDate}.*Entsperren|Entsperren.*${currentDate}`) })).toBeVisible();
  await expect(page.locator('[data-meal-section="breakfast"] button', { hasText: /Sperren|Entsperren/ })).toHaveCount(0);
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
});

test("persisted breakfast and dinner bookings retain accessible mobile details for long names @cross-browser", async ({ page, browser, baseURL }) => {
  test.slow();
  const longName = "Alexandra MitEinemSehrLangenNachnamenFuerOverflow";

  const trackPageIssues = (trackedPage) => {
    const browserErrors = [];
    const failedRequests = [];
    trackedPage.on("console", (message) => {
      if (message.type() === "error") browserErrors.push(message.text());
    });
    trackedPage.on("pageerror", (error) => browserErrors.push(error.message));
    trackedPage.on("requestfailed", (request) => {
      const details = requestFailureDetails(request);
      if (
        !isBenignPageRequestFailure(details) &&
        !isAllowedAdminMobileCancelledFailure(details)
      ) {
        failedRequests.push(`${details.method} ${details.url}`);
      }
    });
    return () => {
      expect(browserErrors).toEqual([]);
      expect(failedRequests).toEqual([]);
    };
  };
  const assertAdminPageClean = trackPageIssues(page);

  await setupFirstAdmin(page);
  const campName = `E2E Meal Overview Long Names ${Date.now()}`;
  await createMealScenario(page, campName);
  const campPath = new URL(page.url()).pathname;

  const kioskContext = await browser.newContext({
    baseURL,
    serviceWorkers: "block",
  });
  const kioskPage = await kioskContext.newPage();
  const assertKioskPageClean = trackPageIssues(kioskPage);

  try {
    await page.locator('[data-kpi="people"]').click();
    await waitForPageFonts(page, url => url.searchParams.get("bereich") === "teilnehmende");
    await page.getByRole("link", { name: "Teilnehmer anlegen" }).click();
    await page.getByLabel("Vorname").fill("Alexandra");
    await page.getByLabel("Nachname").fill(longName);
    await page.getByRole("button", { name: "Speichern" }).click();
    await page.locator(".participant-more-actions > summary").click();
    await page.getByRole("link", { name: "PIN setzen", exact: true }).click();
    await page.getByLabel("Neue PIN").fill("123456");
    await page.getByRole("button", { name: "Speichern", exact: true }).click();
    await expect(page.getByText("Teilnehmer-PIN wurde gesetzt.")).toBeVisible();

    await openKiosk(kioskPage);
    await kioskPage.getByLabel("Teilnehmer").selectOption({ label: `Alexandra ${longName}` });
    await kioskPage.getByLabel("PIN:", { exact: true }).fill("123456");
    await kioskPage.getByRole("button", { name: "Anmelden", exact: true }).click();
    await expect(kioskPage).toHaveURL(/\/kiosk\/$/);
    await kioskPage.locator('[data-kiosk-card="food"] [data-food-button][data-meal-type="breakfast"]').click();
    await kioskPage.locator("dialog#food-dialog").getByRole("button", { name: "Für später vorbestellen" }).click();
    await kioskPage.locator("dialog#breakfast-meal-dialog input[data-breakfast-meal-date-checkbox]:not([disabled])").first().check();
    await kioskPage.locator("dialog#breakfast-meal-dialog").getByRole("button", { name: "Frühstücksvorbestellung speichern" }).click();
    await expect(kioskPage.getByText(/Essensanmeldung wurde für 1 Tag und 1 Person gespeichert\./)).toBeVisible();
    await kioskPage.evaluate(() => document.fonts.ready.then(() => undefined));
    await kioskPage.goto("/kiosk/");
    await kioskPage.locator('[data-kiosk-card="food"] [data-dialog-target="meal-calendar-dialog"]').click();
    await kioskPage.locator("dialog#meal-calendar-dialog").getByRole("button", { name: "Essen buchen" }).click();
    await kioskPage.locator("dialog#meal-dialog input[data-meal-date-checkbox]:not([disabled])").first().check();
    await kioskPage.locator("dialog#meal-dialog").getByRole("button", { name: "Weiter" }).click();
    await kioskPage.locator("dialog#meal-dialog").getByRole("button", { name: "Essensanmeldung speichern" }).click();
    const mealDialog = kioskPage.locator("#meal-dialog");
    if (await mealDialog.evaluate((dialog) => dialog.open)) {
      await mealDialog.locator("#meal-dialog-close").click();
      await expect(mealDialog).toBeHidden();
    }
    const mealCalendarDialog = kioskPage.locator("#meal-calendar-dialog");
    await expect(mealCalendarDialog).toBeVisible();
    await mealCalendarDialog.getByRole("button", { name: "Schließen" }).click();
    await expect(mealCalendarDialog).toBeHidden();
    await kioskPage.getByRole("button", { name: "Abmelden" }).first().click();
    await expect(kioskPage).toHaveURL(/\/kiosk\/login\/?$/);

    assertAdminPageClean();
    assertKioskPageClean();
  } finally {
    // WebKit can report browser teardown diagnostics as this context closes.
    // Keep them separate from the admin page, which has its own live assertions.
    await kioskContext.close();
  }
  await page.goto(campPath);
  await openCampGroup(page, "participants");
  await page.getByRole("link", { name: "Essensübersicht" }).first().click();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ colorScheme: "dark" });

  const lockButton = page.locator('[data-meal-calendar="dinner"]').getByRole("button", { name: /Sperren/ }).first();
  await expect(lockButton).toBeVisible();
  await lockButton.focus();
  await expect(lockButton).toBeFocused();

  const breakfast = page.locator('[data-meal-section="breakfast"]');
  const breakfastDay = breakfast
    .locator("tbody tr:has(td strong:text-is('1'))")
    .getByRole("button", { name: /^\d{2}\.\d{2}\.\d{4}$/ });
  await breakfastDay.click();
  const dialog = page.locator("dialog:visible").last();
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText(`Alexandra ${longName}`);
  await expect(dialog).toContainText("Bestellungen: 1");
  await expect(dialog.locator(".kiosk-table__wrapper")).toHaveCSS("overflow-x", "auto");
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
  await dialog.getByRole("button", { name: "Schließen" }).click();
  await expect(breakfastDay).toBeFocused();

  const dinner = page.locator('[data-meal-section="dinner"]');
  const dinnerDay = dinner
    .locator("tbody tr:has(td strong:text-is('1'))")
    .getByRole("button", { name: /^\d{2}\.\d{2}\.\d{4}$/ });
  await dinnerDay.click();
  const dinnerDialog = page.locator("dialog:visible").last();
  await expect(dinnerDialog).toContainText(`Alexandra ${longName}`);
  await expect(dinnerDialog).toContainText("Bestellungen: 1");
  await dinnerDialog.getByRole("button", { name: "Schließen" }).click();
  await expect(dinnerDay).toBeFocused();
  assertAdminPageClean();
});
