const { expect, test } = require("./fixtures");

test("the guardian code accepts pasted digits and waits for manual submission", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  const requests = [];
  page.on("request", request => { if (request.method() === "POST") requests.push(request.url()); });
  for (const viewport of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    await page.goto("/guardian/access/code/");
    const code = page.getByRole("textbox", { name: "Einmalcode:", exact: true });
    await expect(code).toHaveAttribute("autocomplete", "one-time-code");
    await expect(code).toHaveAttribute("inputmode", "numeric");
    await expect(code).toHaveAttribute("maxlength", "8");
    await expect(code).toHaveAccessibleDescription(/acht Ziffern.*E-Mail/);
    const invitation = page.getByLabel("Einladung:", { exact: true });
    await expect(invitation).toHaveAccessibleDescription(/Einladungskennung.*8-4-4-4-12/);
    const before = requests.length;
    await code.focus();
    await page.keyboard.insertText("00123456");
    await expect(code).toHaveValue("00123456");
    await expect(page).toHaveURL(/\/guardian\/access\/code\/$/);
    expect(requests).toHaveLength(before);
    await page.screenshot({ path: testInfo.outputPath(`guardian-code-${viewport.width}.png`) });
    await invitation.fill("Ungültiges Format");
    await code.fill("123");
    await page.getByRole("button", { name: "Einmalcode prüfen" }).press("Enter");
    await expect(invitation).toHaveAttribute("aria-invalid", "true");
    await expect(code).toHaveAttribute("aria-invalid", "true");
    await expect(code).toHaveAccessibleDescription(/acht Ziffern/);
    await expect(code).toHaveValue("");
    expect(requests).toHaveLength(before + 1);
  }
});

test("a refused code stays anonymous and in the same reading column", { tag: "@cross-browser" }, async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/guardian/access/code/");
  const invitation = page.getByLabel("Einladung:", { exact: true });
  const code = page.getByLabel("Einmalcode:", { exact: true });
  await invitation.fill("00000000-0000-0000-0000-000000000000");
  await code.fill("00123456");
  await page.getByRole("button", { name: "Einmalcode prüfen" }).press("Enter");
  const notice = page.getByText("Der Zugang ist ungültig oder nicht mehr verfügbar.", { exact: true });
  await expect(notice).toHaveCount(1);
  await expect(notice).toBeInViewport({ ratio: 1 });
  await expect(invitation).toHaveValue("");
  await expect(code).toHaveValue("");
  await expect(page).toHaveURL(/\/guardian\/access\/code\/$/);
  const layout = await page.locator("main").evaluate(root => {
    const form = root.querySelector("form.guardian-code__form").getBoundingClientRect();
    const message = root.querySelector(".message.error").getBoundingClientRect();
    return { aligned: message.x === form.x && message.width === form.width, width: message.width };
  });
  expect(layout.aligned).toBe(true);
  expect(layout.width).toBeLessThanOrEqual(600);
});
