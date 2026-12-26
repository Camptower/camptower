const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

module.exports = async function globalSetup() {
  const previous = {
    E2E_DB_SNAPSHOT_DIR: process.env.E2E_DB_SNAPSHOT_DIR,
    DJANGO_SETTINGS_MODULE: process.env.DJANGO_SETTINGS_MODULE,
    PYTHONPATH: process.env.PYTHONPATH,
  };
  const runDir = fs.mkdtempSync(path.join(os.tmpdir(), "camptower-e2e-"));
  const snapshot = path.join(runDir, "schema.sqlite3");
  const python = fs.existsSync(".venv/bin/python") ? ".venv/bin/python" : "python";
  const databaseUrl = `sqlite:////${snapshot.replace(/^\//, "")}`;
  try {
    execFileSync(python, ["src/manage.py", "migrate", "--noinput"], {
      cwd: process.cwd(),
      stdio: ["ignore", "pipe", "inherit"],
      env: {
        ...process.env,
        DATABASE_URL: databaseUrl,
        DJANGO_SETTINGS_MODULE: "config.settings",
        DJANGO_DEBUG: "1",
        DJANGO_SECRET_KEY: "test_sk_playwright_local_only",
      },
    });
    process.env.E2E_DB_SNAPSHOT_DIR = runDir;
    process.env.PYTHONPATH = [process.cwd(), previous.PYTHONPATH].filter(Boolean).join(path.delimiter);
    process.env.DJANGO_SETTINGS_MODULE = "tests.e2e.server_settings";
  } catch (error) {
    fs.rmSync(runDir, { recursive: true, force: true });
    throw error;
  }
  return async () => {
    for (const [name, value] of Object.entries(previous)) {
      if (value === undefined) delete process.env[name];
      else process.env[name] = value;
    }
    fs.rmSync(runDir, { recursive: true, force: true });
  };
};
