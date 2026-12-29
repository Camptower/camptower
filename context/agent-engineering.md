# CampTower engineering and UI contracts

Use only the relevant section. AGENTS.md defines boundary and delivery policy; CONTRIBUTING.md defines required checks. Keep this reference task-specific.

## Domain and security

- Keep views thin and domain workflows/calculations in services; reuse validators, forms, factories and storage helpers. Document public and non-obvious contracts. Keep management commands and data migrations idempotent.
- Validate untrusted input at form/import/API boundaries: type, format, length and allowed values. Validate uploaded content, sanitize filenames and use secure storage/temporary directories. Use Django ORM/parameterized SQL; justify and test raw SQL.
- Keep secrets in environment/secret storage and use cryptographically secure randomness. Catch specific exceptions; broad boundary handlers must retain diagnostic context without sensitive fields. Use structured, safe logging and correlation IDs for critical paths, not print debugging.
- Use select_related/prefetch_related where needed and avoid N+1 queries. Financial and settlement-altering writes are atomic. Preserve audit history and fail closed at authorization and tenant ownership boundaries.

## UI and Stitch

- Use the existing screen from Stitch project 10047472687122415544. If missing, generate the relevant screen/state there using only synthetic data. Export and integrate HTML/CSS; do not invent a substitute if unavailable. Record screen ID, route, state, viewport and app revision in the PR and show representative desktop/mobile evidence.
- CampTower logo/favicon is the default; club branding only through explicit white-label settings. Preserve accessible semantic HTML, labels, keyboard operation and focus, mobile layouts, existing CSS/vanilla JS and localization.
- Keep menus anchored; use the shared native dialog for short actions with standalone fallback, visible labelled close control and focus restoration; use dedicated flows for complex/sensitive operations. Confirm destructive or settlement-altering actions with clear feedback.
- Verify representative desktop/mobile states against actual application behavior, including light/dark when affected, console errors, requests, keyboard, error/disabled states and overflow. Encode the meaningful regression in Playwright or pytest. Do not send real personal data or secrets to Stitch.
- If a service-worker cached asset changes, bump PWA_CACHE_VERSION and update its exact regression test.

## Verification and publication

- Use the existing .venv and package-lock.json. For focused commands and full verification see CONTRIBUTING.md and the test map; use exact results and side effects with a relevant failure case. Mock only I/O boundaries or time when needed.
- Stage only the assigned changes; follow Conventional Commits and changelog naming in CONTRIBUTING.md. Do not bypass sandbox or authentication. When a browser requires platform permission, request the actual necessary access, not broader permissions.
- CI and long-running tests: see the Workers skill's monitoring reference only when needed. Report actual run ID, head SHA, pass/fail/skip evidence. Keep unfinished PRs draft.
