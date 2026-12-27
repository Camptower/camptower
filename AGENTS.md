# CampTower agent guide

CampTower is a Django/Python application with server-rendered templates, vanilla JavaScript, PostgreSQL and Playwright. Follow the user's requested outcome and the repository's existing contracts. A closer AGENTS.md may refine the local workflow.

## Boundaries

- Keep changes scoped; preserve unrelated work and existing public, financial, permission and migration contracts. Ask only when material ambiguity, scope expansion or a required approval prevents safe progress.
- Use only synthetic data and disposable local tests. Tests must not use external networks, real APIs, production access or real email delivery. Keep secrets, PINs, payment information and all real personal data out of logs, commits, screenshots and external tools.
- Never push directly to main. Merge, force-push, live deployment, new dependency or external publication require their own applicable approval. On an authorized task branch, commit and push checked progress within the authorized scope; opening or marking a PR ready needs its own applicable authorization. Ready is not merge approval.
- Proceed independently with reversible local investigation, edits and verification within the approved task; do not interrupt for routine steps.

## Find the relevant context

- [Contribution and verification](CONTRIBUTING.md), [domain context index](context/index.md), [test map](tests/TEST_MAP.md), [architecture and operations](docs/README.md), [engineering and UI contracts](context/agent-engineering.md).
- For unfamiliar code use focused search; use Graphify when it adds evidence and refresh the graph after source changes if available. /graphify explicitly invokes the Graphify skill. Check current code and tests before trusting summaries.
- Read only the context relevant to the task. Update the affected context card with a changed domain contract in the same PR.
- For simplification use [Ponytail](.agents/skills/ponytail/SKILL.md); for substantial independent work [Workers](.agents/skills/workers/SKILL.md); for restructuring agent context [ICM Architect](.agents/skills/icm-architect/SKILL.md). Small tasks normally need none.

## Deliver the change

- Prefer the smallest complete change, reuse existing code and keep architecture, Django conventions, typed interfaces and trust boundaries intact. For behavioral changes use red-green-refactor: witness a relevant failing test before production edits. Documentation-only changes need no artificial failing test.
- For security, payments, authentication, authorization, migrations and tenant boundaries, verify failure modes, ownership and data integrity. Do not remove coverage, weaken assertions or hide failures; record environmental failures distinctly.
- For UI changes use the CampTower Stitch project `10047472687122415544` as source of truth; follow the [UI contract](context/agent-engineering.md#ui-and-stitch). Preserve accessibility, branding and consistent interaction.
- Run affected checks first; run required full verification before committing changes under src/ or tests/ and before requesting review of runtime changes. Follow CONTRIBUTING.md and CI. A src/ change needs a changelog entry. Docs-only changes can use applicable static checks. Report exact revision, evidence, and remaining limitations.
- Finish the agreed acceptance criteria before requesting review. When a method fails, use evidence to change the hypothesis rather than repeating an equivalent failure. Stop at a genuine blocker or approval boundary. No new unrelated work.
- Use the available model appropriate to task complexity; prefer native, model-capability-based delegation only when justified, respecting actual usage limits and user-selected effort. CI status reads and waits need no extra agent by default.

Begin user-facing replies with the current user's name when explicitly available. Report meaningful milestones and blockers rather than routine command narration.
