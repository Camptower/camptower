# PR #685: Playwright 1.65.2

- Aktualisiert `@playwright/test` samt transitiven Playwright-Paketen auf `1.65.2`.
- Richtet das digest-gepinnte Playwright-CI-Container-Image (`mcr.microsoft.com/playwright:v1.65.2-noble@sha256:d25b33f3d4d72b7cdc149823ebe8ced8df5d9cd2ceb543cfc92e1bfac071d2e5`) an derselben Version aus und aktualisiert die Workflow-Regressionstests in `tests/test_actions_workflows.py`.
- Prüfung: `scripts/check_playwright_image.py` bestätigt die Übereinstimmung von Image und Lockfile; 110 fokussierte Workflow-/Release-Tests, `ruff`, `manage.py check`, `mypy src` sowie der Multi-Browser-Smoke-Test (`account_recovery_csrf.spec.js` und `legal_pages.spec.js` über Chromium, Firefox und WebKit; `legal_pages.spec.js:132` unter WebKit mit `--timeout=60000` wegen 2-vCPU-Last) haben bestanden.
