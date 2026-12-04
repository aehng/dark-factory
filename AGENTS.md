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

## Worker roles and delegation 
The owner's standing rules for who does what.

**Claude models.** Nothing runs on Opus: it burns the Claude quota too fast. The default is Sonnet at medium effort, for the orchestrating session and for any subagent that is not named below. Specs: `spec-writer` on Sonnet. Spec critic: one shared prompt for both critics, kept in `factory/critic-prompt.md` (the owner's own critic instructions from a Codex agent config such as `~/.codex/agents/luna-low-critic.toml`, copied unchanged, plus the task line "Judge `specs/<slug>.md` for whether a builder could implement it exactly with checkable acceptance, stdlib only, safe unattended. Block only on real defects. Write `VERDICT: READY` or `VERDICT: NOT READY` plus numbered blockers to a verdict file."). Haiku at high effort is the normal critic and gets that file's text at the top of its prompt. A Codex critic is optional and run only when needed (not on every spec): `codex exec -m gpt-6-luna -c model_reasoning_effort=high --sandbox read-only` with the same prompt. The Codex critic is `gpt-6-luna` at high effort everywhere ; until `~/.codex/agents/luna-low-critic.toml` itself is changed from `low` to `high`, pass `-c model_reasoning_effort=high` as shown. Terra is the alternative; gpt-6.x only. `PASS` reads as `VERDICT: READY`, listed concerns are the numbered blockers, `REVIEW FAILED` is not ready. Critics read and never edit. The loop with the spec-writer runs until READY. Evaluators: Haiku at high effort (1 run per scenario, 3 only on a first-run fail). The orchestrator routes spec fixes through the spec-writer; it does not hand-edit specs.

**Codex is an extension of Claude's quota, not a separate trial.** It is as capable as Claude, so delegate on the shape of the work, not on trust. The split of build work is a loose target of about 60% Codex and 40% Claude, a guide and not a quota; what matters is the cut:
- **Codex takes self-contained pieces with clear acceptance checks**: a module, an adapter, a test suite, a spec whose acceptance is all in the spec.
- **Claude (Sonnet, medium, never Opus) takes context-heavy or judgment-heavy pieces**: integration and the glue between pieces, cross-file refactors, tricky bugs, anything that leans on a long conversation.
- **Codex defaults to `gpt-6.1-terra` at medium effort.** Only gpt-6.x models, never 5.x. Raise the model (`gpt-6.2-sol`) or effort per task when a piece is large or hard. Never ultra.
- **AGY (Gemini Flash, highest thinking) takes only easy, low-risk work** (docs, simple fixes, test scaffolding) and sits outside the split. Never auth, data, migrations or deploys.
- **Cheap first** for read-only or mechanical tasks (searching, reading, formatting): use the cheapest worker that can do it.

**Steer by real usage, not a task tally.** Before delegating a batch of build work, read both quotas and send work to the one with more room:
- **Claude:** the usage card in the app (5-hour window, weekly window), or the `get_usage` session tool. Watch the 5-hour percent: near 100 means pause Claude pieces until it resets.
- **Codex:** `codex` has no one-line usage command. Ask its app server: send `initialize`, an `initialized` notification, then `account/rateLimits/read` to `codex app-server` over stdin, and read `primary` (5-hour) and `secondary` (weekly) `usedPercent` and `resetsAt` (Unix seconds). Also read `spendControlReached`: when it is true the account's spend cap is reached and Codex jobs will fail even if the percentages are low. In the interactive CLI `/status` shows the same numbers.
- **If Codex is capped, queue its pieces until the reset.** Claude absorbs them only if work is blocked, and asks the human first.

**Review and gates.** Claude reviews Codex output before merge. CI (`checks`), the unit tests and the holdout evaluators stay the gate; the worker that built a piece is never the only judge of it.

**Failures.** One retry on a worker. After that, switch worker or ask the human. Never loop.

## Cost rules
- Max 3 build attempts per spec.
- Model assignments are in "Worker roles and delegation" above. Fix-up findings are batched, max 2 rounds, rechecks touch only affected scenarios.
- Worktrees are reused, never accumulated: pool of at most 3.
