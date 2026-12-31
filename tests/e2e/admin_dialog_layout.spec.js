const {
  expect, expectContrast, expectEmptyCheckboxEdge, expectForcedDialogFocus,
  test: base, openAdmin, runDjangoShell, waitForPageFonts,
} = require("./fixtures");
const { openCampGroup, openCampNavigation } = require("./kioskAccess");

const test = base.extend({
  camp: [async ({ djangoServer }, use, worker) => {
    runDjangoShell(worker.workerIndex, `
from billing.models import Camp, CampAnnouncement, DailyShiftTemplate, Expense, PriceRule, Shift
from tests.factories import ActorFactory, ParticipantFactory, SuperUserFactory
SuperUserFactory(username="admin", password="strong-test-pass-123")
ActorFactory(username="beispiel")
camp = Camp.objects.get(name="E2E-Lagerzugang")
ParticipantFactory(camp=camp, first_name="Lea", last_name="Beispiel")
CampAnnouncement.objects.create(camp=camp, title="Treffpunkt", body="Am Tor")
DailyShiftTemplate.objects.create(camp=camp, name="Tor öffnen", required_slots=2)
PriceRule.objects.create(camp=camp, kind=PriceRule.Kind.OTHER, name="Ausflug & Fahrt", unit_price="4.50",
                         foerdersatz="0.2500", applies_to_children=False)
Shift.objects.create(camp=camp, name="Frühdienst", date=camp.starts_on)
for i in range(12):
    Expense.objects.create(camp=camp, category="Material", description=f"Testmaterial {i}", amount="1.00",
                           allocation_method=Expense.AllocationMethod.COST_CENTER,
                           status=Expense.Status.APPROVED, cost_center=Expense.CostCenter.MATERIALS)
`);
    await use("E2E-Lagerzugang");
  }, { scope: "worker" }],
});
test.use({ hasTouch: true, serviceWorkers: "block" });

let unexpected;
test.beforeEach(async ({ page, camp }) => {
  unexpected = [];
  page.on("pageerror", error => unexpected.push(error.message));
  page.on("console", message => { if (message.type() === "error") unexpected.push(message.text()); });
  page.on("requestfailed", request => unexpected.push(request.url()));
  page.on("response", response => { if (response.status() >= 400) unexpected.push(response.url()); });
  await openAdmin(page);
  await waitForPageFonts(page, "/camps/");
  page.on("request", request => {
    if (request.method() === "POST") unexpected.push(request.url());
  });
  await page.getByRole("link", { name: camp, exact: true }).click();
  await waitForPageFonts(page, page.url());
});

test.afterEach(() => expect(unexpected).toEqual([]));

async function navigate(page, group, name) {
  if (group) await openCampGroup(page, group);
  else await openCampNavigation(page);
  await page.locator("#admin-sidebar-items").getByRole("link", { name, exact: true }).click();
  await waitForPageFonts(page, page.url());
}

async function checkHeading(dialog) {
  const close = dialog.getByRole("button", { name: "Schließen" });
  await expect(close.locator("svg")).toHaveCount(1);
  await expect(close).toHaveCSS("width", "44px");
  await expect(close).toHaveCSS("height", "44px");
  const title = await dialog.getByRole("heading", { level: 2 }).boundingBox();
  const box = await close.boundingBox();
  expect(box.x).toBeGreaterThan(title.x + title.width);
  expect(box.y).toBeLessThan(title.y + title.height);
  expect(box.y + box.height).toBeGreaterThan(title.y);
  await expect(close).toBeInViewport({ ratio: 1 });
  await expect(dialog.locator("h2")).toBeInViewport({ ratio: 1 });
  return close;
}

async function checkScroll(trigger, title) {
  const page = trigger.page();
  await trigger.tap();
  const dialog = page.getByRole("dialog", { name: title });
  await expect(dialog).toBeVisible();
  const close = await checkHeading(dialog);
  const start = await close.boundingBox();
  const background = await page.evaluate(() => window.dialogScrollLock.position());
  const body = dialog.locator(".dialog-body");
  await body.evaluate(node => { node.scrollTop = node.scrollHeight; });
  expect(await body.evaluate(node => node.scrollTop)).toBeGreaterThan(0);
  expect(await dialog.evaluate(node => node.scrollTop)).toBe(0);
  expect(await close.boundingBox()).toEqual(start);
  expect(await page.evaluate(() => window.dialogScrollLock.position())).toEqual(background);
  if (title === "Vorlage anlegen" || title === "Vorlage bearbeiten") {
    await expect(dialog.getByRole("button", { name: "Speichern" })).toBeInViewport({ ratio: 1 });
    await expect(dialog.getByRole("button", { name: "Abbrechen" })).toBeInViewport({ ratio: 1 });
  }
  await close.tap();
  await expect(trigger).toBeFocused();
  await trigger.press("Enter");
  await expect(dialog).toBeVisible();
  expect(await body.evaluate(node => node.scrollTop)).toBe(0);
  await expect(close).toBeFocused();
  const colors = await close.evaluate(button => ({
    text: getComputedStyle(button).color,
    fill: getComputedStyle(button).backgroundColor,
    outline: getComputedStyle(button).outlineColor,
    surface: getComputedStyle(button.closest("dialog")).backgroundColor,
  }));
  expectContrast(colors.text, colors.fill, 4.5);
  expectContrast(colors.outline, colors.surface, 3);
  await expectForcedDialogFocus(close);
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
}

async function checkChoice(input) {
  const label = input.page().locator(`label[for="${await input.getAttribute("id")}"]`);
  await expect(input).toHaveCSS("width", "18px");
  await expect(input).toHaveCSS("height", "18px");
  const target = await label.boundingBox();
  expect(Math.round(target.width * 100) / 100).toBeGreaterThanOrEqual(44);
  expect(Math.round(target.height * 100) / 100).toBeGreaterThanOrEqual(44);
  const box = await input.boundingBox();
  expect(box.x).toBeGreaterThanOrEqual(target.x);
  expect(box.y).toBeGreaterThanOrEqual(target.y);
  expect(box.x + box.width).toBeLessThanOrEqual(target.x + target.width);
  expect(box.y + box.height).toBeLessThanOrEqual(target.y + target.height);
  const selected = await input.isChecked();
  // WebKit's native unchecked edge is too light, even when the checked accent is dark.
  if (!selected) await expectEmptyCheckboxEdge(input);
  await label.tap({ position: { x: 3, y: 3 } });
  await expect(input).toBeChecked({ checked: !selected });
  if (selected) await expectEmptyCheckboxEdge(input);
  await input.press("Space");
  await expect(input).toBeChecked({ checked: selected });
}

async function checkTemplateFocus(page) {
  const open = page.getByRole("button", { name: "Vorlage anlegen" });
  await open.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Vorlage anlegen" });
  await expect(dialog.getByRole("button", { name: "Schließen" })).toBeFocused();
  const area = dialog.locator("textarea");
  const height = (await area.boundingBox()).height;
  for (const [key, field] of [
    ["Tab", "name"], ["Tab", "required_slots"], ["Tab", "description"],
    ["Tab", "start_time"], ["Shift+Tab", "description"], ["Shift+Tab", "required_slots"],
  ]) {
    await page.keyboard.press(key);
    // Firefox also exposes the scroll region itself as a tab stop.
    if (field === "name" && await dialog.locator(".dialog-body").evaluate(body => body === document.activeElement)) {
      await page.keyboard.press("Tab");
    }
    const input = dialog.locator(`[name="${field}"]`);
    await expect(input).toBeFocused();
    const focus = await input.evaluate(element => {
      const style = getComputedStyle(element);
      const edge = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
      const box = element.getBoundingClientRect();
      const body = element.closest(".dialog-body").getBoundingClientRect();
      let panel = element.parentElement;
      while (panel.parentElement && getComputedStyle(panel).backgroundColor === "rgba(0, 0, 0, 0)") {
        panel = panel.parentElement;
      }
      return {
        // WebKit focuses a native time segment without :focus-visible on the input.
        visible: (element.type === "time" ? element === document.activeElement : element.matches(":focus-visible"))
          && style.outlineStyle === "solid" && style.outlineWidth === "3px",
        inside: box.top - edge >= body.top && box.bottom + edge <= body.bottom
          && box.left - edge >= body.left && box.right + edge <= body.right,
        color: style.outlineColor, background: getComputedStyle(panel).backgroundColor,
      };
    });
    expect(focus, `${key} to ${field}`).toMatchObject({ visible: true, inside: true });
    expectContrast(focus.color, focus.background, 3);
  }
  expect((await area.boundingBox()).height).toBe(height);
  await page.keyboard.press("Escape");
  await expect(open).toBeFocused();
}

test("Dienstvorlage und Kostenstelle behalten im Querformat Kopf, Schließen und Rückweg", { tag: "@cross-browser" }, async ({ page }) => {
  await navigate(page, "shifts", "Dienstpläne");
  await page.setViewportSize({ width: 568, height: 320 });
  await page.getByRole("link", { name: "Vorlagen", exact: true }).click();
  await waitForPageFonts(page, page.url());
  await checkScroll(page.getByRole("button", { name: "Vorlage anlegen" }), "Vorlage anlegen");
  await checkTemplateFocus(page);
  await checkScroll(page.getByRole("button", { name: "Bearbeiten", exact: true }), "Vorlage bearbeiten");
  await navigate(page, "finance", "Abrechnungsläufe & Kostenstellen");
  const row = page.getByRole("row").filter({ hasText: "Lagerpauschale" });
  const details = row.getByRole("button", { name: "Details" });
  await checkScroll(details, /Lagerpauschale/);
  await details.press("Enter");
  const dialog = page.getByRole("dialog", { name: /Lagerpauschale/ });
  const expenses = dialog.getByRole("region", { name: "Ausgabedetails" });
  const lastAmount = expenses.getByRole("cell", { name: "1,00 €" }).last();
  for (const viewport of [{ width: 568, height: 320 }, { width: 1440, height: 960 }]) {
    await page.setViewportSize(viewport);
    await lastAmount.scrollIntoViewIfNeeded();
    await expect(lastAmount).toBeInViewport({ ratio: 1 });
    await expect(dialog.getByRole("button", { name: "Schließen" })).toBeInViewport({ ratio: 1 });
  }
  await page.keyboard.press("Escape");
  await expect(details).toBeFocused();
});

test("Preise und Dienste behalten große Trefferflächen bei kompakter Auswahl", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await navigate(page, "finance", "Preise verwalten");
  const trigger = page.getByRole("button", { name: "Einzelpreis anlegen" });
  await trigger.tap();
  const dialog = page.getByRole("dialog", { name: "Preisregel anlegen" });
  const close = await checkHeading(dialog);
  await checkChoice(dialog.getByLabel("Für Kinder"));
  await expect(dialog.getByLabel("Für Erwachsene")).toBeChecked();
  await dialog.getByLabel("Name / Bezeichnung").fill("Nicht speichern");
  await close.tap();
  await expect(trigger).toBeFocused();
  const standard = page.getByRole("button", { name: "Preis anlegen", exact: true });
  await standard.press("Enter");
  await expect(dialog).toBeVisible();
  await expect(dialog.getByLabel("Name / Bezeichnung")).toHaveValue("");
  await page.keyboard.press("Escape");
  await expect(standard).toBeFocused();
  await navigate(page, "shifts", "Dienstpläne");
  const item = page.getByRole("checkbox", { name: "Dienst Frühdienst auswählen" });
  const all = page.getByRole("checkbox", { name: "Alle Dienste auswählen" });
  await checkChoice(all);
  await checkChoice(item);
  await expect(item).not.toBeChecked();
  await expect(page.locator("#bulk-delete-btn")).toBeDisabled();
});

test("Benutzer bearbeiten hält Label, Feld und Aktiv-Auswahl zusammen", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await navigate(page, null, "Nutzer");
  await page.getByRole("row").filter({ hasText: "beispiel@" }).getByRole("link", { name: "Bearbeiten" }).click();
  await waitForPageFonts(page, page.url());
  const panel = page.locator(".admin-form-panel");
  await expect(panel).toHaveCSS("border-radius", "12px");
  await expect(panel).toHaveCSS("padding", "16px");
  const header = await page.locator(".admin-topbar").boundingBox();
  expect((await panel.boundingBox()).y - header.y - header.height).toBeCloseTo(16, 1);
  await checkChoice(page.getByRole("checkbox", { name: "Aktiv" }));
  const username = page.locator("#id_username");
  const label = await page.locator('label[for="id_username"]').boundingBox();
  expect((await username.boundingBox()).y - label.y - label.height).toBeCloseTo(4, 1);
});

test("Essen, Aushang und Versand bleiben allein durch die Auswahl unverändert", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await navigate(page, "participants", "Essensübersicht");
  await page.getByRole("link", { name: "Essenseinstellungen ändern" }).click();
  await waitForPageFonts(page, page.url());
  await checkChoice(page.getByRole("checkbox", { name: /Teilnehmer-Erinnerungen/ }));
  await checkChoice(page.getByRole("checkbox", { name: /Bestellhinweise/ }));
  await navigate(page, null, "Information versenden");
  const recipient = page.getByRole("checkbox", { name: /Lea Beispiel/ });
  await checkChoice(recipient);
  await page.getByRole("link", { name: "Bearbeiten", exact: true }).click();
  await waitForPageFonts(page, page.url());
  await checkChoice(page.getByRole("checkbox", { name: "Im Kiosk anzeigen" }));
  expect(runDjangoShell(testInfo.workerIndex, `
from billing.models import CampAnnouncement, EmailBatch, EmailDelivery, PushMessage
print(EmailBatch.objects.count(), EmailDelivery.objects.count(), PushMessage.objects.count(), CampAnnouncement.objects.get().is_active)
`).trim()).toBe("0 0 0 True");
});

test("Preisregel behält beim Bearbeiten Werte, Bestätigung und große direkte Treffer", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await navigate(page, "finance", "Preise verwalten");
  const edit = page.getByRole("row").filter({ hasText: "Ausflug & Fahrt" }).getByRole("link", { name: "Bearbeiten" });
  await edit.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Preisregel bearbeiten" });
  await expect(dialog.getByLabel("Für Kinder")).not.toBeChecked();
  // Firefox normalizes the trailing zeroes of number inputs.
  for (const [label, amount] of [["Einzelpreis", 4.5], ["Fördersatz", 25]]) {
    const field = dialog.getByLabel(label);
    await expect(field).toHaveJSProperty("valueAsNumber", amount);
    await expect(field).toHaveAttribute("step", "0.01");
  }
  const remove = dialog.getByRole("button", { name: "Löschen" });
  const save = dialog.getByRole("button", { name: "Speichern" });
  await expect(remove).toHaveAttribute("form", "delete-form");
  await expect(save).toHaveAttribute("form", "dialog-form");
  expect(await remove.evaluate(el => getComputedStyle(el).backgroundColor))
    .not.toEqual(await save.evaluate(el => getComputedStyle(el).backgroundColor));
  const confirmation = page.waitForEvent("dialog");
  const tap = remove.tap();
  const prompt = await confirmation;
  expect(prompt.type()).toBe("confirm");
  await prompt.dismiss();
  await tap;
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(edit).toBeFocused();

  // The same link provides a standalone page when the modal handler is unavailable.
  await page.goto(await edit.getAttribute("href"));
  await waitForPageFonts(page, page.url());
  const group = page.getByRole("group", { name: "Art:" });
  const other = group.getByRole("radio", { name: "Sonstiges" });
  const drink = group.getByRole("radio", { name: "Getränk" });
  await expect(other).toBeChecked();
  await other.press("ArrowLeft");
  await expect(drink).toBeChecked();
  await expect(drink).toBeFocused();
  await expect(drink).toHaveCSS("outline-style", "solid");
  await expect(drink).toHaveCSS("outline-width", "3px");
  await page.keyboard.press("ArrowRight");
  await expect(other).toBeChecked();
  await expect(other).toBeFocused();
  for (const choice of [drink, page.locator("#id_applies_to_children")]) {
    await expect(choice).not.toBeChecked();
    const visible = await choice.evaluate(input => {
      const mark = getComputedStyle(input, "::before");
      return [mark.width, mark.height, input.offsetWidth, input.offsetHeight];
    });
    expect(visible).toEqual(["18px", "18px", 44, 44]);
    await choice.tap();
    await expect(choice).toBeChecked();
    await page.emulateMedia({ forcedColors: "active" });
    const mark = await choice.evaluate(input => {
      const face = getComputedStyle(input, "::before");
      const ink = input.type === "radio" ? face.borderColor : getComputedStyle(input, "::after").borderLeftColor;
      return { ink, surface: face.backgroundColor, forced: matchMedia("(forced-colors: active)").matches };
    });
    expect(mark.forced).toBe(true);
    expectContrast(mark.ink, mark.surface, 3);
    await page.emulateMedia({ forcedColors: "none" });
    // Re-enter by keyboard. Firefox keeps pointer focus after a tap followed by Space alone.
    await choice.press("Shift+Tab");
    await page.keyboard.press("Tab");
    await expect(choice).toBeFocused();
    await page.keyboard.press("Space");
    const focus = await choice.evaluate(input => {
      const style = getComputedStyle(input);
      return {
        visible: input.matches(":focus-visible") && style.outlineStyle === "solid",
        // The text begins at the edge of the enlarged input.
        edge: parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset),
      };
    });
    expect(focus.visible).toBe(true);
    expect(focus.edge).toBeLessThan(0);
  }
});
