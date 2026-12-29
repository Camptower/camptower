---
name: cost-aware-subagent-orchestrator
description: Compatibility entrypoint for existing explicit cost-aware delegation requests; see Workers.
---

# Cost-aware orchestrator

The canonical workflow is now [Workers](../workers/SKILL.md). Use its proportional delegation, model selection, budget and verification guidance. Existing explicit user-set limits still apply. Do not activate two orchestrators or add a passive monitoring agent.

When cost-bounded delegation is explicitly requested, agree on the maximum usage or agent runs before the first worker. If a weekly usage meter is available and the user has not selected a stricter limit, pause for approval before consuming 10 additional percentage points or when 25% or less remains. If the meter is unavailable, enforce the agreed finite run budget instead. Do not treat this rule as permission to buy additional usage or require workers for small tasks.
