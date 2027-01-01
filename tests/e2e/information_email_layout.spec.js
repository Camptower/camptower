const { test, expect } = require("@playwright/test");
const { runDjangoShell } = require("./fixtures");

test("Meal information remains readable on narrow screens and without head styles", { tag: "@cross-browser" }, async ({ page }, info) => {
  const html = runDjangoShell(info.workerIndex, String.raw`
from django.template.loader import render_to_string
print(render_to_string("billing/information_email.html", {
    "subject": "Abendessen & Anmeldung",
    "body": "Freitag, 12.07.2030 um 18:00 Uhr\nPreis: 7,50 €\n\nBitte bis Donnerstag anmelden.\n\n---\nGesendet von: Team Küche",
}))
`);
  await page.setContent(html);
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { level: 1 })).toHaveText("Abendessen & Anmeldung");
  await expect(main.locator("p")).toHaveCount(3);
  for (const [width, colorScheme] of [[960, "light"], [320, "dark"]]) {
    await page.setViewportSize({ width, height: 480 });
    await page.emulateMedia({ colorScheme });
    const dark = colorScheme === "dark";
    await expect(main).toHaveCSS("background-color", dark ? "rgb(24, 33, 43)" : "rgb(255, 255, 255)");
    await expect(main.locator("p").first()).toHaveCSS("color", dark ? "rgb(244, 246, 248)" : "rgb(24, 33, 43)");
    await expect(main.locator("p").first()).toHaveCSS("font-size", "16px");
    expect((await main.boundingBox()).width).toBeLessThanOrEqual(Math.min(width, 632));
    if (process.env.CAMPTOWER_UI_EVIDENCE) {
      await page.screenshot({ path: info.outputPath(`meal-${width}.png`) });
    }
  }
  await page.locator("style").evaluate(node => node.remove());
  await expect(main).toHaveCSS("background-color", "rgb(255, 255, 255)");
  await expect(main).toHaveCSS("color", "rgb(24, 33, 43)");
  await main.evaluate(node => {
    node.querySelector("h1").textContent = "A".repeat(160);
    node.querySelector("p").textContent = "B".repeat(250);
  });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
});
