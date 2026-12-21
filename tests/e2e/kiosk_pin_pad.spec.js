const { runDjangoShell, expect, test } = require("./fixtures");
const { openKiosk } = require("./kioskAccess");

test("the kiosk PIN pad edits the protected field without submitting", async ({ page }, testInfo) => {
  runDjangoShell(testInfo.workerIndex, `
from billing.models import Camp, CampKioskAccess
access, _ = CampKioskAccess.objects.get_or_create(camp=Camp.objects.get(is_active=True))
access.set_pin("864208")
access.save()
`);
  await page.setViewportSize({ width: 390, height: 844 });
  await openKiosk(page, "/kiosk/login/");
  const pin = page.getByLabel("PIN:", { exact: true });
  const pad = page.getByRole("group", { name: "PIN-Ziffernfeld" });
  await expect(pin).toHaveAttribute("type", "password");
  await pad.getByRole("button", { name: "0", exact: true }).press("Enter");
  await pad.getByRole("button", { name: "1", exact: true }).click();
  await expect(pin).toHaveValue("01");
  await pad.getByRole("button", { name: "Letzte Ziffer löschen" }).click();
  await expect(pin).toHaveValue("0");
  await expect(page).toHaveURL(/\/kiosk\/login\/$/);
  await page.screenshot({ path: testInfo.outputPath("kiosk-pin-mobile.png") });
  await pad.getByRole("button", { name: "Leeren", exact: true }).click();
  await expect(pin).toHaveValue("");
  await pin.fill("0023");
  await expect(pin).toHaveValue("0023");
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.screenshot({ path: testInfo.outputPath("kiosk-pin-desktop.png") });
});
