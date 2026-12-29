const { expect, test: base, openAdmin, runDjangoShell } = require("./fixtures");

// Creating a camp changes the active kiosk. Keep these accounts and camps in a separate worker DB.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});

// Keep the real POST visible to Playwright's response interception, including in WebKit.
test.use({ serviceWorkers: "block" });

async function expectAction(link, secondary = false) {
  await expect(link).toHaveClass(secondary ? "button button-secondary" : "button");
  await expect(link).toHaveCSS("min-height", "44px");
  await expect(link).toHaveCSS("border-top-style", "solid");
}

async function openPerson(page, testInfo) {
  await openAdmin(page);
  const id = runDjangoShell(testInfo.workerIndex, `
from billing.models import Camp, Participant
camp = Camp.objects.create(name="Formular ${Date.now()}", year=2026)
print(Participant.objects.create(camp=camp, first_name="Alex", last_name="Beispiel").pk)
`).trim();
  return `/participants/${id}/`;
}

for (const dialog of [false, true]) {
  const mode = dialog ? "dialog" : "standalone form";
  test(`Participant entry via ${mode} survives a lost response`, { tag: "@cross-browser" }, async ({ page }, testInfo) => {
    const detail = await openPerson(page, testInfo);
    await page.setViewportSize(dialog ? { width: 390, height: 844 } : { width: 1280, height: 800 });
    await page.goto(detail);
    const label = dialog ? "Position buchen" : "Zahlung erfassen";
    const link = page.locator(".participant-heading").getByRole("link", { name: label, exact: true });
    const endpoint = await link.getAttribute("href");
    if (dialog) await link.press("Enter");
    else await page.goto(endpoint);
    const region = dialog ? page.getByRole("dialog", { name: label }) : page.locator(".participant-entry");
    if (dialog) {
      await region.locator('[name="kind"]').selectOption("other");
      await region.getByLabel("Beschreibung").fill("Material");
      await region.getByLabel("Menge").fill("1");
      await region.getByLabel("Einzelpreis").fill("5.00");
    } else {
      await region.getByLabel("Betrag").fill("5.00");
      await region.locator('[name="paid_on"]').fill("2026-07-01");
    }

    // Let Django commit, then lose just the response. A retry must reuse the same form.
    let release;
    const pending = new Promise(resolve => { release = resolve; });
    let posts = 0;
    let committed = false;
    await page.route(endpoint, async route => {
      if (route.request().method() !== "POST" || ++posts !== 1) return route.continue();
      const response = await route.fetch({ maxRedirects: 0 });
      committed = response.ok() && (await response.json()).saved === true;
      await pending;
      await route.abort("failed");
      await response.dispose();
    });
    const save = region.getByRole("button", { name: "Speichern", exact: true });
    const form = region.locator("[data-contextual-form]");
    const status = region.getByRole("status");
    await expect(status).toHaveCount(1);
    try {
      await save.focus();
      await page.keyboard.press("Enter");
      await expect(save).toBeDisabled();
      await expect(form).toHaveAttribute("aria-busy", "true");
      await expect(status).toContainText(dialog ? "Kostenposition wird gespeichert" : "Zahlung wird gespeichert");
      await expect(status).toBeInViewport();
      await page.keyboard.press("Enter");
      await expect.poll(() => posts).toBe(1);
    } finally {
      release();
    }
    await expect(status).toContainText("nicht bestätigt");
    expect(committed).toBe(true);
    await expect(region.getByRole("link", { name: /prüfen/ })).toHaveAttribute(
      "href", detail + (dialog ? "?section=bookings" : "?section=payments"),
    );
    await expectAction(status.getByRole("link"), true);
    await expect(save).toBeEnabled();
    await expect(save).toBeFocused();
    await expect(form).not.toHaveAttribute("aria-busy", "true");
    await save.click();
    await expect(page.locator(".message")).toHaveCount(1);
    await expect(page.locator(".message")).toContainText("gespeichert");
    expect(posts).toBe(2);
    await page.goto(detail + (dialog ? "?section=bookings" : "?section=payments"));
    await expect(page.locator(dialog ? '#participant-bookings td[data-label="Nr."]' : '#participant-payments td[data-label="Nr."]')).toHaveCount(1);
  });
}

test("A mobile entry keeps its form after validation and stays clear of the bottom navigation", async ({ page }, testInfo) => {
  const detail = await openPerson(page, testInfo);
  // Editors have no administration footer to separate the last line from the fixed navigation.
  runDjangoShell(testInfo.workerIndex, `
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from billing.permissions import EDITOR_GROUP
editor = get_user_model().objects.create_user(username="entry-editor", password="synthetic-demo-42")
editor.groups.add(Group.objects.get_or_create(name=EDITOR_GROUP)[0])
`);
  await page.context().clearCookies();
  await page.goto("/login/");
  await page.getByLabel("Benutzername oder E-Mail:").fill("entry-editor");
  await page.getByLabel("Passwort:").fill("synthetic-demo-42");
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/$/);
  await page.setViewportSize({ width: 320, height: 568 });
  await page.goto(detail + "charges/new/");
  await expect(page.locator(".admin-bottom-nav")).toBeVisible();
  const form = page.locator(".participant-entry form");
  await form.locator('[name="kind"]').selectOption("other");
  await form.getByLabel("Beschreibung").fill("Material");
  await form.getByLabel("Menge").fill("1");
  const amount = form.getByLabel("Einzelpreis");
  await amount.fill("123456789");
  const save = form.getByRole("button", { name: "Speichern" });
  const token = await form.locator('[name="entry_token"]').inputValue();
  await save.click();
  await expect(amount).toBeFocused();
  await expect(amount).toHaveAttribute("aria-invalid", "true");
  expect(await form.locator('[name="entry_token"]').inputValue() === token).toBe(true);
  await amount.fill("5.00");
  let finish;
  const pending = new Promise(resolve => { finish = resolve; });
  await page.route(detail + "charges/new/", async route => {
    await pending;
    await route.continue();
  });
  try {
    await save.click();
    const status = page.locator(".participant-entry [role=status]");
    await expect(status).toContainText("Kostenposition wird gespeichert");
    await expect.poll(() => status.evaluate(element => {
      const box = element.getBoundingClientRect();
      const nav = document.querySelector(".admin-bottom-nav");
      return box.top >= 0 && box.bottom <= (nav?.getBoundingClientRect().top ?? innerHeight);
    })).toBe(true);
  } finally {
    finish();
  }
  await expect(page.locator(".message")).toContainText("Kostenposition wurde gespeichert.");
});

test("An invalid dialog form offers a fresh form and an expired session requires signing in again", async ({ page }, testInfo) => {
  const detail = await openPerson(page, testInfo);
  await page.setViewportSize({ width: 844, height: 300 });
  await page.goto(detail);
  await page.locator(".participant-heading").getByRole("link", { name: "Zahlung erfassen" }).click();
  const dialog = page.getByRole("dialog", { name: "Zahlung erfassen" });
  await dialog.getByLabel("Betrag").fill("5.00");
  await dialog.locator('[name="paid_on"]').fill("2026-07-01");
  await dialog.locator('[name="entry_token"]').evaluate(input => { input.value += "x"; });
  const save = dialog.getByRole("button", { name: "Speichern" });
  await save.click();
  await expect(dialog.getByRole("status")).toContainText("ungültig oder abgelaufen");
  await expect(dialog.getByRole("status")).toBeInViewport({ ratio: 1 });
  await expect(save).toBeDisabled();
  await expect(dialog.getByRole("link", { name: "Einträge prüfen" })).toBeFocused();
  await expectAction(dialog.getByRole("link", { name: "Einträge prüfen" }));
  await expectAction(dialog.getByRole("link", { name: "Neues Formular öffnen" }), true);
  await dialog.getByRole("link", { name: "Neues Formular öffnen" }).click();
  const pageForm = page.locator(".participant-entry");
  await pageForm.getByLabel("Betrag").fill("5.00");
  await pageForm.locator('[name="paid_on"]').fill("2026-07-01");
  await page.context().clearCookies({ name: "sessionid" });
  const submit = pageForm.getByRole("button", { name: "Speichern" });
  await submit.click();
  await expect(pageForm.getByRole("status")).toContainText("erneut an");
  await expect(submit).toBeDisabled();
  await expectAction(pageForm.getByRole("link", { name: "Einträge prüfen" }));
  await pageForm.getByRole("link", { name: "Einträge prüfen" }).click();
  await expect(page).toHaveURL(/\/login\/\?next=/);
});

test.describe("Without JavaScript", () => {
  test.use({ javaScriptEnabled: false });
  test("Reposting the native payment form confirms just one entry", async ({ page }, testInfo) => {
    const detail = await openPerson(page, testInfo);
    await page.goto(detail);
    await page.locator(".participant-heading").getByRole("link", { name: "Zahlung erfassen" }).click();
    const form = page.locator(".participant-entry form");
    await form.getByLabel("Betrag").fill("5.00");
    await form.locator('[name="paid_on"]').fill("2026-07-01");
    await expectAction(page.getByRole("link", { name: "Einträge prüfen" }), true);
    let first;
    await page.route(detail + "payments/new/", async route => {
      first = (await route.fetch({ maxRedirects: 0 })).status();
      await route.continue();
    });
    await form.getByRole("button", { name: "Speichern" }).click();
    await expect(page.locator(".message")).toHaveCount(1);
    expect(first).toBe(302);
    await expect(page.locator(".message")).toContainText("Zahlung wurde gespeichert.");
    await page.goto(detail + "?section=payments");
    await expect(page.locator('#participant-payments td[data-label="Nr."]')).toHaveCount(1);
  });
});
