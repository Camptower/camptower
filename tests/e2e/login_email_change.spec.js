const { expect, fillSetupToken, runDjangoShell, test: base } = require("./fixtures");

// Isolate worker DB so login email changes cannot affect other specs' accounts.
const test = base.extend({
  djangoServer: [async ({ djangoServer }, use) => {
    await use(djangoServer);
  }, { scope: "worker" }],
});

const OLD_EMAIL = "mara.muster@example.test";
const NEW_EMAIL = "mara.neu@example.test";
const PASSWORD = "synthetic-email-change-pass-42";
const SSO_EMAIL = "sso.muster@example.test";
const SSO_PASSWORD = "synthetic-sso-pass-42";

function enableWorkerSmtp(workerIndex) {
  runDjangoShell(
    workerIndex,
    `
from billing.models import EmailConfiguration
config = EmailConfiguration.load()
config.enabled = True
config.host = "smtp.example.test"
config.from_name = "CampTower"
config.from_email = "noreply@example.test"
config.save()
`
  );
}

function deliverOutboxAndExtractConfirmPath(workerIndex) {
  const output = runDjangoShell(
    workerIndex,
    `
import re
from django.core.mail.backends.base import BaseEmailBackend
from billing.email_delivery import send_due_email_deliveries

sent_messages = []
class CaptureBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        sent_messages.extend(email_messages)
        return len(email_messages)

result = send_due_email_deliveries(connection=CaptureBackend())
assert result.sent >= 1, f"Expected sent email, got {result}"
pattern = re.compile(r"(/account/email/confirm/[^/\\s?#]+/)")
for message in reversed(sent_messages):
    match = pattern.search(message.body)
    if match:
        print(match.group(1))
        raise SystemExit(0)
raise SystemExit("No confirmation link found in captured messages")
`
  );
  const confirmPath = output.trim().split(/\r?\n/).pop();
  expect(confirmPath).toMatch(/^\/account\/email\/confirm\/[^/]+\/$/);
  return confirmPath;
}

function createExternalManagedUser(workerIndex) {
  runDjangoShell(
    workerIndex,
    `
from django.contrib.auth import get_user_model
from billing.models import UserProfile

User = get_user_model()
user, _ = User.objects.get_or_create(username="sso-mara", defaults={"email": "${SSO_EMAIL}"})
user.email = "${SSO_EMAIL}"
user.set_password("${SSO_PASSWORD}")
user.save()
UserProfile.objects.update_or_create(user=user, defaults={"external_identity_managed": True})
`
  );
}

function expirePendingLoginEmailChange(workerIndex) {
  runDjangoShell(
    workerIndex,
    `
from datetime import timedelta
from django.utils import timezone
from billing.models import LoginEmailChangeRequest

change_request = LoginEmailChangeRequest.objects.filter(
    new_email="mara.abgelaufen@example.test", used_at__isnull=True, cancelled_at__isnull=True
).get()
change_request.expires_at = timezone.now() - timedelta(minutes=1)
change_request.save(update_fields=["expires_at"])
`
  );
}

async function setupAccountAndEnableSmtp(page, workerIndex) {
  enableWorkerSmtp(workerIndex);
  await page.goto("/setup/");
  if (new URL(page.url()).pathname === "/login/") {
    await page.locator("#id_username").fill(OLD_EMAIL);
    await page.locator("#id_password").fill(PASSWORD);
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  } else {
    await expect(page.getByRole("heading", { name: "Ersteinrichtung" })).toBeVisible();
    await page.locator("#id_username").fill("mara");
    await page.locator("#id_email").fill(OLD_EMAIL);
    await page.locator("#id_password1").fill(PASSWORD);
    await page.locator("#id_password2").fill(PASSWORD);
    await fillSetupToken(page);
    await page.getByRole("button", { name: "Admin anlegen" }).click();
  }
  await expect(page).toHaveURL(/\/camps\/?$/);
}

async function captureLayout(page, testInfo, filename) {
  // Playwright injects an inline style to sync WebKit screenshots. Keep the
  // strict CSP and console checks intact and capture artifacts in the other engines.
  if (testInfo.project.name !== "webkit") {
    await page.screenshot({ path: testInfo.outputPath(filename), fullPage: true });
  }
}

async function expectNoHorizontalOverflow(page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

test("self-service login email change works across desktop, mobile, light, and dark themes", { tag: "@cross-browser" }, async ({ page, browser }, testInfo) => {
  const redactConfirmation = (value) => value.replace(/(\/account\/email\/confirm\/)[^/\s?#]+/g, "$1[REDACTED]");
  const consoleErrors = [];
  const failedRequests = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") {
      consoleErrors.push(redactConfirmation(msg.text()));
    }
  });
  page.on("response", (response) => {
    if (response.status() >= 400 && !response.url().includes("/favicon")) {
      failedRequests.push(`${response.status()} ${redactConfirmation(response.url())}`);
    }
  });

  await page.setViewportSize({ width: 1280, height: 900 });
  await setupAccountAndEnableSmtp(page, testInfo.workerIndex);

  // Use the entry point an administrator sees: profile menu, then profile dialog.
  const profileMenu = page.locator(".admin-profile-menu");
  const profileMenuSummary = profileMenu.locator(":scope > summary");
  await profileMenuSummary.focus();
  await profileMenuSummary.press("Enter");
  const profileLink = profileMenu.getByRole("link", { name: /Profileinstellungen/i });
  await profileLink.focus();
  await profileLink.press("Enter");
  const profileDialog = page.getByRole("dialog", { name: "Profileinstellungen" });
  await expect(profileDialog).toBeVisible();
  await expect(profileDialog.getByRole("region", { name: "Anmelde-E-Mail" })).toBeVisible();

  const firstName = profileDialog.locator('input[name="first_name"]');
  const firstNameBefore = await firstName.inputValue();
  const dialogEmailChangeLink = profileDialog.getByRole("link", { name: /Anmelde-E-Mail ändern/i });
  await firstName.fill("Synthetic unsaved name");
  let discardPromptSeen = false;
  page.once("dialog", async (dialog) => {
    expect(dialog.message()).toBe("Ungespeicherte Änderungen verwerfen?");
    discardPromptSeen = true;
    await dialog.dismiss();
  });
  await dialogEmailChangeLink.click();
  await expect(profileDialog).toBeVisible();
  await expect(page).toHaveURL(/\/camps\/?$/);
  await expect(firstName).toHaveValue("Synthetic unsaved name");
  expect(discardPromptSeen).toBe(true);
  await firstName.fill(firstNameBefore);
  await profileDialog.press("Escape");
  await expect(profileDialog).toBeHidden();
  await expect(profileMenuSummary).toBeFocused();

  // Keyboard activation of the link in the reopened dialog reaches the change page.
  await profileMenuSummary.press("Enter");
  await profileLink.focus();
  await profileLink.press("Enter");
  await expect(dialogEmailChangeLink).toBeVisible();
  await dialogEmailChangeLink.focus();
  await dialogEmailChangeLink.press("Enter");
  await expect(page).toHaveURL(/\/account\/email\/$/);

  // Keep the full-page profile screenshot as the direct-route visual fallback.
  await page.goto("/account/profile/");
  await expect(page.locator('input[name="email"]')).toHaveCount(0);
  const loginEmailRegion = page.getByRole("region", { name: "Anmelde-E-Mail" });
  await expect(loginEmailRegion.getByText(OLD_EMAIL, { exact: true })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await captureLayout(page, testInfo, "email-change-profile-desktop.png");

  // Open change page via keyboard activation.
  const changeLink = loginEmailRegion.getByRole("link", { name: /Anmelde-E-Mail ändern/i });
  await changeLink.focus();
  await changeLink.press("Enter");
  await expect(page).toHaveURL(/\/account\/email\/$/);
  await expect(page.getByText("Bestätige deine Identität", { exact: false })).toBeVisible();
  await captureLayout(page, testInfo, "email-change-form-desktop-light.png");
  await page.setViewportSize({ width: 390, height: 884 });
  await expectNoHorizontalOverflow(page);
  await captureLayout(page, testInfo, "email-change-form-mobile-light.png");
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expectNoHorizontalOverflow(page);
  await captureLayout(page, testInfo, "email-change-form-mobile-dark.png");
  await page.setViewportSize({ width: 1280, height: 1024 });
  await page.emulateMedia({ colorScheme: "light" });
  await expectNoHorizontalOverflow(page);

  // Invalid password shows an error without creating a pending request.
  await page.getByLabel(/Neue E-Mail-Adresse/i).fill(NEW_EMAIL);
  await page.getByLabel(/Aktuelles Passwort/i).fill("wrong-password-123");
  await page.getByRole("button", { name: /Bestätigungslink senden/i }).click();
  await expect(page).toHaveURL(/\/account\/email\/$/);
  await expect(page.getByRole("alert")).toBeVisible();
  await captureLayout(page, testInfo, "email-change-error-desktop.png");

  // Valid submission creates a pending state and shows cancel button.
  await page.getByLabel(/Neue E-Mail-Adresse/i).fill(NEW_EMAIL);
  await page.getByLabel(/Aktuelles Passwort/i).fill(PASSWORD);
  await page.getByRole("button", { name: /Bestätigungslink senden/i }).click();
  await expect(page.getByText(NEW_EMAIL)).toBeVisible();
  const cancelBtn = page.getByRole("button", { name: /Anfrage abbrechen/i });
  await expect(cancelBtn).toBeVisible();
  await captureLayout(page, testInfo, "email-change-pending-desktop.png");

  // The pending state must also be visible from the actual profile-menu dialog.
  await page.locator(".admin-profile-menu > summary").click();
  await page.locator(".admin-profile-menu").getByRole("link", { name: /Profileinstellungen/i }).click();
  await expect(profileDialog.getByRole("region", { name: "Anmelde-E-Mail" }).getByText(NEW_EMAIL)).toBeVisible();
  await expect(profileDialog.getByRole("button", { name: /Anfrage abbrechen/i })).toBeVisible();
  await profileDialog.press("Escape");

  // Cancel clears pending state and keeps old email.
  await cancelBtn.click();
  await expect(page.getByRole("region", { name: "Aktuelle Anmelde-E-Mail" }).or(page.locator("main")).getByText(OLD_EMAIL).first()).toBeVisible();
  await expect(page.getByRole("button", { name: /Anfrage abbrechen/i })).toHaveCount(0);

  // Request again and deliver via the local outbox worker.
  await page.goto("/account/email/");
  await page.getByLabel(/Neue E-Mail-Adresse/i).fill(NEW_EMAIL);
  await page.getByLabel(/Aktuelles Passwort/i).fill(PASSWORD);
  await page.getByRole("button", { name: /Bestätigungslink senden/i }).click();
  const confirmPath = deliverOutboxAndExtractConfirmPath(testInfo.workerIndex);

  // Verify logged-out confirmation page loads own-profile.css with strict headers.
  const anonContext = await browser.newContext({ baseURL: new URL(page.url()).origin, viewport: { width: 1280, height: 900 } });
  try {
    const anonPage = await anonContext.newPage();
    const anonResp = await anonPage.goto(confirmPath);
    expect(anonResp.status()).toBe(200);
    expect(anonResp.headers()["cache-control"]).toBe("no-store");
    expect(anonResp.headers()["referrer-policy"]).toBe("strict-origin");
    await expect(anonPage.locator('link[rel="stylesheet"][href*="own-profile.css"]')).toHaveCount(1);
    await expectNoHorizontalOverflow(anonPage);
    const anonHeading = anonPage.getByRole("heading", { name: "Anmelde-E-Mail bestätigen" });
    await expect(anonHeading).toHaveCSS("font-size", "24px");
    await captureLayout(anonPage, testInfo, "email-change-confirm-logged-out-desktop.png");
  } finally {
    await anonContext.close();
  }

  // Verify confirmation response headers and light/dark + mobile/desktop layouts.
  const confirmResponse = await page.goto(confirmPath);
  expect(confirmResponse.status()).toBe(200);
  expect(confirmResponse.headers()["cache-control"]).toBe("no-store");
  expect(confirmResponse.headers()["referrer-policy"]).toBe("strict-origin");
  await expectNoHorizontalOverflow(page);
  const confirmHeading = page.getByRole("heading", { name: "Anmelde-E-Mail bestätigen" });
  await expect(confirmHeading).toHaveCSS("font-size", "24px");
  await captureLayout(page, testInfo, "email-change-confirm-desktop.png");

  await page.setViewportSize({ width: 390, height: 844 });
  await expectNoHorizontalOverflow(page);
  await captureLayout(page, testInfo, "email-change-confirm-mobile.png");

  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expectNoHorizontalOverflow(page);
  await captureLayout(page, testInfo, "email-change-confirm-mobile-dark.png");

  await page.setViewportSize({ width: 1280, height: 900 });
  await expectNoHorizontalOverflow(page);
  await captureLayout(page, testInfo, "email-change-confirm-desktop-dark.png");

  // Confirm via button press, verify updated profile email, then log in with the new email.
  const confirmBtn = page.getByRole("button", { name: /bestätigen/i });
  await confirmBtn.focus();
  await expect(confirmBtn).toBeFocused();
  await confirmBtn.press("Enter");
  await expect(page).toHaveURL(/\/account\/profile\/$/);
  await expect(loginEmailRegion.getByText(NEW_EMAIL, { exact: true })).toBeVisible();
  await captureLayout(page, testInfo, "email-change-profile-desktop-dark.png");

  await page.emulateMedia({ colorScheme: "light", reducedMotion: "no-preference" });
  await page.locator(".admin-profile-menu > summary").click();
  await page.locator(".admin-profile-menu").getByRole("button", { name: /Abmelden/i }).click();
  await page.waitForURL(/\/login\/?$/);
  await page.locator("#id_username").fill(NEW_EMAIL);
  await page.locator("#id_password").fill(PASSWORD);
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/?$/);

  expect(consoleErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("externally managed account shows IdP hint and hides local email change controls", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  createExternalManagedUser(testInfo.workerIndex);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/login/");
  await page.locator("#id_username").fill(SSO_EMAIL);
  await page.locator("#id_password").fill(SSO_PASSWORD);
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/?$/);

  await page.locator(".admin-profile-menu > summary").click();
  await page.locator(".admin-profile-menu").getByRole("link", { name: /Profileinstellungen/i }).click();
  const ssoProfileDialog = page.getByRole("dialog", { name: "Profileinstellungen" });
  await expect(ssoProfileDialog.getByRole("region", { name: "Anmelde-E-Mail" })).toBeVisible();
  await expect(ssoProfileDialog.getByText(SSO_EMAIL, { exact: true })).toBeVisible();
  await expect(ssoProfileDialog.getByRole("link", { name: "Anmelde-E-Mail ändern" })).toHaveCount(0);
  await ssoProfileDialog.press("Escape");
  await page.goto("/account/profile/");
  const loginEmailRegion = page.getByRole("region", { name: "Anmelde-E-Mail" });
  await expect(loginEmailRegion.getByText(SSO_EMAIL, { exact: true })).toBeVisible();
  await expect(loginEmailRegion.locator("p").filter({ hasText: /Identitätsanbieter|Authelia|SSO/i }).first()).toBeVisible();
  await expect(page.locator('a[href="/account/email/"]')).toHaveCount(0);
  await expect(page.locator('input[name="email"]')).toHaveCount(0);
  await expectNoHorizontalOverflow(page);
  const ssoBanner = loginEmailRegion.locator(".email-change-banner");
  await expect(ssoBanner).not.toHaveClass(/email-change-banner--warning/);
  await expect(ssoBanner).not.toHaveClass(/email-change-banner--error/);
  await captureLayout(page, testInfo, "email-change-sso-profile-desktop.png");
});

test("expired confirmation is read-only on desktop and mobile", { tag: "@cross-browser" }, async ({ page }, testInfo) => {
  enableWorkerSmtp(testInfo.workerIndex);
  runDjangoShell(testInfo.workerIndex, `
from django.contrib.auth import get_user_model
get_user_model().objects.create_user(username="expiry", email="expiry@example.test", password="${PASSWORD}")
`);
  await page.goto("/login/");
  await page.locator("#id_username").fill("expiry@example.test");
  await page.locator("#id_password").fill(PASSWORD);
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL(/\/camps\/?$/);
  await page.goto("/account/email/");
  await page.getByLabel(/Neue E-Mail-Adresse/i).fill("mara.abgelaufen@example.test");
  await page.getByLabel(/Aktuelles Passwort/i).fill(PASSWORD);
  await page.getByRole("button", { name: /Bestätigungslink senden/i }).click();
  await expect(page.getByRole("button", { name: /Anfrage abbrechen/i })).toBeVisible();
  const confirmPath = deliverOutboxAndExtractConfirmPath(testInfo.workerIndex);
  expirePendingLoginEmailChange(testInfo.workerIndex);

  const response = await page.goto(confirmPath);
  expect(response.status()).toBe(400);
  expect(response.headers()["cache-control"]).toBe("no-store");
  expect(response.headers()["referrer-policy"]).toBe("strict-origin");
  await expect(page.getByRole("button", { name: "Änderung bestätigen" })).toHaveCount(0);
  await expect(page.getByRole("alert")).toContainText(/zeitlich begrenzt gültig/i);
  const heading = page.getByRole("heading", { name: "Link ungültig oder abgelaufen" });
  for (const [device, width, height, size] of [["desktop", 1280, 1024, "24px"], ["mobile", 390, 884, "18px"]]) {
    await page.setViewportSize({ width, height });
    await expect(heading).toHaveCSS("font-size", size);
    for (const colorScheme of ["light", "dark"]) {
      await page.emulateMedia({ colorScheme });
      await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
      await expectNoHorizontalOverflow(page);
      await captureLayout(page, testInfo, `email-change-expired-${device}-${colorScheme}.png`);
    }
  }
  await page.getByRole("link", { name: "Zurück zum Profil" }).click();
  const region = page.getByRole("region", { name: "Anmelde-E-Mail" });
  await expect(region.getByText("expiry@example.test", { exact: true })).toBeVisible();
});
