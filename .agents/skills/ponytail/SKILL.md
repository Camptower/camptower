---
name: ponytail
description: Find the smallest complete change when simplifying code, removing bloat, or choosing an implementation.
license: MIT
---

# Ponytail (CampTower adaptation)

Use the first approach that fully satisfies the requested contract: avoid unneeded scope, reuse the repository's existing implementation, use standard library or platform features, then installed dependencies, then the simplest readable new code. Read affected callers and tests before choosing.

Preserve correctness, security, access and tenant boundaries, data integrity, accessibility, error handling, migration history and test coverage. Do not treat fewer lines as success if the behavior is weaker. Follow AGENTS.md for authorization, TDD and verification. Explain material tradeoffs or remaining checks.

Adapted from [DietrichGebert/ponytail at c018488](https://github.com/DietrichGebert/ponytail/blob/c01848810e995f356b91dfcf5d1d24fa8c5dda67/skills/ponytail/SKILL.md), MIT. No session-wide hooks, external runtime or forced response style.
