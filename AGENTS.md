# Agent Instructions

## Communication

- Begin every user-facing response with the current user's name when it is available from explicit user, profile, or session context; never guess a name.

## Scope And Precedence

- These rules apply to the entire repository. A closer nested `AGENTS.md` may add or override rules for its subtree.
- Inspect only the files needed for the task. Preserve all pre-existing working-tree changes and never stage, rewrite, or remove unrelated work.
- Follow `CONTRIBUTING.md` for human-facing setup and pull-request conventions.
- For CI and long-running test monitoring, always apply `.agents/skills/cost-aware-subagent-orchestrator/SKILL.md`: delegate passive monitoring to a Low agent and delegate any resulting diagnosis by complexity. This is standing authorization for that workflow, within the skill's budget and escalation rules.

## Workflow

- For larger assignments, define responsibilities and file ownership before work begins. The lead agent owns shared components and integration. When work can proceed in parallel without overlapping files, delegate at least one self-contained implementation package and assign independent review separately. Keep one writer per file and preserve existing stacks and approval boundaries. Record who implemented and who reviewed the work, with test evidence, in the PR. Briefly explain upfront when work is too tightly coupled or agents are unavailable. Keep small changes together. Put independent work such as local demo data or test startup in its own PR.
- Use the CampTower Stitch project (ID `10047472687122415544`) as the source of truth for UI design. Find the matching screen before implementation. If a screen, component, or state is missing, use Stitch to generate it in the same project. For a partial screen, give Stitch the existing screen and specify what to add and where.
- Integrate the exported HTML and CSS into the app. Preserve application behavior, access controls, and accessibility. Compare the rendered result with Stitch on desktop and mobile. In the PR, record the Stitch screen ID, route, state, viewport, and app revision for representative screenshots. Use only synthetic data. Never send secrets or personal data to Stitch. If Stitch or its export is unavailable, report the exact blocker. Do not invent a substitute or claim a match.
- Use CampTower branding throughout the standard product, including the logo and favicon. Never fall back to club branding. Support custom branding only through explicit white-label configuration.

1. **Explore:** inspect the relevant tree, contracts, tests, and history. For codebase questions, query Graphify first as described below.
2. **Plan:** before editing, present a concrete plan and wait for explicit implementation approval unless the user already granted it.
3. **Implement (Strict TDD — Red → Green → Refactor):** follow strict Test-Driven Development for every behavioral change, bug fix, and pull request:
   - **Red:** before editing production code under `src/`, write or update automated tests covering the intended behavior, edge cases, and failure modes using synthetic placeholder data only; run the targeted test suite against unmodified `src/` and observe the expected failures.
   - **Green:** make the smallest coherent production change under `src/` needed to turn the failing tests green without weakening, skipping, or deleting tests.
   - **Refactor:** clean up duplication, structure, typing, and docstrings while keeping all targeted tests green.
   - **`/swarm` order:** never allow implementation workers to modify `src/` before failing tests exist — complete test authoring (**Phase 1 — Red**, posting `[red]`) before implementation (**Phase 2 — Green & Refactor**, posting `[green]`), followed by companion test/changelog updates (**Phase 3 — Done**) and read-only verification (**Phase 4 — Verify**).
   - **Non-behavioral exceptions:** pure documentation, formatting, or configuration-only changes with no testable runtime contract do not require a Red step (explicitly note why in the PR summary).
4. **Verify:** run focused checks first, then every required full check. Review the diff and observable behavior.
5. **Commit:** publish one coherent task after verification using the Git workflow below.

- Resolve risky ambiguity by asking the user directly; never write clarification questions into tracked files.
- Troubleshoot from a stated hypothesis and interpret each result. Do not repeat the same failed approach; after three equivalent blockers, report the evidence and required external action.
- Never weaken, skip, or delete tests to obtain a passing result. Distinguish regressions from documented pre-existing or environmental failures.

## Project Map

- For codebase questions, handovers, or a change to domain rules, use [$camptower-context-lake](.agents/skills/camptower-context-lake/SKILL.md).
- `src/config/`: Django settings, middleware, and root routing.
- `src/billing/`: domain app. Keep views thin; put shared calculations and workflows in services.
- `src/billing/importers.py` and `exporters.py`: validated file boundaries and generated reports.
- `src/templates/` and `src/static/`: server-rendered UI and assets.
- `tests/`: pytest tests, factories, and Playwright E2E coverage.
- `scripts/`: canonical local setup, test, and operational helpers.

## Commands

Run commands from the repository root. Use the existing `.venv` and `package-lock.json`; do not migrate package managers unless requested.

| Purpose | Command |
| --- | --- |
| Django check | `.venv/bin/python src/manage.py check` |
| Focused Python test | `.venv/bin/python -m pytest tests/test_<area>.py` |
| Python suite | `.venv/bin/python -m pytest` |
| Lint and format check | `.venv/bin/python -m ruff check .` and `.venv/bin/python -m ruff format --check .` |
| Type check | `.venv/bin/python -m mypy src` |
| Browser suite | `npm run test:e2e` |
| Full local verification | `npm run test:local` followed by `.venv/bin/python -m mypy src` |

- Playwright needs access to browser binaries outside the workspace sandbox; request the required sandbox escalation for `npm run test:e2e`.
- Tests must not use external networks, real APIs, or real email delivery. Mock only I/O boundaries and time; test domain logic directly.
- Use `tests/factories.py` for reusable data and assert exact results and side effects, including a relevant failure or edge case.

## Engineering Rules

- Prefer KISS, explicit names, typed contracts, guard clauses, and focused patches. Add abstractions only when they remove current complexity or duplication.
- Refactor legacy code only when necessary to make the requested change safe; keep that refactor scoped and covered by characterization tests.
- Document public APIs and non-obvious contracts with standard docstrings, including parameters, return values, and raised exceptions where applicable. Comments explain rationale, not syntax.
- Make optional values explicit in type contracts. Management commands and data migrations must be idempotent.
- Keep calculations as pure as practical and isolate file, email, API, and storage effects behind dedicated helpers.
- Prevent N+1 queries with `select_related()` or `prefetch_related()` when iterating relations. Use `transaction.atomic()` for financial and settlement-altering writes.
- Use the Django ORM and parameterized operations. Raw SQL requires explicit justification and focused tests.

## Security And Privacy

- Validate untrusted input at the form, importer, or API boundary for type, length, format, and allowed values.
- Never commit or log secrets, passwords, PINs, payment details, imported personal data, or other PII. Do not use `print()` for diagnostics; use structured logging only where operationally useful, with correlation IDs on critical request paths.
- Use environment variables or a secret manager for secrets and `secrets`, not `random`, for security-sensitive values.
- Validate uploaded file content as well as extensions, sanitize filenames, and use Django storage or secure temporary directories to prevent traversal.
- Verify a dependency's exact package name and current repository compatibility before proposing it. Ask before adding any undeclared third-party dependency.
- Catch specific exceptions. A broad boundary exception must log safe diagnostic context and preserve the stack trace; never use `except Exception: pass`.

## Frontend

- Use semantic, accessible, mobile-first HTML. Every control needs an associated label or accessible name; actions use `<button>` rather than scripted placeholder links.
- Keep templates presentational, reuse includes, avoid inline styles and jQuery, and prefer existing vanilla JavaScript, Flexbox, and Grid patterns.
- Keep small menus anchored to their trigger and layered above content. Use the shared native `<dialog>` for short in-context actions with a standalone fallback. Center the dialog in the visible viewport, keep a labelled X close button at the top right while content scrolls, and restore focus on Escape and close. Retain dedicated flows for complex or sensitive changes. Confirm destructive or settlement-altering actions and report outcomes through Django messages.
- Format currency and dates consistently with the configured locale.
- When a static asset listed by `service_worker()` changes, bump `PWA_CACHE_VERSION` and update the exact cache-name regression test so installed PWAs receive the new asset.
- Before automating UI assertions, exercise the smallest runnable change against real application state with a Playwright-controlled browser at representative desktop and mobile viewports; include light and dark themes when affected.
- Check keyboard operation, disabled and error states, overflow or overlap, browser console errors, and failed requests. Then encode the verified behavior and discovered edge cases in deterministic Playwright or pytest regression tests.

## Git And Pull Requests

- For an existing pull request, preserve verified, reviewable progress as separate commits on its existing task branch when the task authorizes commits. Keep the pull request in draft until the agreed scope and required checks are complete; mark it ready only after that point. Explicit task instructions that forbid commits, pushes, merges, or readiness changes take precedence.
- After verification, automatically create a scoped Conventional Commit when the task allows commits. Automatically push the task branch and create or update one draft PR when the applicable authorization covers that publication. Do not request approval again for the same approved scope.
- Keep the PR in draft until implementation and required checks are complete. Mark it ready for review only when this publication step is authorized. Readiness does not authorize merging or deployment.
- Stage only files changed for the current task. Never include pre-existing staged or unstaged changes. Do not push directly to `main`.
- Before committing changes under `src/` or `tests/`, run `.venv/bin/python -m pytest` and `npm run test:e2e` plus all other relevant checks. Never commit known failing checks.
- Any change under `src/` requires a `changelog/` entry. Use `<branch-name>.md` until a PR number exists, then rename it to `pr-<number>-<short-title>.md`.
- If authentication, permissions, or remote state blocks publishing, keep the verified local commit intact and report the exact blocker; never bypass security controls.

## Graphify

- When the user types `/graphify`, invoke the Graphify skill before doing anything else.
- When `graphify-out/graph.json` exists, begin codebase questions with `graphify query "<question>"`; use `graphify path` or `graphify explain` for focused relationships.
- Use `graphify-out/wiki/index.md` for broad navigation. Read `GRAPH_REPORT.md` only when focused queries are insufficient.
- Dirty generated graph files are expected and do not invalidate queries. After modifying source code, run `graphify update .`; do not stage unrelated generated output.
