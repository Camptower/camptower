const { expect, test } = require("./fixtures");

test("the guardian code accepts pasted digits and waits for manual submission", async ({ page }, testInfo) => {
  for (const viewport of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    await page.goto("/guardian/access/code/");
    const code = page.getByRole("textbox", { name: "Einmalcode:", exact: true });
    await expect(code).toHaveAttribute("autocomplete", "one-time-code");
    await expect(code).toHaveAttribute("inputmode", "numeric");
    await code.focus();
    await page.keyboard.insertText("00123456");
    await expect(code).toHaveValue("00123456");
    await expect(page).toHaveURL(/\/guardian\/access\/code\/$/);
    await page.screenshot({ path: testInfo.outputPath(`guardian-code-${viewport.width}.png`) });
  }
});
