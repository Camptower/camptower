const { test, expect, openAdmin } = require("./fixtures");

test("Admin switches mail provider without exposing credentials @cross-browser", async ({ page }) => {
  const issues = [];
  page.on("pageerror", error => issues.push(error.message));
  await openAdmin(page);
  await page.goto("/settings/email/");
  const provider = page.locator("#id_provider");
  const host = page.getByLabel("SMTP-Host");
  const token = page.getByLabel("Cloudflare API-Token");
  await provider.selectOption("smtp");
  await expect(host).toBeVisible();
  await expect(token).toBeDisabled();
  await provider.focus();
  await provider.selectOption("cloudflare");
  await expect(host).toBeDisabled();
  await expect(host).toBeHidden();
  await expect(token).toBeVisible();
  await expect(token).toHaveAttribute("type", "password");
  const help = page.getByText("Cloudflare einrichten");
  await help.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(/Im Free-Tarif/)).toBeVisible();
  await page.locator("#id_from_email").fill("sender@example.test");
  await page.locator("#id_cloudflare_account_id").fill("invalid");
  await token.fill("synthetic-browser-token");
  const save = page.getByRole("button", { name: "Einstellungen speichern" });
  await save.click();
  await expect(page.getByText(/32 Hex-Zeichen/)).toBeVisible();
  await expect(token).toHaveValue("");
  await expect(host).toBeHidden();
  await page.locator("#id_cloudflare_account_id").fill("b".repeat(32));
  await token.fill("synthetic-browser-token");
  await save.click();
  await expect(page.getByText("E-Mail-Einstellungen wurden gespeichert.")).toBeVisible();
  await expect(provider).toHaveValue("cloudflare");
  await expect(token).toHaveValue("");
  for (const width of [1440,390]) {
    await page.setViewportSize({width, height: 844});
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
  }
  await provider.selectOption("smtp");
  await expect(host).toBeEnabled();
  await expect(token).toBeHidden();
  await host.fill("smtp.example.test");
  await page.getByLabel("SMTP-Passwort").fill("synthetic-smtp-password");
  await save.click();
  await expect(page.getByText("E-Mail-Einstellungen wurden gespeichert.")).toBeVisible();
  await expect(provider).toHaveValue("smtp");
  expect(issues).toEqual([]);
});

test("Cloudflare accepts internationalized domains in all three settings fields @cross-browser", async ({ page }) => {
  await openAdmin(page);
  await page.goto("/settings/email/");
  const provider = page.locator("#id_provider");
  await provider.selectOption("cloudflare");
  await page.locator("#id_cloudflare_account_id").fill("c".repeat(32));
  await page.getByLabel("Cloudflare API-Token").fill("synthetic-browser-token");
  const sender = page.locator("#id_from_email");
  const reply = page.locator("#id_reply_to");
  const recipient = page.locator("#id_test_recipient");
  await sender.fill("Team@bücher.test");
  await reply.fill("Antwort@bücher.test");
  await recipient.fill("Parent+Test@müller.test");
  await page.getByRole("button", { name: "Einstellungen speichern" }).click();
  await expect(page.getByText("E-Mail-Einstellungen wurden gespeichert.")).toBeVisible();
  await expect(sender).toHaveValue("Team@bücher.test");
  await expect(reply).toHaveValue("Antwort@bücher.test");
  await provider.selectOption("smtp");
  for (const field of [sender, reply, recipient]) {
    await expect(field).toHaveAttribute("type", "email");
  }
  // Restore the shared worker's SMTP defaults using synthetic configuration.
  await sender.fill("sender@example.test");
  await reply.fill("");
  await page.getByLabel("SMTP-Host").fill("smtp.example.test");
  await page.getByLabel("SMTP-Passwort").fill("synthetic-smtp-password");
  await page.getByRole("button", { name: "Einstellungen speichern" }).click();
  await expect(provider).toHaveValue("smtp");
});
