const setupToken = require("node:crypto").randomBytes(32).toString("base64url");
const { test: base, expect } = require('@playwright/test');
const { execFileSync, spawn } = require('child_process');
const fs = require('fs');
const http = require('http');
const os = require('os');
const path = require('path');

function e2eDatabaseUrl(workerIndex, basePort = Number(process.env.PLAYWRIGHT_PORT || 3101)) {
  const dbPath = path.join(process.env.E2E_DB_SNAPSHOT_DIR || os.tmpdir(), `e2e_${basePort}_${workerIndex}.sqlite3`);
  return `sqlite:////${dbPath.replace(/^\//, "")}`;
}

// Keep the server and its data setup on the same isolated worker database.
function djangoEnv(workerIndex, variables) {
  return {
    ...process.env,
    ...variables,
    DATABASE_URL: e2eDatabaseUrl(workerIndex),
    DJANGO_DEBUG: '1',
    DJANGO_SECRET_KEY: 'test_sk_playwright_local_only',
  };
}

function runDjangoShell(workerIndex, source, variables = {}) {
  const python = fs.existsSync('.venv/bin/python') ? '.venv/bin/python' : 'python';
  return execFileSync(python, ['src/manage.py', 'shell', '-v', '0', '-c', source], {
    encoding: 'utf8',
    env: djangoEnv(workerIndex, variables),
  });
}

async function fillSetupToken(page) {
  await page.locator("#id_setup_token").fill(setupToken);
}

async function submitFirstAdminForm(page, username = "admin") {
  await page.locator("#id_username").fill(username);
  await page.locator("#id_email").fill("admin@example.test");
  await page.locator("#id_password1").fill("strong-test-pass-123");
  await page.locator("#id_password2").fill("strong-test-pass-123");
  await fillSetupToken(page);
  await page.getByRole("button", { name: "Admin anlegen" }).click();
}

async function openAdmin(page) {
  await page.goto("/setup/");
  if (new URL(page.url()).pathname === "/setup/") {
    await expect(page.getByRole("heading", { name: "Ersteinrichtung" })).toBeVisible();
    await submitFirstAdminForm(page);
  } else {
    await expect(page.getByRole("heading", { name: "CampTower" })).toBeVisible();
    await page.getByLabel("Benutzername oder E-Mail:").fill("admin@example.test");
    await page.getByLabel("Passwort:").fill("strong-test-pass-123");
    await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  }
  await expect(page).toHaveURL(/\/camps\/$/);
}

async function openDjangoAdmin(page) {
  await page.goto("/setup/");
  if (await page.getByRole("heading", { name: "Ersteinrichtung" }).isVisible().catch(() => false)) {
    await submitFirstAdminForm(page);
    await expect(page.getByRole("heading", { name: "Lager" })).toBeVisible();
    await page.waitForLoadState("load");
  }

  await page.goto("/admin/login/");
  if (page.url().includes("/admin/login")) {
    await page.locator("#id_username").fill("admin");
    await page.locator("#id_password").fill("strong-test-pass-123");
    await page.getByRole("button", { name: /Log in|Anmelden/ }).click();
  }
  await expect(page).toHaveURL(/\/admin\/?$/);
}

function waitForHttpServer(baseURL, serverProcess) {
  const deadline = Date.now() + 30_000;

  return new Promise((resolve, reject) => {
    let settled = false;

    const finish = (callback, value) => {
      if (settled) {
        return;
      }
      settled = true;
      serverProcess.off('exit', handleExit);
      callback(value);
    };

    const handleExit = (code, signal) => {
      finish(reject, new Error(`Django E2E server exited before readiness. code=${code} signal=${signal}`));
    };

    const poll = () => {
      const request = http.get(baseURL, (response) => {
        response.resume();
        finish(resolve);
      });

      request.on('error', (error) => {
        if (Date.now() >= deadline) {
          finish(reject, new Error(`Django E2E server did not become ready: ${error.message}`));
          return;
        }
        setTimeout(poll, 250);
      });
      request.setTimeout(1_000, () => {
        request.destroy(new Error('Readiness request timed out'));
      });
    };

    serverProcess.once('exit', handleExit);
    poll();
  });
}

const test = base.extend({
  pushOrigins: [process.env.WEB_PUSH_ALLOWED_ORIGINS || "", { scope: "worker", option: true }],
  offlineShiftMorning: ["", { scope: "worker", option: true }],
  djangoServer: [async ({ pushOrigins, offlineShiftMorning }, use, workerInfo) => {
    const basePort = Number(process.env.PLAYWRIGHT_PORT || 3101);
    const port = basePort + workerInfo.workerIndex;
    const workerEnv = djangoEnv(workerInfo.workerIndex);
    const dbPath = workerEnv.DATABASE_URL.slice("sqlite:///".length);
    const baseURL = `http://localhost:${port}`;

    if (!process.env.E2E_DB_SNAPSHOT_DIR && fs.existsSync(dbPath)) {
      fs.unlinkSync(dbPath);
    }

    const env = {
      ...workerEnv,
      FIRST_ADMIN_SETUP_TOKEN: setupToken,
      E2E_OFFLINE_SHIFT_MORNING: offlineShiftMorning,
      PLAYWRIGHT_PORT: String(port),
      DJANGO_ALLOWED_HOSTS: 'localhost',
      WEB_PUSH_ALLOWED_ORIGINS: pushOrigins,
      PASSKEY_ENABLED: '1',
      PASSKEY_RP_ID: 'localhost',
      PASSKEY_RP_NAME: 'Fliegerlager E2E',
      PASSKEY_ORIGIN: baseURL,
    };

    const serverProcess = spawn('bash', ['scripts/start-e2e.sh'], { env, cwd: process.cwd() });

    await waitForHttpServer(baseURL, serverProcess);

    await use(baseURL);

    if (!serverProcess.killed) {
      serverProcess.kill();
    }
    // Cleanup DB
    if (fs.existsSync(dbPath)) {
      fs.unlinkSync(dbPath);
    }
  }, { scope: 'worker' }],

  baseURL: async ({ djangoServer }, use) => {
    await use(djangoServer);
  }
});

// WebKit can cancel a late font request when the next navigation starts.
async function waitForPageFonts(page, url, javaScriptEnabled = true) {
  await page.waitForURL(url, { waitUntil: "load" });
  if (!javaScriptEnabled && page.context().browser().browserType().name() === "firefox") {
    // Firefox does not settle in-page promises with scripts disabled. Poll the same font set from the runner.
    await expect.poll(() => page.evaluate(() => {
      document.body.getBoundingClientRect();
      return document.fonts.status;
    })).toBe("loaded");
    return;
  }
  await page.evaluate(async () => {
    // Force the first layout to discover fonts before reading the ready promise.
    document.body.getBoundingClientRect();
    await document.fonts.ready;
  });
}

function expectContrast(foreground, background, minimum) {
  const luminance = color => color.match(/[\d.]+/g).slice(0, 3).map(n => Number(n) / 255)
    .map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0);
  // The tested tokens must be opaque. A translucent focus ring cannot be measured as solid RGB.
  expect(foreground).toMatch(/^rgb\(/);
  expect(background).toMatch(/^rgb\(/);
  const values = [luminance(foreground), luminance(background)];
  const ratio = (Math.max(...values) + 0.05) / (Math.min(...values) + 0.05);
  expect(ratio, `${foreground} on ${background}`).toBeGreaterThanOrEqual(minimum);
}

// A dark checked accent does not guarantee a visible native edge in WebKit.
async function expectEmptyCheckboxEdge(input) {
  await expect(input).not.toBeChecked();
  await expect(input).toHaveCSS("border-top-style", "solid");
  await expect(input).toHaveCSS("border-top-width", "1px");
  const colors = await input.evaluate(field => {
    let panel = field.parentElement;
    while (panel.parentElement && getComputedStyle(panel).backgroundColor === "rgba(0, 0, 0, 0)") {
      panel = panel.parentElement;
    }
    return { edge: getComputedStyle(field).borderTopColor, surface: getComputedStyle(panel).backgroundColor };
  });
  expectContrast(colors.edge, colors.surface, 3);
}

async function dragAcrossBackdrop(page, dialog) {
  await expect.poll(() => dialog.evaluate(node => node.getBoundingClientRect().top)).toBeGreaterThan(3);
  await page.mouse.move(15, 3);
  await page.mouse.down();
  await page.mouse.move(260, 3, { steps: 8 });
  await page.mouse.up();
  await expect(dialog).toBeVisible();
}

// Compare with the system palette, which differs between browsers and themes.
async function expectForcedDialogFocus(control) {
  const page = control.page();
  await page.emulateMedia({ forcedColors: "active" });
  await expect(control).toBeFocused();
  const colors = await control.evaluate(button => {
    const sample = document.createElement("span");
    sample.style.color = "CanvasText";
    button.after(sample);
    const canvasText = getComputedStyle(sample).color;
    sample.remove();
    return {
      forced: matchMedia("(forced-colors: active)").matches,
      visible: button.matches(":focus-visible"),
      canvasText,
    };
  });
  expect(colors.forced).toBe(true);
  expect(colors.visible).toBe(true);
  await expect(control).toHaveCSS("outline-style", "solid");
  await expect(control).toHaveCSS("outline-width", "3px");
  await expect(control).toHaveCSS("outline-color", colors.canvasText);
  await page.emulateMedia({ forcedColors: "none" });
}

exports.expectContrast = expectContrast;
exports.dragAcrossBackdrop = dragAcrossBackdrop;
exports.expectEmptyCheckboxEdge = expectEmptyCheckboxEdge;
exports.expectForcedDialogFocus = expectForcedDialogFocus;
exports.waitForPageFonts = waitForPageFonts;
exports.test = test;
exports.expect = expect;
exports.runDjangoShell = runDjangoShell;
exports.openAdmin = openAdmin;
exports.openDjangoAdmin = openDjangoAdmin;
exports.fillSetupToken = fillSetupToken;
exports.submitFirstAdminForm = submitFirstAdminForm;
