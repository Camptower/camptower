const { test, expect, openAdmin, runDjangoShell } = require("./fixtures");
const { openCampGroup } = require("./kioskAccess");

test("Admin assigns a tariff through finance and checks the resulting subsidy", async ({ page }, testInfo) => {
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
  await page.getByLabel("Name").fill("Tariftest");
  await page.getByLabel("Jahr").fill("2026");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page).toHaveURL(/\/camps\/\d+\/$/);
  const campId = new URL(page.url()).pathname.split("/")[2];
  runDjangoShell(testInfo.workerIndex, `
from billing.models import Participant, Charge
person = Participant.objects.create(camp_id=${campId}, first_name="Mira", last_name="Beispiel", is_youth_group=True, hilfssatz="0.5", berufssatz="0.8")
Charge.objects.create(participant=person, kind=Charge.Kind.OTHER, description="Ausflug", quantity=1, unit_price="100", foerdersatz="0.4")
`);
  await openCampGroup(page, "finance");
  await page.getByRole("link", { name: "Abrechnungsläufe & Kostenstellen", exact: true }).click();
  const section = page.getByRole("region", { name: "Eigene Tarifgruppen" });
  const name = section.getByRole("textbox", { name: "Name" });
  await name.fill("Ferienkurs");
  await section.getByLabel("Gruppenfaktor (%)").fill("75");
  await section.getByRole("button", { name: "Tarifgruppe hinzufügen" }).click();
  const member = section.getByLabel("Jugendgruppenmitglied");
  await member.selectOption({ index: 1 });
  await section.getByLabel("Tarifgruppe", { exact: true }).selectOption({ label: "Ferienkurs · 75 %" });
  const save = section.getByRole("button", { name: "Zuordnung speichern" });
  page.once("dialog", dialog => dialog.dismiss());
  await save.press("Enter");
  await expect(save).toBeFocused();
  page.once("dialog", dialog => dialog.accept());
  await save.press("Enter");
  await expect(member).toContainText("Ferienkurs");
  const totals = page.getByRole("region", { name: "Finanzübersicht" });
  await expect(totals).toContainText("16,00 €");
  await expect(section.getByRole("radio", { name: /^Persönliche Sätze/ })).toBeChecked();
  await page.setViewportSize({ width: 390, height: 844 });
  await section.getByRole("radio", { name: /^Gruppenfaktor/ }).check();
  page.once("dialog", dialog => dialog.accept());
  await section.getByRole("button", { name: "Berechnung speichern" }).click();
  await expect(totals).toContainText("30,00 €");
  await expect(section.getByRole("radio", { name: /^Gruppenfaktor/ })).toBeChecked();
  for (const [width, colorScheme] of [[1440, "light"], [390, "dark"], [320, "light"]]) {
    await page.setViewportSize({ width, height: 844 });
    await page.emulateMedia({ colorScheme });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  expect(errors).toEqual([]);
});
