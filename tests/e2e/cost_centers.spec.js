const { test, expect, openAdmin, runDjangoShell } = require("./fixtures");
const { openCampGroup } = require("./kioskAccess");

test("Admin manages cost centers and allocates an expense from the finance menu", async ({ page }, testInfo) => {
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", event => {
    if (event.type() === "error") errors.push(event.text());
  });
  page.on("response", response => {
    if (response.status() >= 400) errors.push(response.url());
  });
  await openAdmin(page);
  await page.getByRole("link", { name: "Lager anlegen" }).click();
  await page.getByLabel("Name").fill("Kostenstellen-Testlager");
  await page.getByLabel("Jahr").fill("2026");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page).toHaveURL(/\/camps\/\d+\/$/);
  const campId = new URL(page.url()).pathname.split("/")[2];
  runDjangoShell(testInfo.workerIndex, `
from billing.models import Expense
Expense.objects.create(camp_id=${campId}, description="Werkzeug", category="Einkauf", amount="42.50")
`);
  await openCampGroup(page, "finance");
  const financeLink = page.getByRole("link", { name: "Abrechnungsläufe & Kostenstellen", exact: true });
  await financeLink.click();
  const section = page.getByRole("region", { name: "Eigene Kostenstellen" });
  const name = section.getByRole("textbox", { name: "Name der Kostenstelle" });
  await expect(section.getByText("Noch keine eigenen Kostenstellen angelegt.")).toBeVisible();
  await name.fill("Werkstatt");
  await name.press("Enter");
  const deactivate = section.getByRole("button", { name: "Werkstatt deaktivieren" });
  await expect(deactivate).toBeVisible();
  await name.fill("werkstatt");
  await section.getByRole("button", { name: "Kostenstelle hinzufügen" }).click();
  await expect(name).toHaveAttribute("aria-invalid", "true");
  await expect(name).toHaveAccessibleDescription(/bereits/);
  page.once("dialog", dialog => dialog.dismiss());
  await deactivate.press("Enter");
  await expect(deactivate).toBeFocused();
  page.once("dialog", dialog => dialog.accept());
  await deactivate.press("Enter");
  const activate = section.getByRole("button", { name: "Werkstatt aktivieren" });
  await expect(activate).toBeVisible();
  for (const [width, colorScheme] of [[1440, "light"], [390, "dark"], [320, "light"]]) {
    await page.setViewportSize({ width, height: 844 });
    await page.emulateMedia({ colorScheme });
    await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    expect((await activate.boundingBox()).height).toBeGreaterThanOrEqual(44);
  }
  page.once("dialog", dialog => dialog.accept());
  await activate.press("Enter");
  await expect(deactivate).toBeVisible();
  await openCampGroup(page, "finance");
  await page.locator('#admin-sidebar-items [data-camp-nav-group="finance"]')
    .getByRole("link", { name: /^Auslagen/ }).click();
  await page.getByRole("link", { name: "Genehmigen & Umlegen" }).click();
  await page.getByLabel("Umlagemethode").selectOption("cost_center");
  await page.getByLabel("Kostenstelle", { exact: false }).selectOption({ label: "Werkstatt" });
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await expect(page).toHaveURL(/\/expenses\/$/);
  await openCampGroup(page, "finance");
  await financeLink.click();
  const row = page.getByRole("row").filter({ hasText: "Werkstatt" });
  await expect(row).toContainText("42,50 €");
  await row.getByRole("button", { name: "Details" }).click();
  await expect(page.getByRole("dialog")).toContainText("Werkzeug");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(errors).toEqual([]);
});
