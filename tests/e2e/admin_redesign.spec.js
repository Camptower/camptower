const { openCampGroup, openAppearanceSwitch } = require("./kioskAccess");
const { execFileSync } = require("node:child_process");
const { existsSync } = require("node:fs");
const { e2eDatabaseUrl, expect, test } = require("./fixtures");

async function signInApplicationAdmin(page) {
  await page.goto("/setup/");
  if (await page.getByRole("heading", { name: "Ersteinrichtung" }).isVisible().catch(() => false)) {
    await page.locator("#id_username").fill("admin");
    await page.locator("#id_email").fill("admin@example.test");
    await page.locator("#id_password1").fill("strong-test-pass-123");
    await page.locator("#id_password2").fill("strong-test-pass-123");
    await page.getByRole("button", { name: "Admin anlegen" }).click();
    await expect(page).toHaveURL(/\/camps\/?$/);
    return;
  }
  await page.goto("/login/");
  if (await page.getByRole("heading", { name: "CampTower" }).isVisible().catch(() => false)) {
    await page.getByLabel("Benutzername oder E-Mail:").fill("admin@example.test");
    await page.getByLabel("Passwort:").fill("strong-test-pass-123");
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  }
  await expect(page).toHaveURL(/\/camps\/?$/);
}

async function setupAdminWithCamp(page) {
  await signInApplicationAdmin(page);
  await page.goto("/camps/");
  await page.getByRole("link", { name: "Lager anlegen" }).click();
  const campName = `Übersicht ${Date.now()}`;
  await page.getByLabel("Name").fill(campName);
  await page.getByLabel("Jahr").fill(String(new Date().getFullYear()));
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: "Übersicht", exact: true })).toBeVisible();
  return { campUrl: page.url() };
}

async function createParticipant(page, campUrl, firstName, lastName) {
  await page.goto(campUrl);
  await page.locator('[data-kpi="people"]').click();
  await page.getByRole("link", { name: "Teilnehmer anlegen" }).click();
  await page.getByLabel("Vorname").fill(firstName);
  await page.getByLabel("Nachname").fill(lastName);
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByRole("heading", { name: `${firstName} ${lastName}` })).toBeVisible();
}

test("profile and settings open independently above an unchanged header", { tag: "@cross-browser" }, async ({ page }) => {
  await signInApplicationAdmin(page);
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("/camps/");
    const profile = page.locator(".admin-profile-menu > summary");
    const settings = page.locator(".admin-global-menu > summary");
    const header = page.locator(".admin-topbar");
    const originalHeight = (await header.boundingBox()).height;
    const url = page.url();
    for (const [trigger, link] of [
      [profile, page.getByRole("link", { name: /: Profileinstellungen$/ })],
      [settings, page.getByRole("link", { name: "Updates", exact: true })],
    ]) {
      await trigger.press("Enter");
      await expect(link).toBeVisible();
      expect((await header.boundingBox()).height).toBe(originalHeight);
      await expect(page).toHaveURL(url);
      await link.press("Escape");
      await expect(trigger).toBeFocused();
      await expect(link).toBeHidden();
    }
    await page.goto("/legal/impressum/");
    await expect(profile).toHaveCount(0);
    await expect(settings).toHaveCount(0);
  }
});

test("camp sidebar keeps entries stable and remembers a closed active group", { tag: "@cross-browser" }, async ({ page }) => {
  const { campUrl } = await setupAdminWithCamp(page);
  const sidebar = page.locator("#admin-sidebar-items");
  const navigationLinks = sidebar.locator("a");
  const readEntries = () => navigationLinks.evaluateAll(links => links.map(link => [link.textContent.trim(), link.href]));
  await expect(navigationLinks.first()).toBeAttached();
  const original = await readEntries();
  const group = sidebar.locator('[data-camp-nav-group="participants"]');
  const summary = group.locator(":scope > summary");
  const participants = group.getByRole("link", { name: "Teilnehmerliste" });
  await expect(sidebar.locator("details[open]")).toHaveCount(1);
  await expect(sidebar.locator('[data-camp-nav-group="camp"]')).toHaveAttribute("open", "");
  expect((await summary.boundingBox()).height).toBeGreaterThanOrEqual(44);
  await summary.press("Enter");
  expect((await participants.boundingBox()).height).toBeGreaterThanOrEqual(44);
  const icon = await participants.evaluate(link => {
    const style = getComputedStyle(link, "::before");
    return { display: style.display, width: parseFloat(style.width), mask: style.maskImage };
  });
  expect(icon.display).not.toBe("inline");
  expect(icon.width).toBeGreaterThan(0);
  expect(icon.mask).not.toBe("none");
  await participants.click();
  await expect.poll(readEntries).toEqual(original);
  await expect(participants).toHaveAttribute("aria-current", "page");
  await expect(sidebar.getByRole("link", { name: "Teilnehmer anlegen" })).toHaveCount(0);
  await expect(page.locator(".admin-content").getByRole("link", { name: "Teilnehmer anlegen" })).toBeVisible();
  await summary.press("Enter");
  await expect(group).not.toHaveAttribute("open", "");
  await expect(summary).toHaveCSS("font-weight", "700");
  await page.reload();
  await expect(group).not.toHaveAttribute("open", "");
  await expect(participants).toBeHidden();
  await expect(summary).toHaveCSS("font-weight", "700");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(campUrl);
  await page.locator(".admin-global-menu > summary").click();
  await expect(group).not.toHaveAttribute("open", "");
  await summary.click();
  await expect(participants).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty("scrollWidth", 390);
});

test("the camp list keeps filtering and sorting usable as mobile records", async ({ page }, testInfo) => {
  const { campUrl } = await setupAdminWithCamp(page);
  await page.goto("/camps/");
  const list = page.getByRole("region", { name: "Lagerliste" });
  const camp = list.locator(`a[href="${new URL(campUrl).pathname}"]`);
  const name = await camp.textContent();
  await expect(camp).toBeVisible();
  await expect(camp.locator("xpath=ancestor::tr")).toHaveCSS("display", "grid");
  await expect(page.locator(".admin-topbar .admin-global-menu > summary")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("camp-list-desktop.png") });

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(camp.locator("xpath=ancestor::tr")).toHaveCSS("display", "grid");
  const sort = list.locator(".table-tools__sort select");
  await expect(sort).toBeVisible();
  await sort.selectOption({ label: "Name (aufsteigend)" });
  await list.locator("input[type=search]").fill(name.trim());
  await expect(list.locator("tbody tr:visible")).toHaveCount(1);
  await expect(camp).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty("scrollWidth", 390);
  await page.screenshot({ path: testInfo.outputPath("camp-list-mobile.png") });
  await camp.focus();
  await camp.press("Enter");
  await expect(page).toHaveURL(campUrl);
});

test("the administration uses the shared Stitch colours in both themes", async ({ page }, testInfo) => {
  await signInApplicationAdmin(page);
  const action = page.getByRole("link", { name: "Lager anlegen" });
  const list = page.getByRole("region", { name: "Lagerliste" });
  await expect(page.getByRole("heading", { name: "Alle Lager", exact: true })).toHaveCSS("font-family", /^Archivo,/i);
  await expect(page.locator("body")).toHaveCSS("font-family", /^Lato,/i);
  expect(await page.evaluate(async () => {
    const fonts = await Promise.all([document.fonts.load("700 28px Archivo"), document.fonts.load("400 15px Lato")]);
    return fonts.every((family) => family.some((font) => font.status === "loaded"));
  })).toBe(true);
  for (const [theme, background, panel, primary, onPrimary] of [
    ["light", "rgb(249, 249, 255)", "rgb(255, 255, 255)", "rgb(0, 68, 128)", "rgb(255, 255, 255)"],
    ["dark", "rgb(17, 19, 24)", "rgb(25, 28, 33)", "rgb(165, 200, 255)", "rgb(0, 49, 94)"],
  ]) {
    await page.emulateMedia({ colorScheme: theme });
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    await expect(page.locator("body")).toHaveCSS("background-color", background);
    await expect(list.locator("tbody tr").first()).toHaveCSS("background-color", panel);
    await expect(action).toHaveCSS("background-color", primary);
    await expect(action).toHaveCSS("color", onPrimary);
    await page.screenshot({ path: testInfo.outputPath(`stitch-palette-${theme}.png`) });
  }
});

test("administration footer stays at the end of short and long pages", { tag: "@cross-browser" }, async ({ page }) => {
  for (const viewport of [{ width: 1440, height: 1000 }, { width: 390, height: 844 }, { width: 320, height: 844 }]) {
    await page.setViewportSize(viewport);
    if (viewport.width === 1440) {
      await page.goto("/login/");
      await expect(page.locator("body > .site-footer")).toHaveCount(0);
      await signInApplicationAdmin(page);
    }
    // The full admin shell remains short here even when other tests add camps.
    await page.goto("/passkeys/");
    await expect(page.locator(".admin-global-menu[data-admin-mobile-trigger]")).toHaveCount(1);
    const footer = page.locator("body > .site-footer");
    await expect(footer).toBeVisible();
    const box = await footer.boundingBox();
    expect(viewport.height - (box.y + box.height), "Footer uses the bottom of a short page").toBeLessThanOrEqual(32);
    expect(box.y + box.height, "Footer is fully inside the short page").toBeLessThanOrEqual(viewport.height);
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(viewport.width);
    await expect(page.locator("html")).toHaveJSProperty("scrollWidth", viewport.width);
  }

  await page.setViewportSize({ width: 390, height: 500 });
  await page.goto("/settings/legal/");
  const footer = page.locator("body > .site-footer");
  expect((await footer.boundingBox()).y).toBeGreaterThan(500);
  await footer.scrollIntoViewIfNeeded();
  await expect(footer).toBeInViewport({ ratio: 1 });
  const main = await page.locator("main").boundingBox();
  expect((await footer.boundingBox()).y).toBeGreaterThanOrEqual(main.y + main.height);
});

test("camp task menu is keyboard accessible on mobile and stays sticky on desktop", { tag: "@cross-browser" }, async ({ page }) => {
  await signInApplicationAdmin(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/camps/");
  await page.getByRole("link", { name: /E2E-Lagerzugang/ }).click();
  await page.locator('[data-kpi="people"]').click();
  await expect(page.getByRole("heading", { name: "Teilnehmerverwaltung" })).toBeVisible();
  const heading = await page.getByRole("heading", { name: "Teilnehmerverwaltung", exact: true }).boundingBox();
  const primaryAction = await page.getByRole("link", { name: "Teilnehmer anlegen", exact: true }).boundingBox();
  expect(primaryAction.y - heading.y - heading.height, "Die Hauptaktion folgt mobil unmittelbar auf den Titel").toBeLessThanOrEqual(100);
  const globalMenu = page.locator(".admin-global-menu");
  const globalSummary = globalMenu.locator(":scope > summary");
  const taskNav = page.locator(".camp-task-nav");
  await expect(globalSummary).toBeVisible();
  await expect(globalSummary).toHaveAttribute("aria-controls", "admin-header-menu");
  await expect(taskNav.locator(":scope > summary")).toBeHidden();
  await expect(taskNav).toBeHidden();
  const header = page.locator(".admin-topbar");
  const content = page.locator(".admin-content");
  const before = [(await header.boundingBox()).height, (await content.boundingBox()).y];
  await globalSummary.press("Enter");
  await expect(globalMenu).toHaveAttribute("open", "");
  expect([(await header.boundingBox()).height, (await content.boundingBox()).y]).toEqual(before);
  const mobileNav = page.locator("#admin-sidebar-items");
  for (const group of ["settings", "reports", "participants"]) await openCampGroup(page, group);
  await expect(globalMenu.getByRole("link", { name: "Hilfe" })).toBeVisible();
  await expect(globalMenu.getByRole("button", { name: "Abmelden" })).toHaveCount(0);
  await expect(mobileNav.getByRole("link", { name: "Nutzer", exact: true })).toBeVisible();
  await expect(mobileNav.getByRole("link", { name: "E-Mail", exact: true })).toBeVisible();
  await expect(mobileNav.getByRole("link", { name: "Downloads", exact: true })).toBeVisible();
  await expect(mobileNav.getByRole("link", { name: "Teilnehmer importieren" })).toBeVisible();
  await mobileNav.getByRole("link", { name: "Nutzer", exact: true }).press("Escape");
  await expect(globalSummary).toBeFocused();
  await expect(taskNav).toBeHidden();
  await expect(await openAppearanceSwitch(page, "Dunkles Farbschema")).toBeVisible();

  await page.evaluate(() => localStorage.setItem("fliegerlager-theme", "dark"));
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(17, 19, 24)");

  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(taskNav).toHaveAttribute("open", "");
  await expect(globalMenu).not.toHaveAttribute("open", "");
  await expect(globalSummary).toBeVisible();
  await globalSummary.press("Enter");
  await globalMenu.getByRole("link", { name: "Hilfe" }).press("Escape");
  await expect(globalSummary).toBeFocused();
  await expect(globalMenu).not.toHaveAttribute("open", "");
  await expect(page.locator("html")).toHaveJSProperty("scrollWidth", 1280);

  await page.setViewportSize({ width: 1100, height: 800 });
  await expect(taskNav).toHaveAttribute("open", "");
  await expect(globalMenu).not.toHaveAttribute("open", "");
  await page.setViewportSize({ width: 1101, height: 800 });
  await expect(taskNav).toHaveAttribute("open", "");
  await expect(globalMenu).not.toHaveAttribute("open", "");
  await page.setViewportSize({ width: 900, height: 800 });
  await expect(taskNav).not.toHaveAttribute("open", "");
  await expect(globalMenu).not.toHaveAttribute("open", "");
  await page.setViewportSize({ width: 901, height: 800 });
  await expect(taskNav).toHaveAttribute("open", "");
  await expect(globalMenu).not.toHaveAttribute("open", "");
});

test("administrators can reach camp rules from the desktop and mobile settings menus", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  const { campUrl } = await setupAdminWithCamp(page);
  for (const viewport of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    await page.goto(campUrl);
    const menuToggle = page.locator(".admin-global-menu > summary");
    if (viewport.width === 390) await menuToggle.press("Enter");
    const rules = page.locator("#admin-sidebar-items").getByRole("link", { name: "Regeln einstellen", exact: true });
    await expect(page.locator("#admin-sidebar-items").getByRole("link", { name: "Einreichungen kontrollieren" })).toHaveCount(0);
    await rules.click();
    await expect(page).toHaveURL(/\/consent\/rules\/$/);
    if (viewport.width === 390) await menuToggle.press("Enter");
    await expect(rules).toHaveAttribute("aria-current", "page");
    await rules.focus();
    await expect(rules).toBeInViewport();
    await page.screenshot({ path: testInfo.outputPath(viewport.width === 390 ? "camp-rules-mobile.png" : "camp-rules-desktop.png") });
  }
  await page.goto(`${campUrl}features/`);
  const consentSwitch = page.getByRole("switch", { name: "Lagerregeln und Unterlagen", exact: true });
  await consentSwitch.press("Enter");
  const consentDialog = page.locator("#camp-switch-confirm-dialog");
  await expect(consentDialog).toBeVisible();
  await expect(consentDialog.getByText("Auswirkungen der Aktivierung")).toBeVisible();
  await expect(consentDialog.getByRole("link", { name: /betroffene Personen prüfen/ })).toBeVisible();
  await expect(consentDialog.locator("[data-switch-confirmation-copy]")).toContainText("Pflicht-Erklärungen");
  await consentDialog.getByRole("button", { name: "Bestätigen", exact: true }).press("Enter");
  await expect(consentDialog).toBeHidden();
  await expect(consentSwitch).toHaveAttribute("aria-checked", "true");
  await expect(page.locator("[data-camp-switch-status]")).toContainText("Gespeichert.");
  await page.goto(campUrl);
  await expect(page).toHaveURL(campUrl);
  await page.locator(".admin-global-menu > summary").press("Enter");
  await openCampGroup(page, "consent");
  const ruleMenu = page.locator('#admin-sidebar-items [data-camp-nav-group="consent"]');
  for (const [label, route] of [
    ["Regeln einstellen", "rules"],
    ["Einreichungen kontrollieren", "submissions"],
    ["Elternkontakte zuordnen", "guardians"],
  ]) {
    const link = ruleMenu.getByRole("link", { name: label, exact: true });
    await expect(link).toBeVisible();
    await expect(link).toHaveAttribute("href", new RegExp(`/consent/${route}/$`));
  }
});

async function setupAdminWithBadgeData(page, testInfo) {
  const python = existsSync(".venv/bin/python") ? ".venv/bin/python" : "python";
  const { campUrl } = await setupAdminWithCamp(page);
  const campId = new URL(campUrl).pathname.match(/\/camps\/(\d+)\//)[1];
  execFileSync(python, ["src/manage.py", "shell", "-v", "0", "-c", `
from billing.models import (
    Camp, CampConsentDefinitionVersion, CampFeatureOverride, ConsentGuardianContact,
    ConsentProfile, ConsentSubmission, Expense, Participant,
)
camp = Camp.objects.get(pk=${campId})
CampFeatureOverride.objects.update_or_create(camp=camp, feature_id="consent", defaults={"enabled": True})
definition = CampConsentDefinitionVersion.objects.create(
    camp=camp, key="badge-rules", version=1, kind=CampConsentDefinitionVersion.Kind.RULE,
    title="Synthetische Lagerregel", text="Regeltext für den Navigationstest.",
)
definition.publish()
for index in range(2):
    participant = Participant.objects.create(camp=camp, first_name="Person", last_name=f"Einreichung {index + 1}")
    profile = ConsentProfile.objects.create(participant=participant)
    ConsentSubmission.objects.create(profile=profile, definition=definition, revision=1)
guardian_participant = Participant.objects.create(camp=camp, first_name="Alex", last_name="Familie")
guardian_profile = ConsentProfile.objects.create(participant=guardian_participant)
ConsentGuardianContact.objects.create(
    profile=guardian_profile, name="Sam Beispiel", email="sam@example.test",
)
Expense.objects.create(
    camp=camp, category="Material", description="Synthetische Auslage", amount="12.50",
    status=Expense.Status.PENDING,
)
`], {
    encoding: "utf8",
    env: {
      ...process.env,
      DATABASE_URL: e2eDatabaseUrl(testInfo.workerIndex),
      DJANGO_DEBUG: "1",
      DJANGO_SECRET_KEY: "test_sk_playwright_local_only",
    },
  });
  await page.reload();
}

async function badgeCount(container, expected) {
  const badge = container.locator(":scope > .camp-nav-count");
  if (expected === 0) {
    await expect(badge).toHaveCount(0);
    return;
  }
  await expect(badge).toHaveText(String(expected));
  await expect(badge).toHaveAttribute("aria-hidden", "true");
  await expect(badge).toBeVisible();
  expect((await container.boundingBox()).height).toBeGreaterThanOrEqual(44);
  const accessibleCount = container.locator(":scope > .sr-only");
  await expect(accessibleCount).toContainText(String(expected));
  await expect(accessibleCount).toBeVisible();
}

async function hiddenSummaryBadge(summary, expected) {
  const badge = summary.locator(":scope > .camp-nav-count");
  await expect(badge).toHaveText(String(expected));
  await expect(badge).toHaveAttribute("aria-hidden", "true");
  await expect(badge).toBeHidden();
  await expect(summary.locator(":scope > .sr-only")).toContainText(String(expected));
  await expect(summary.locator(":scope > .sr-only")).toBeHidden();
}

test("camp navigation badges summarize consent work and stay on matching links", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await setupAdminWithBadgeData(page, testInfo);
  const sidebar = page.locator("#admin-sidebar-items");
  const consent = sidebar.locator('[data-camp-nav-group="consent"]');
  const finance = sidebar.locator('[data-camp-nav-group="finance"]');

  for (const viewport of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    if (viewport.width === 390) {
      await page.locator(".admin-global-menu > summary").click();
      await expect(sidebar).toBeVisible();
    }

    await expect(consent).toBeVisible();
    await expect(finance).toBeVisible();
    await expect(consent).not.toHaveAttribute("open", "");
    await expect(finance).not.toHaveAttribute("open", "");
    await sidebar.screenshot({ path: testInfo.outputPath(`nav-badges-collapsed-${viewport.width}.png`) });
    await badgeCount(consent.locator(":scope > summary"), 3);
    await badgeCount(finance.locator(":scope > summary"), 1);
    await expect(sidebar.locator(".camp-nav-count:visible")).toHaveCount(2);

    await consent.locator(":scope > summary").press("Enter");
    await expect(consent).toHaveAttribute("open", "");
    await finance.locator(":scope > summary").press("Enter");
    await expect(finance).toHaveAttribute("open", "");
    await sidebar.screenshot({ path: testInfo.outputPath(`nav-badges-expanded-${viewport.width}.png`) });
    await hiddenSummaryBadge(consent.locator(":scope > summary"), 3);
    await hiddenSummaryBadge(finance.locator(":scope > summary"), 1);
    await badgeCount(consent.getByRole("link", { name: /^Einreichungen kontrollieren/ }), 2);
    await badgeCount(consent.getByRole("link", { name: /^Elternkontakte zuordnen/ }), 1);
    await badgeCount(consent.getByRole("link", { name: /^Regeln einstellen/ }), 0);
    await badgeCount(finance.getByRole("link", { name: /^Auslagen/ }), 1);
    await badgeCount(finance.getByRole("link", { name: /^Preise verwalten/ }), 0);
    await expect(sidebar.locator(".camp-nav-count:visible")).toHaveCount(3);
    const panel = page.locator(viewport.width === 390 ? "#admin-header-menu" : "#admin-sidebar");
    expect(await panel.evaluate(element => element.scrollWidth - element.clientWidth)).toBe(0);
    await expect(page.locator("html")).toHaveJSProperty("scrollWidth", viewport.width);
    await consent.locator(":scope > summary").press("Enter");
    await finance.locator(":scope > summary").press("Enter");
    await expect(consent).not.toHaveAttribute("open", "");
    await expect(finance).not.toHaveAttribute("open", "");
  }
});

for (const mobile of [false, true]) {
  test(`camp navigation remembers its scroll position on ${mobile ? "mobile" : "desktop"}`, { tag: "@cross-browser" }, async ({ page }) => {
    await page.setViewportSize(mobile ? { width: 390, height: 700 } : { width: 1280, height: 520 });
    await setupAdminWithCamp(page);
    const panel = page.locator(mobile ? "#admin-header-menu" : "#admin-sidebar");
    const trigger = page.locator(".admin-global-menu > summary");
    const link = page.locator("#admin-sidebar-items").getByRole("link", { name: "Lager-PIN verwalten" });
    await openCampGroup(page, "participants");
    await openCampGroup(page, "settings");
    await link.evaluate(item => item.scrollIntoView({ block: "center" }));
    await expect(link).toBeInViewport();
    const position = await panel.evaluate(element => element.scrollTop);
    expect(position).toBeGreaterThan(0);

    const destination = await link.getAttribute("href");
    await link.click();
    await expect(page).toHaveURL(destination);
    if (mobile) await trigger.press("Enter");
    await expect(link).toHaveAttribute("aria-current", "page");
    await expect(panel).toHaveJSProperty("scrollTop", position);
    await expect(link).toBeInViewport();
    await page.reload();
    if (mobile) {
      await expect(panel).toBeHidden();
      await page.locator("[data-admin-bottom-more]").press("Enter");
    }
    await expect(panel).toHaveJSProperty("scrollTop", position);
    await expect(link).toBeInViewport();
    await panel.evaluate(element => { element.scrollTop = 0; });
    await page.reload();
    if (mobile) await trigger.press("Enter");
    await expect(panel).toHaveJSProperty("scrollTop", 0);
  });
}

test("camp task menu follows desktop scrolling and is replaced by the header control on mobile", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1280, height: 520 });
  const { campUrl } = await setupAdminWithCamp(page);
  const taskNav = page.locator(".camp-task-nav");
  const adminContent = page.locator(".admin-content");
  await adminContent.evaluate((content) => { content.style.minHeight = "1600px"; });
  await expect(taskNav).toHaveAttribute("open", "");
  await page.evaluate(() => window.scrollTo(0, 360));
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(300);
  const header = page.locator(".admin-topbar");
  await expect.poll(async () => (await header.boundingBox()).y).toBeCloseTo(0, 0);
  const railTop = await page.locator(".admin-brand").evaluate((brand) => brand.getBoundingClientRect().bottom);
  await expect.poll(async () => (await taskNav.boundingBox()).y).toBeCloseTo(railTop, 0);

  await openCampGroup(page, "settings");
  const lastLink = taskNav.getByRole("link", { name: "Rechtliches verwalten" });
  await lastLink.focus();
  await expect(lastLink).toBeFocused();
  await expect.poll(() => taskNav.evaluate((nav) => nav.scrollTop)).toBeGreaterThan(0);
  await expect(lastLink).toBeInViewport();

  await page.setViewportSize({ width: 390, height: 700 });
  await page.goto(campUrl);
  await adminContent.evaluate((content) => { content.style.minHeight = "1600px"; });
  await expect(taskNav).toBeHidden();
  await page.evaluate(() => window.scrollTo(0, 360));
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(300);
  await expect.poll(async () => (await header.boundingBox()).y).toBeCloseTo(0, 0);
  const toggle = page.locator(".admin-global-menu > summary");
  await toggle.press("Enter");
  await expect(page.locator("#admin-sidebar-items")).toBeVisible();
  await expect(page.locator("#admin-header-menu")).toHaveCSS("position", "absolute");
  await toggle.press("Escape");
  const more = page.getByRole("navigation", { name: "Mobile Lager-Navigation" }).getByRole("button", { name: "Mehr" });
  const bottomNav = page.getByRole("navigation", { name: "Mobile Lager-Navigation" });
  await expect.poll(async () => {
    const { y, height } = await bottomNav.boundingBox();
    return y + height;
  }).toBeCloseTo(700, 0);
  await more.press("Enter");
  await expect(more).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("Escape");
  await expect(more).toBeFocused();

  await page.setViewportSize({ width: 844, height: 300 });
  await page.evaluate(() => {
    document.documentElement.style.setProperty("--mobile-safe-area-left", "24px");
    document.documentElement.style.setProperty("--mobile-safe-area-right", "20px");
  });
  await more.press("Enter");
  const menu = page.locator("#admin-header-menu");
  const menuBox = await menu.boundingBox();
  const barBox = await bottomNav.boundingBox();
  await expect(bottomNav).toHaveCSS("padding-left", "32px");
  await expect(bottomNav).toHaveCSS("padding-right", "28px");
  expect(menuBox.x).toBeGreaterThanOrEqual(32);
  expect(menuBox.y + menuBox.height).toBeLessThanOrEqual(barBox.y + 1);
  await page.screenshot({ path: testInfo.outputPath("admin-navigation-short-landscape.png") });

});

async function expectOverviewFinanceWidths(page, widths) {
  const { campUrl } = await setupAdminWithCamp(page);
  await createParticipant(page, campUrl, "Alexandria-Maria-Longname", "Rheinhausen-Wesel-Fliegerlager-Teilnehmende");

  await page.setViewportSize({ width: widths[0], height: 900 });
  await page.goto(campUrl);
  await expect(page.locator(".camp-overview")).toBeVisible();
  await expect(page.locator("#settlement-runs")).toHaveCount(0);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Abrechnungsläufe & Kostenstellen", exact: true }).click();
  const financeUrl = page.url();
  await page.evaluate(() => document.fonts.ready);
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(financeUrl);

    await expect(page.locator(".camp-overview-finances__primary .metric")).toHaveCount(4);
    await expect(page.locator(".metric")).toHaveCount(6);
    const additionalFigures = page.getByText("Weitere Abrechnungswerte", { exact: true });
    await additionalFigures.press("Enter");
    await expect(page.locator(".camp-overview-finances__details .metric").first()).toBeVisible();
    await additionalFigures.press("Enter");
    const firstTableViewport = page.locator(".admin-table-scroll").first();
    await expect(firstTableViewport).toHaveAttribute("role", "region");
    const firstTableHasOverflow = await firstTableViewport.evaluate((element) => {
      const table = element.querySelector("table");
      return table.scrollWidth > element.clientWidth + 1;
    });
    await expect(firstTableViewport).toHaveAttribute("tabindex", firstTableHasOverflow ? "0" : "-1");
    const dimensions = await page.evaluate(() => ({
      viewport: document.documentElement.clientWidth,
      document: document.documentElement.scrollWidth,
      overview: document.querySelector(".admin-shell").getBoundingClientRect().width,
      rail: document.querySelector("#admin-sidebar").getBoundingClientRect().width,
      table: document.querySelector(".admin-table-scroll").getBoundingClientRect().width,
      tableScroll: document.querySelector(".admin-table-scroll").scrollWidth,
    }));
    expect(dimensions.document, `${width}px viewport has no page-level horizontal overflow`).toBeLessThanOrEqual(width + 1);
    expect(dimensions.table, `${width}px table viewport stays within the overview`).toBeLessThanOrEqual(dimensions.overview + 1);
    if (width <= 390) {
      expect(dimensions.tableScroll, `${width}px wide table scrolls inside its region`).toBeGreaterThan(dimensions.table);
    }
    await expect(page.locator("#settlement-runs").getByRole("button", { name: "Abrechnungslauf erstellen" })).toBeVisible();
    for (const name of ["Ausstehende Ausgaben suchen", "Genehmigte Ausgaben suchen"]) {
      await expect(page.getByRole("searchbox", { name, exact: true })).toHaveCount(0);
    }
    if (width === 1440) {
      await expect(page.locator(".admin-topbar").getByRole("navigation", { name: "Lagerbereich" })).toBeVisible();
      expect(dimensions.overview + dimensions.rail, "wide layout fills the space beside the rail").toBeGreaterThan(1370);
    }
    if (width === 320) {
      const amount = page.locator(".metric strong").first();
      const originalAmount = await amount.evaluate((element) => {
        const text = element.firstChild.textContent;
        element.firstChild.textContent = "1234567890123456789,99";
        return text;
      });
      await page.evaluate(() => {
        document.documentElement.style.fontSize = "200%";
      });
      const expandedLayout = await page.evaluate(() => ({
        documentWidth: document.documentElement.scrollWidth,
        overflowingElements: Array.from(document.querySelectorAll(".camp-overview-finances__primary .metric, .camp-overview-finances__primary .metric strong"))
          .filter((element) => element.scrollWidth > element.clientWidth + 1)
          .map((element) => `${element.tagName}.${element.className}`),
      }));
      expect(expandedLayout.documentWidth, "320px viewport has no page overflow with expanded text and a long amount").toBeLessThanOrEqual(321);
      expect(expandedLayout.overflowingElements, "expanded finance labels and amounts remain visible").toEqual([]);
      await amount.evaluate((element, text) => { element.firstChild.textContent = text; }, originalAmount);
      await page.evaluate(() => { document.documentElement.style.removeProperty("font-size"); });
    }
    await expect(page.locator("#participant-settlements")).toHaveCount(0);
    await openCampGroup(page, "participants");
    await page.getByRole("link", { name: "Teilnehmerabrechnungen", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Teilnehmerabrechnungen", exact: true })).toBeVisible();
    const comparisonViewport = page.locator(".participant-settlements .comparison-table-viewport");
    const comparisonHasOverflow = await comparisonViewport.evaluate((element) => element.scrollWidth > element.clientWidth + 1);
    await expect(comparisonViewport).toHaveAttribute("tabindex", comparisonHasOverflow ? "0" : "-1");
    const comparisonHint = page.locator("#participant-settlements-scroll-hint");
    if (comparisonHasOverflow) {
      await expect(comparisonHint).toBeVisible();
      await expect(comparisonViewport).toHaveAttribute("aria-describedby", "participant-settlements-scroll-hint");
    } else {
      await expect(comparisonHint).toBeHidden();
      await expect(comparisonViewport).not.toHaveAttribute("aria-describedby");
    }

    const participantSection = page.locator("#participant-settlements");
    await expect(participantSection.locator('a[href="#participant-settlements"], a[href="#settlement-runs"]')).toHaveCount(0);
    const search = participantSection.locator(".finance-table-heading").getByRole("searchbox");
    await expect(search).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width + 1);
    if (width === 1440) {
      const headingBox = await participantSection.getByRole("heading", { name: "Teilnehmerabrechnungen" }).boundingBox();
      expect(headingBox.height).toBeGreaterThan(12);
      const searchBox = await search.boundingBox();
      expect(Math.abs(headingBox.y + headingBox.height / 2 - searchBox.y - searchBox.height / 2)).toBeLessThan(12);
    }
    if (width === 320) {
      await expect(page.locator(".participant-settlements tbody tr").first()).toContainText("Rheinhausen-Wesel-Fliegerlager-Teilnehmende");
    }
    await page.goto(financeUrl);
  }

  await page.emulateMedia({ reducedMotion: "reduce" });
  const transitionDuration = await page.locator(".panel").first().evaluate((element) => getComputedStyle(element).transitionDuration);
  expect(transitionDuration).toBe("0s");
}

for (const [layout, widths] of Object.entries({ compact: [320, 390, 768, 1024], wide: [1280, 1440, 1920] })) {
  test(`camp overview groups finance figures and keeps wide tables inside the page on ${layout} screens`, async ({ page }) => {
    await expectOverviewFinanceWidths(page, widths);
  });
}

test("expense filters keep their labeled touch targets at every admin width", async ({ page }) => {
  const { campUrl } = await setupAdminWithCamp(page);
  const widths = [320, 390, 768, 1024, 1280, 1440, 1920];
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(campUrl);
  await openCampGroup(page, "finance");
  await page.locator('#admin-sidebar-items details[data-camp-nav-group="finance"]')
    .getByRole("link", { name: "Auslagen", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${new URL(campUrl).pathname}expenses/$`));
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    for (const name of ["Ausstehende Ausgaben suchen", "Genehmigte Ausgaben suchen"]) {
      const expenseSearch = page.locator(".finance-table-heading").getByRole("searchbox", { name, exact: true });
      await expect(expenseSearch).toBeVisible();
      expect((await expenseSearch.boundingBox()).height).toBeGreaterThanOrEqual(43.99);
    }
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `Expenses stay inside the ${width}px viewport`).toBeLessThanOrEqual(1);
  }
});

test("finance details keep the return link close to the heading at phone, tablet, and desktop widths", async ({ page }, testInfo) => {
  const { campUrl } = await setupAdminWithCamp(page);
  await page.goto(campUrl);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Abrechnungsläufe & Kostenstellen", exact: true }).click();
  const financeUrl = page.url();
  for (const width of [390, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(financeUrl);
    const heading = page.locator(".camp-detail-heading > div:first-child");
    const actions = page.getByRole("link", { name: "Zur Lagerübersicht" });
    const headingBox = await heading.boundingBox();
    const actionsBox = await actions.boundingBox();
    expect(headingBox).not.toBeNull();
    expect(actionsBox).not.toBeNull();
    if (width === 1280) {
      expect(actionsBox.y).toBeLessThan(headingBox.y + headingBox.height + 4);
    } else {
      expect(actionsBox.y - (headingBox.y + headingBox.height), `Actions directly follow the heading at ${width}px`).toBeLessThanOrEqual(48);
    }
    if (width === 768) await page.screenshot({ path: testInfo.outputPath("camp-finance-tablet-return.png") });
  }
});

test("price rule dialog stays centered and scrollable on desktop, mobile, and short screens", async ({ page }, testInfo) => {
  const { campUrl } = await setupAdminWithCamp(page);
  await page.goto(campUrl);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Preise verwalten" }).first().click();
  const priceUrl = page.url();

  for (const viewport of [
    { width: 1280, height: 900, name: "desktop" },
    { width: 390, height: 844, name: "mobile" },
    { width: 844, height: 390, name: "short" },
  ]) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.goto(priceUrl);
    await page.getByRole("button", { name: "Einzelpreis anlegen" }).click();
    const dialog = page.locator("#price-rule-dialog");
    const close = dialog.getByRole("button", { name: "Schließen" });
    await expect(dialog).toBeVisible();
    await expect(close).toBeVisible();
    const box = await dialog.boundingBox();
    expect(box).not.toBeNull();
    expect(Math.abs(box.x + box.width / 2 - viewport.width / 2), `${viewport.name}: horizontal center`).toBeLessThanOrEqual(1);
    expect(Math.abs(box.y + box.height / 2 - viewport.height / 2), `${viewport.name}: vertical center`).toBeLessThanOrEqual(1);
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.y).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(viewport.width);
    expect(box.y + box.height).toBeLessThanOrEqual(viewport.height);
    await page.screenshot({ path: testInfo.outputPath(`price-rule-dialog-${viewport.name}.png`) });
    if (viewport.name === "short") {
      const form = dialog.locator("#dialog-form");
      const scroll = await form.evaluate((element) => ({ client: element.clientHeight, content: element.scrollHeight }));
      expect(scroll.content).toBeGreaterThan(scroll.client);
      await form.evaluate((element) => { element.scrollTop = element.scrollHeight; });
      expect(await form.evaluate((element) => element.scrollTop)).toBeGreaterThan(0);
      await expect(close).toBeVisible();
      expect(await close.evaluate((element) => {
        const rect = element.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return hit === element || element.contains(hit);
      })).toBe(true);
      await page.screenshot({ path: testInfo.outputPath("price-rule-dialog-short-scrolled.png") });
      await close.click();
    } else {
      await page.keyboard.press("Escape");
    }
    await expect(dialog).toBeHidden();
    await expect(page.getByRole("button", { name: "Einzelpreis anlegen" })).toBeFocused();
  }
});

test("technical admin intro precedes model lists and follows the native automatic theme", async ({ page }) => {
  await signInApplicationAdmin(page);
  await page.goto("/admin/");
  await page.emulateMedia({ colorScheme: "dark" });
  await page.evaluate(() => {
    document.documentElement.dataset.theme = "auto";
  });

  const intro = page.locator(".admin-page-intro");
  const firstModule = page.locator("#content-main .module").first();
  await expect(intro).toBeVisible();
  await expect(intro.getByRole("heading", { level: 1 })).toBeVisible();
  const positions = await page.evaluate(() => ({
    introBottom: document.querySelector(".admin-page-intro").getBoundingClientRect().bottom,
    firstModuleTop: document.querySelector("#content-main .module").getBoundingClientRect().top,
    pageBackground: getComputedStyle(document.body).getPropertyValue("--body-bg").trim(),
    moduleLink: getComputedStyle(document.querySelector("#content-main .module caption a")).color,
  }));
  await expect(firstModule).toBeVisible();
  expect(positions.introBottom).toBeLessThanOrEqual(positions.firstModuleTop);
  expect(positions.pageBackground).toBe("#111923");

  await page.emulateMedia({ colorScheme: "light" });
  const lightTheme = await page.evaluate(() => ({
    background: getComputedStyle(document.body).getPropertyValue("--body-bg").trim(),
    moduleLink: getComputedStyle(document.querySelector("#content-main .module caption a")).color,
  }));
  expect(lightTheme.background).toBe("#f7f8fa");
});

test("pending registration review wraps long identity and date fields without hiding actions", async ({ page }) => {
  const { campUrl } = await setupAdminWithCamp(page);
  await page.goto("/admin/billing/participant/add/");
  const campId = new URL(campUrl).pathname.match(/\/camps\/(\d+)\//)[1];
  await page.locator("#id_camp").selectOption(campId);
  await page.locator("#id_first_name").fill("Alexandria-Maria-Winterlagerteilnehmerin");
  await page.locator("#id_last_name").fill("HinterdemSonnenuntergangmitSonderzeichen");
  await page.locator("#id_email").fill("alexandria.maria.long-registration@example.test");
  await page.locator("#id_status").selectOption("pending_approval");
  await page.locator("#id_arrival_date").fill("2026-07-02");
  await page.locator("#id_departure_date").fill("2026-07-09");
  await page.locator('input[name="_save"]').click();

  await page.goto(campUrl);
  await page.getByRole("link", { name: /Offene Registrierungsanfragen/ }).click();
  await expect(page.getByRole("heading", { name: /Registrierungsanfragen/ })).toBeVisible();
  for (const width of [320, 390, 768, 1128, 1440]) {
    await page.setViewportSize({ width, height: 960 });
    const section = page.locator("#pending-registrations");
    const row = section.locator("tbody tr").filter({ hasText: "Alexandria-Maria-Winterlagerteilnehmerin" });
    await expect(row).toBeVisible();
    const trigger = row.getByRole("link", { name: /^Prüfen/ });
    await trigger.click();
    const review = page.getByRole("dialog", { name: /^Anfrage prüfen/ });
    await expect(review.getByRole("button", { name: "Freigeben" })).toBeVisible();
    await expect(review.getByRole("button", { name: "Freigeben" })).toBeDisabled();
    await expect(review.getByText("PIN fehlt – Freigabe ist gesperrt")).toBeVisible();
    await expect(review.getByRole("checkbox")).toHaveCount(4);
    for (const name of ["is_child", "is_youth_group", "is_companion", "price_attributes_confirmed"]) {
      const input = review.locator(`input[type="checkbox"][name="${name}"]`);
      const id = await input.getAttribute("id");
      expect(id).toBeTruthy();
      const label = review.locator(`label[for="${id}"]`);
      await expect(label).toBeVisible();
      // Read CSS dimensions directly. Firefox can lose precision subtracting screen coordinates.
      const box = await label.evaluate(element => {
        const { width, height } = element.getBoundingClientRect();
        return { width, height };
      });
      expect(box.width, name).toBeGreaterThanOrEqual(44);
      expect(box.height, name).toBeGreaterThanOrEqual(44);
      if (width === 320) {
        const original = await input.isChecked();
        await label.click();
        await expect(input).toBeChecked({ checked: !original });
        await label.click();
        await expect(input).toBeChecked({ checked: original });
      }
    }
    expect(await review.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
    await page.keyboard.press("Escape");
    await expect(trigger).toBeFocused();

    const layout = await row.evaluate((element) => {
      const cells = Array.from(element.cells).slice(0, 5);
      return {
        cellsFit: cells.every((cell) => cell.scrollWidth <= cell.clientWidth + 1),
        ordered: cells.every((cell, index) => index === 0 || cells[index - 1].getBoundingClientRect().right <= cell.getBoundingClientRect().left + 1),
        rowDisplay: getComputedStyle(element).display,
        pageWidth: document.documentElement.scrollWidth,
      };
    });
    expect(layout.cellsFit, `${width}px applicant names, email and dates fit their cells`).toBe(true);
    if (width <= 900) {
      expect(layout.rowDisplay, `${width}px registrations render as labeled records`).toBe("grid");
      await expect(row.locator(".responsive-record-table__label")).toHaveCount(6);
      await expect(section.getByRole("columnheader", { name: "Name" })).toBeAttached();
      await expect(section.locator("thead .table-sort-button").first()).toHaveAttribute("tabindex", "-1");
      await expect(section.locator(".table-tools__sort select")).toBeVisible();
      const viewport = section.locator(".responsive-record-viewport");
      await expect(viewport).toHaveAttribute("tabindex", "-1");
      expect(await viewport.evaluate((element) => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
      await section.locator(".table-tools input[type=search]").fill("Alexandria-Maria");
      await expect(section.locator(".table-tools__count")).toHaveText("1 von 1 Zeilen");
      await section.locator(".table-tools input[type=search]").fill("Name");
      await expect(section.locator(".table-tools__count")).toHaveText("0 von 1 Zeilen");
      await section.locator(".table-tools input[type=search]").fill("");
    } else {
      expect(layout.ordered, `${width}px review columns stay separated`).toBe(true);
    }
    expect(layout.pageWidth, `${width}px has no page-level horizontal overflow`).toBeLessThanOrEqual(width + 1);

  }
});

test("camp navigation and tables remain available without JavaScript", { tag: "@cross-browser" }, async ({ browser, page }) => {
  const { campUrl } = await setupAdminWithCamp(page);
  const cookies = await page.context().cookies();
  const noJsContext = await browser.newContext({ javaScriptEnabled: false });
  const noJsPage = await noJsContext.newPage();

  try {
    await noJsContext.addCookies(cookies);
    await noJsPage.setViewportSize({ width: 390, height: 844 });
    await noJsPage.goto(campUrl);
    await expect(noJsPage.getByRole("heading", { name: "Übersicht", exact: true })).toBeVisible();
    await noJsPage.locator(".admin-global-menu > summary").click();
    await expect(noJsPage.locator(".admin-global-menu")).toHaveAttribute("open", "");
    await expect(noJsPage.locator(".admin-global-menu").getByRole("link", { name: "Hilfe" })).toBeVisible();
    await expect(noJsPage.locator(".camp-task-nav").getByRole("link", { name: "Lagerdaten & Einstellungen" })).toBeVisible();
    await noJsPage.locator(".admin-global-menu > summary").click();
    await noJsPage.locator('[data-chart="finance"]').click();
    await expect(noJsPage.getByRole("heading", { name: "Abrechnungsläufe und Kostenstellen" })).toBeVisible();
    await expect(noJsPage.locator(".admin-table-scroll").first()).toBeVisible();
    expect(await noJsPage.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(391);
  } finally {
    await noJsContext.close();
  }
});

test("appearance switches keep their confirmed state when browser storage fails", async ({ page }) => {
  await signInApplicationAdmin(page);
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 884 });
    await page.goto("/settings/email/");
    const switchControl = await openAppearanceSwitch(page, "Dunkles Farbschema");
    await switchControl.press("Space");
    const latest = await switchControl.getAttribute("aria-checked");
    await switchControl.focus();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Tab");
    await expect(switchControl).toBeFocused();
    expect(await switchControl.evaluate((button) => button.matches(":focus-visible"))).toBe(true);
    await page.evaluate(() => {
      Storage.prototype.setItem = () => { throw new Error("Storage unavailable"); };
    });
    await switchControl.press("Space");
    await expect(switchControl).toHaveAttribute("aria-checked", latest);
    await expect(page.getByText("Die Darstellungseinstellung konnte nicht gespeichert werden.")).toBeVisible();
    await expect(page.getByRole("checkbox", { name: "E-Mail-Versand aktivieren" })).toBeVisible();
  }
});

test("appearance controls live in the settings menu and expose switch state", async ({ page }, testInfo) => {
  await signInApplicationAdmin(page);
  await page.goto("/settings/email/");
  const settings = page.locator(".admin-global-menu");
  await settings.locator(":scope > summary").click();
  const appearance = settings.getByRole("region", { name: "Darstellung" });
  await expect(appearance).toBeVisible();
  for (const name of ["Dunkles Farbschema", "Hoher Kontrast"]) {
    const control = appearance.getByRole("switch", { name });
    await expect(control).toBeVisible();
    await expect(control).toHaveAttribute("aria-checked", "false");
    await expect(control.locator("[data-switch-state]")).toHaveText("Aus");
    const box = await control.boundingBox();
    expect(box.width).toBeGreaterThanOrEqual(44);
    expect(box.height).toBeGreaterThanOrEqual(44);
    await control.click();
    await expect(control).toHaveAttribute("aria-checked", "true");
    await expect(control.locator("[data-switch-state]")).toHaveText("An");
  }
  await page.screenshot({ path: testInfo.outputPath("appearance-switches-desktop.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: testInfo.outputPath("appearance-switches-mobile.png"), fullPage: true });
});

test("new camp explains consent only when selected and lets the user cancel", async ({ page }) => {
  await signInApplicationAdmin(page);
  await page.getByRole("link", { name: "Lager anlegen" }).click();
  const choice = page.locator("#id_feature_consent");
  const modal = page.getByRole("dialog", { name: "Lagerregeln aktivieren?" });
  await expect(page.getByText("Auswirkungen der Aktivierung")).toBeHidden();
  await choice.press("Space");
  await expect(modal.getByText(/Pflicht-Erklärungen/)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(choice).not.toBeChecked();
  await expect(choice).toBeFocused();
  await choice.press("Space");
  await modal.getByRole("button", { name: "Aktivierung vormerken" }).click();
  await expect(choice).toBeChecked();
  await expect(page.getByRole("heading", { name: "Lager anlegen" })).toBeVisible();
});

test("participant navigation is contextual and booking and lock actions stay on the selected person", async ({ page }) => {
  const { campUrl } = await setupAdminWithCamp(page);
  const links = page.locator("[data-person-navigation]");
  await expect(links).toHaveCount(0);
  await createParticipant(page, campUrl, "Anja", "Beispiel");
  const personUrl = page.url();
  await openCampGroup(page, "participants");
  const personSummary = links.locator(":scope > summary");
  await expect(personSummary).toContainText("Anja Beispiel");
  await expect(links).toHaveAttribute("open", "");
  await personSummary.press("Enter");
  await expect(links).not.toHaveAttribute("open", "");
  await personSummary.press("Enter");
  await expect(page.locator("#participant-bookings")).toHaveCount(0);
  await links.getByRole("link", { name: "Buchungen", exact: true }).click();
  await expect(page).toHaveURL(personUrl + "?section=bookings");
  await expect(links.getByRole("link", { name: "Buchungen", exact: true })).toHaveAttribute("aria-current", "page");
  await links.locator(".person-links__action-menu > summary").press("Enter");
  await links.getByRole("link", { name: "Position buchen", exact: true }).click();
  const booking = page.getByRole("dialog", { name: "Position buchen" });
  await expect(booking.getByText("Für Anja Beispiel")).toBeVisible();
  await booking.locator('[name="kind"]').selectOption("other");
  await booking.getByLabel("Beschreibung").fill("Material für Bastelgruppe");
  await booking.getByLabel("Menge").fill("2");
  await booking.getByLabel("Einzelpreis").fill("3.50");
  await booking.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Kostenposition wurde gespeichert.")).toBeVisible();
  await expect(page.locator("#participant-bookings")).toContainText("Material für Bastelgruppe");
  await expect(page).toHaveURL(personUrl + "?section=bookings");

  await page.setViewportSize({ width: 390, height: 844 });
  await openCampGroup(page, "participants");
  await expect(links).toHaveAttribute("open", "");
  await links.getByRole("link", { name: "Zahlungen", exact: true }).click();
  await expect(page.locator(".admin-global-menu")).not.toHaveAttribute("open", "");
  await expect(page).toHaveURL(personUrl + "?section=payments");
  await openCampGroup(page, "participants");
  await links.locator(".person-links__action-menu > summary").press("Enter");
  const lock = links.getByRole("button", { name: "PIN sperren", exact: true });
  await expect(lock).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  const actionRows = await links.locator(".person-links__actions :is(a, button)").evaluateAll(items =>
    items.map(item => {
      const text = document.createRange();
      text.selectNodeContents(item);
      const rect = item.getBoundingClientRect();
      return { x: text.getBoundingClientRect().left, width: rect.width, height: rect.height };
    })
  );
  expect(actionRows.length).toBeGreaterThanOrEqual(7);
  for (const row of actionRows) {
    expect(row.width).toBeGreaterThanOrEqual(44);
    expect(row.height).toBeGreaterThanOrEqual(44);
    expect(Math.abs(row.x - actionRows[0].x)).toBeLessThanOrEqual(1);
  }
  await lock.press("Enter");
  const confirm = page.getByRole("dialog", { name: "PIN sperren?" });
  await expect(confirm.getByText("Anja Beispiel")).toBeVisible();
  await confirm.getByRole("button", { name: "Abbrechen" }).press("Enter");
  await expect(lock).toBeFocused();
  await lock.click();
  await confirm.getByRole("button", { name: "Abbrechen" }).click();
  await expect(lock).toBeFocused();
  const payment = links.getByRole("link", { name: "Zahlung erfassen", exact: true });
  await payment.click();
  const edit = page.getByRole("dialog", { name: "Zahlung erfassen" });
  await expect(edit).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(payment).toBeFocused();
  await payment.press("Enter");
  await edit.getByLabel("Betrag").fill("3.50");
  await edit.locator('[name="paid_on"]').fill("2026-07-01");
  await edit.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Zahlung wurde gespeichert.")).toBeVisible();
  await expect(page.locator("#participant-payments")).toContainText("01.07.2026");
  await expect(page.locator("[data-admin-mobile-trigger] > summary")).toBeFocused();
  await expect(page).toHaveURL(personUrl + "?section=payments");
});
