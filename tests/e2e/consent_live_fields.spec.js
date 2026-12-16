const { expect, test } = require("./fixtures");

test("changing the count edits actual draft fields without submitting", async ({ page }) => {
  await page.goto("/setup/");
  await page.locator("#id_username").fill("demo");
  await page.locator("#id_email").fill("demo@example.test");
  await page.locator("#id_password1").fill("synthetic-demo-42");
  await page.locator("#id_password2").fill("synthetic-demo-42");
  await page.getByRole("button", { name: "Admin anlegen" }).click();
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
});
