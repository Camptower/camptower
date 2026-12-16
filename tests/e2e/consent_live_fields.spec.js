const { expect, test } = require("./fixtures");

test("changing the count edits actual draft fields without submitting", async ({ page }, testInfo) => {
  await page.goto("/setup/");
  await page.locator("#id_username").fill("demo");
  await page.locator("#id_email").fill("demo@example.test");
  await page.locator("#id_password1").fill("synthetic-demo-42");
  await page.locator("#id_password2").fill("synthetic-demo-42");
  await page.getByRole("button", { name: "Admin anlegen" }).click();
  await page.goto("/camps/1/edit/");
  await page.getByRole("checkbox", { name: "Lagerregeln und Unterlagen" }).check();
  await page.getByRole("button", { name: "Speichern", exact: true }).click();
  await page.goto("/camps/1/consent/rules/");
  const count = page.getByLabel("Anzahl Online-Felder");
  await count.fill("2");
  const second = page.getByLabel("Feld 2 · Beschriftung");
  await expect(second).toBeVisible();
  await second.fill("Synthetische Beschriftung");
  await count.fill("0");
  await expect(second).toBeHidden();
  await expect(page.locator("#id_field_1_label")).toBeDisabled();
  await count.fill("2");
  await expect(second).toHaveValue("Synthetische Beschriftung");
  await page.getByLabel("Art der Fassung").selectOption("declaration");
  await page.getByLabel("Bezeichnung für diese Erklärung").fill("synthetische_erklaerung");
  await page.locator("#id_title").fill("Synthetische Erklärung");
  await page.locator("#id_text").fill("Dies sind ausschließlich Testdaten.");
  await page.getByLabel("Feld 1 · Schlüssel").fill("erstes_feld");
  await page.getByLabel("Feld 1 · Beschriftung").fill("Synthetischer Name");
  await page.getByLabel("Feld 2 · Schlüssel").fill("zweites_feld");
  await count.fill("1");
  expect(await page.locator('form').filter({ has: count }).evaluate(
    (form) => new FormData(form).has("field_1_label"),
  )).toBe(false);
  await page.getByRole("button", { name: "Als Entwurf speichern" }).click();
  await expect(page.getByText("Entwurf gespeichert. Bitte vor der Veröffentlichung prüfen.")).toBeVisible();
  await page.getByRole("link", { name: "Entwurf bearbeiten" }).click();
  await expect(count).toHaveValue("1");
  await expect(page.getByLabel("Feld 1 · Beschriftung")).toHaveValue("Synthetischer Name");

  const settings = page.url();
  const review = "/camps/1/consent/submissions/";
  const guardians = "/camps/1/consent/guardians/";
  for (const [size, viewport] of [
    ["desktop", { width: 1440, height: 900 }],
    ["mobile", { width: 390, height: 844 }],
  ]) {
    await page.setViewportSize(viewport);
    for (const [name, url, heading] of [
      ["settings", settings, "Regeln einstellen"],
      ["review", review, "Einreichungen kontrollieren"],
      ["guardians", guardians, "Elternkontakte zuordnen"],
    ]) {
      await page.goto(url);
      await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
      await page.screenshot({ path: testInfo.outputPath(`${name}-${size}.png`), fullPage: true });
    }
  }

});
