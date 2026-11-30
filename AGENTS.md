# AGENTS.md

A "dark factory" workflow template: specs go in, tested and merged code comes out, quality gated by hidden holdout scenarios. This file is for agents (and humans) working in a repo that uses it. Replace this paragraph with one describing your product, and point to its `README.md`.

## How work flows (runs on Claude Code subagents, no API key)
0. **Research first, unless the human has already written a clear spec.** For any new feature: research the options, present them with pros and cons, and wait for the human to choose. Only then does the `spec-writer` draft the spec. Never bake an unchosen approach into a spec.
1. The `spec-writer` subagent (Sonnet) drafts a spec in `specs/` from a description. A human reviews it and sets `Status: ready`.
2. `/factory specs/<slug>.md` runs the orchestrator (`.claude/commands/factory.md`).
3. The `factory-builder` subagent (Haiku) implements the spec in a pooled worktree (`factory/worktree.py` reuses idle ones, max 3), with tests and its own end-to-end run-through.
4. `holdout-evaluator` subagents (Haiku, high effort) read and run the real built code against `holdout/` scenarios: 1 run each, escalated to 3 (2 of 3) only when the first run fails. `python factory/gate.py` applies the rule, 90% of scenarios.
5. **Fix what the evaluators find.** Real defects they report beyond the scenario verdicts (crashes, leaks, inconsistencies) are collected by the orchestrator, turned into a fix-up spec, built, and rechecked against the affected scenarios plus new scenarios for the fixes. Do not ask whether to fix them; do not merge with known real defects unfixed. Only genuine design choices go to the human.
6. If tests, the run-through, the gate, the recheck and CI (`checks`) all pass, the orchestrator squash-merges automatically (`--no-merge` to hold).

Details and ops checklist: `docs/factory.md`. Design rationale: `docs/design.md`.

## Rules for the orchestrator (the session that runs or delegates the factory)
- Report completions without being asked. The moment a delegated run, PR, merge or CI result lands, tell the human in the conversation: outcome, PR link, merge state, gate result. Never wait for an "any updates?".
- Report failures and blockers the same way, with what is needed from the human.
- Keep a rolling one-line status when something is long-running, but do not poll CI or sessions to produce it; react to notifications.

## Rules for the builder agent
- Implement exactly the spec given. Outside it, write a new spec, don't guess.
- Never read `holdout/`. On gate failure you get one line only.
- Small PRs: one spec, one PR, tests included.
- Do not invent a stack the spec did not choose.
- Never commit secrets.

## Cost rules
- Max 3 build attempts per spec.
- Spec writer: Sonnet. Builder: Haiku. Evaluators: Haiku at high effort, 1 run per scenario, 3 only on a first-run fail. Fix-up findings are batched, max 2 rounds, rechecks touch only affected scenarios.
- Worktrees are reused, never accumulated: pool of at most 3.
