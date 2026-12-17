# AGENTS.md

A "dark factory" workflow template: specs go in, tested and merged code comes out, quality gated by hidden holdout scenarios. This file is for agents (and humans) working in a repo that uses it. Replace this paragraph with one describing your product, and point to its `README.md`.

## How work flows (Claude orchestrates, Codex does most of the building, no API key)
0. **Research first, unless the human has already written a clear spec.** For any new feature: research the options, present them with pros and cons, and wait for the human to choose. Only then does the `spec-writer` draft the spec. Never bake an unchosen approach into a spec.
1. The `spec-writer` drafts a spec in `specs/` from a description (Terra 6.1 via Codex; Sonnet only as the fallback when Codex is capped). A human reviews it and sets `Status: ready`.
2. `/factory specs/<slug>.md` runs the orchestrator (`.claude/commands/factory.md`).
3. A builder implements the spec in a pooled worktree (`factory/worktree.py` reuses idle ones, max 3), with tests and its own end-to-end run-through. Codex (Luna by default, via `factory/codex_build.py`) builds most specs; the Claude `factory-builder` subagent (Haiku) takes the context-heavy remainder.
4. `holdout-evaluator` runs (Luna by default; Haiku at high effort in-session) read and run the real built code against `holdout/` scenarios: 1 run each, escalated to 3 (2 of 3) only when the first run fails. `python factory/gate.py` applies the rule, 90% of scenarios.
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

**Claude models.** Claude sessions do orchestration and a little of the coding, about 30% of the work; Codex sessions do most of the coding, about 70%. Nothing runs on Opus: it burns the Claude quota too fast. The default is Sonnet at medium effort, for the orchestrating session and for any subagent that is not named below. Specs: Terra 6.1 (`gpt-6.1-terra`) drafts every spec, through `python factory/codex_build.py --role spec`; the Claude `spec-writer` (Sonnet) is the fallback only when Codex is capped. Spec critic: Luna (`gpt-6-luna`) is the critic, always available, thinking level high up to ultra or max as the review needs. One shared prompt for every critic, kept in `factory/critic-prompt.md` (the owner's own critic instructions from a Codex agent config such as `~/.codex/agents/luna-low-critic.toml`, copied unchanged, plus the task line "Judge `specs/<slug>.md` for whether a builder could implement it exactly with checkable acceptance, stdlib only, safe unattended. Block only on real defects. Write `VERDICT: READY` or `VERDICT: NOT READY` plus numbered blockers to a verdict file."). Run it as `python factory/codex_build.py --role critic <spec> --verdict <file>` (Luna, read-only sandbox, effort high by default; raise it to ultra/max when the spec is hard). Haiku at high effort is the in-session critic option and gets that file's text at the top of its prompt. `PASS` reads as `VERDICT: READY`, listed concerns are the numbered blockers, `REVIEW FAILED` is not ready. Critics read and never edit. The loop with the spec-writer runs until READY. Testing and evaluation: Luna by default (Terra 6.1 when a test or scenario needs deeper thinking); Haiku at high effort for in-session evaluator runs (1 run per scenario, 3 only on a first-run fail). The orchestrator routes spec fixes through the spec drafting worker (Terra 6.1 via `--role spec`, or the `spec-writer` fallback); it does not hand-edit specs.

**Codex is an extension of Claude's quota, not a separate trial.** It is as capable as Claude, so delegate on the shape of the work, not on trust. The split of work is a loose target of about 70% Codex and 30% Claude, a guide and not a quota, and a starting experiment to be tuned as we learn (every kind of work should be available to Codex; the aim is a balanced split, not Codex-only); what matters is the cut:
- **Codex takes most of the coding**: self-contained pieces with clear acceptance checks (a module, an adapter, a test suite, a spec whose acceptance is all in the spec), and the bulk of spec builds.
- **Claude (Sonnet, medium, never Opus) takes orchestration and a little of the coding**: running the pipeline, integration and the glue between pieces, cross-file refactors, tricky bugs, anything that leans on a long conversation.
- **Luna (`gpt-6-luna`) is always available** and is the Codex default: thinking level high up to ultra or max, whatever the task wants. Luna is also the critic and the default for testing. **Terra 6.1 (`gpt-6.1-terra`)** is for in-depth thinking: writing specs, deep analysis, and testing when needed. Only gpt-6.x models, never 5.x. Raise the model (`gpt-6.2-sol`) or effort per task when a piece is large or hard.
- **AGY (Gemini Flash, highest thinking) is optional, as provided in plans**, for boilerplate and other easy, low-risk work (docs, simple fixes, test scaffolding); it sits outside the split. Never auth, data, migrations or deploys.
- **Cheap first** for read-only or mechanical tasks (searching, reading, formatting): use the cheapest worker that can do it.

**Steer by real usage, not a task tally.** Before delegating a batch of build work, read both quotas and send work to the one with more room:
- **Claude:** the usage card in the app (5-hour window, weekly window), or the `get_usage` session tool. Watch the 5-hour percent: near 100 means pause Claude pieces until it resets.
- **Codex:** `codex` has no one-line usage command. Ask its app server: send `initialize`, an `initialized` notification, then `account/rateLimits/read` to `codex app-server` over stdin, and read `primary` (5-hour) and `secondary` (weekly) `usedPercent` and `resetsAt` (Unix seconds). Also read `spendControlReached`: when it is true the account's spend cap is reached and Codex jobs will fail even if the percentages are low. In the interactive CLI `/status` shows the same numbers.
- **If Codex is capped, queue its pieces until the reset.** Claude absorbs them only if work is blocked, and asks the human first.

**Review and gates.** Claude reviews Codex output before merge. CI (`checks`), the unit tests and the holdout evaluators stay the gate; the worker that built a piece is never the only judge of it.

**Failures.** One retry on a worker. After that, switch worker or ask the human. Never loop.

**When a full spec is skipped.** Still delegate build work to Codex whenever possible, to maximize Codex usage: default to Terra 6.1 (`gpt-6.1-terra`) at medium effort for builds, and Luna (`gpt-6-luna`) at high effort for critics and checks. Claude (Sonnet, medium, never Opus) handles only judgment, integration and review.

## Quota strategy and routing rules (for the orchestrator)
The point of the split: consume Codex quota first and conserve Claude quota for orchestration. The target balance is that Codex runs out just before Claude does, so neither meter is wasted at reset. Claude holds the durable context (repo state, the plan, the conversation with the human) and never outsources the accept/reject decision; workers return conclusions and evidence, not file dumps, so the orchestrator's context stays clean.

**Routing table.** Classify each piece by how much judgment it needs, then route to the first capable worker in its chain, preferring Codex quota over Claude quota whenever both can do it:

| Task type | First choice | Fallback |
|---|---|---|
| Orchestration, planning, accept/reject, merge calls | Claude (Sonnet, medium) | none: pause and report, never delegate judgment |
| Spec writing (all specs, fix-up specs included) | Terra 6.1 (`gpt-6.1-terra`) via `--role spec` | `spec-writer` (Sonnet) when Codex is capped |
| Spec critique | Luna (`gpt-6-luna`, high to ultra/max) | Haiku critic (high effort) in-session |
| Implementation, spec builds | Codex Luna (high to ultra/max) | Terra 6.1 or `gpt-6.2-sol` for large or hard pieces; Claude `factory-builder` (Haiku) only for context-heavy pieces, or when Codex is capped and work is blocked (ask the human first) |
| Testing and holdout evaluation | Luna | Terra 6.1 when a test needs deeper thinking; Haiku (high) in-session |
| Integration, glue, cross-file refactors, tricky bugs | Claude (Sonnet, medium) | Luna at ultra/max with a tight brief |
| Boilerplate, docs, simple fixes, test scaffolding | AGY (optional, as provided in plans) | Luna |
| Read-only or mechanical (search, read, format) | cheapest capable worker (AGY or Haiku) | never spend the orchestrator's own context on file dumps |

**When Claude may code directly.** Only three cases: (1) glue or integration between delegated pieces; (2) a fix smaller than the cost of writing a brief for it; (3) judgment-heavy debugging that leans on the conversation context. Everything else with a spec or clear acceptance criteria goes to Codex first.

**Escalation.** A quota or spend-cap response is not a failure: move to the next worker in the chain with the same brief. A transient error gets one bounded retry. A quality failure gets one retry on the same worker, then a step up (higher effort, then a stronger model, then Claude), then the human. Never loop.

**Delegation briefs.** A worker sees only its brief, not the conversation, so every brief stands alone and carries: the goal; the exact deliverable; checkable acceptance criteria; the files or paths it needs (paths, not pasted dumps); constraints (worktree path, branch, never read `holdout/`, stdlib only where the spec says so); and the report format (what changed, test output, evidence per acceptance criterion). No brief, no delegation.

**Parallel work.** Independent pieces run in parallel, one pooled worktree each (pool of at most 3). Landings are serial: one piece at a time, each gated by the full test suite and the holdout gate before the next lands. Codex workers run through `codex exec` (`factory/codex_build.py`), and each run keeps its log for review.

**Steering by quota.** Read both quotas before a batch (see "Steer by real usage" above) and keep sending Codex-shaped work to Codex until its window is the tighter one. If Codex is capped, queue its pieces until the reset; Claude absorbs them only if work is blocked, and asks the human first. Report the models and effort that ran with every completion, so routing thresholds can be tuned over time.

## Cost rules
- Max 3 build attempts per spec.
- Model assignments are in "Worker roles and delegation" above. Fix-up findings are batched, max 2 rounds, rechecks touch only affected scenarios.
- Worktrees are reused, never accumulated: pool of at most 3.
