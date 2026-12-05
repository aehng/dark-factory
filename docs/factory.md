# Factory operations

Claude Code orchestrates; Codex sessions do most of the coding (about 70/30). No API key, no GitHub Actions agent jobs.

## Pipeline, start to finish
1. **Research options first.** For any new feature, research the options and present them with pros and cons. The human picks. Skipped only when the human supplies a clear spec.
2. **Spec.** The `spec-writer` (Terra 6.1 for in-depth specs, Sonnet otherwise) drafts `specs/<slug>.md` from the chosen approach. The human, or the orchestrator when the human has delegated, sets `Status: ready`.
3. **Build.** `/factory` gives a builder a pooled worktree: Codex (Luna, via `factory/codex_build.py`) by default, the Claude `factory-builder` (Haiku) for context-heavy pieces. It builds with tests and runs the result itself.
4. **Verify.** The orchestrator re-runs the tests. Evaluators (Luna by default; Haiku, high, in-session) read and run the built code against each hidden holdout scenario: 1 run, escalated to 3 only when it fails. `factory/gate.py` applies 2 of 3 on escalated scenarios and 90% of scenarios.
5. **Collect findings.** Real defects the evaluators report beyond the verdicts (crashes, leaks, partial files, spec contradictions) are gathered.
6. **Fix and recheck.** Findings become one fix-up spec, built on the same branch, then rechecked: the affected scenarios plus new scenarios written for each fix. Max 2 rounds. Only crashes, data loss, key leaks and wrong results qualify; cosmetic notes go in the PR body. It is never offered to the human as optional, but after round 2 remaining defects go to the human.
7. **Ship.** PR, CI (`checks`), then auto-merge when green. The spec is marked `built`.

## Pieces
| Piece | File |
|---|---|
| Orchestrator (auto-merges when all gates pass) | `.claude/commands/factory.md` (`/factory`) |
| Spec writer (Terra 6.1 / Sonnet) | `.claude/agents/spec-writer.md` |
| Builder (Codex/Luna default; Claude Haiku for context-heavy) | `factory/codex_build.py`, `.claude/agents/factory-builder.md` |
| Evaluator (Luna / Haiku, high effort; reads and runs the real code) | `.claude/agents/holdout-evaluator.md` |
| Worktree pool (reuse idle, max 3) | `factory/worktree.py` |
| Gate arithmetic | `factory/gate.py` |
| Spec validator + CI | `factory/check_specs.py`, `.github/workflows/ci.yml` |

## What the holdout set needs
A scenario is a behavior the finished product must show, written so a reader who has only the diff and the spec can say pass or fail. Each has Setup, Action, Expected (`holdout/_template.md`).

Good scenarios:
- Are about the user-visible outcome, not implementation.
- Include edge cases the spec author is tempted to skip: bad input, missing data, steps done out of order.
- Cover things the spec does not spell out, otherwise the builder just passes by reading the spec.
- Number roughly 5 to 15 per spec at the start. Fewer than 10 makes the 90% rule brittle (one miss on 9 scenarios fails the gate).
- Are derivable from the spec. A scenario stricter than the spec can never be passed by a builder who follows it.

They need domain truth from real work, so a human writes them, not the builder and not the evaluator.

## Honest limits
- Evaluators run the code, which catches much more than reading a diff, but they are still LLMs: they can misjudge, and parallel runs share one worktree (they are told to be read-only).
- If builder and evaluator are the same model, the same model judges its own kind of work. Merges are automatic, so the safety net is after the fact: spot-check merged PRs (aim for the first 50) and raise the builder or evaluator model if you find misses.
- Auto-merge means a bad merge lands on `main`. Revert with `git revert`; branch protection should require the `checks` CI job.
- Holdout files are local only (gitignored). The builder is told not to read them and its worktree does not contain them, but nothing technically blocks it from reading the main checkout path. A hook that denies reads of `holdout/` for the builder is the enforcement upgrade.
- Subagent token usage is not logged. Check usage in the app.
- At most 20 subagents run at once.

## Worktree pool location
Pool worktrees live inside the repo folder at `<repo-name>-worktrees/wt-N` (gitignored). If you move one by hand, run `git worktree repair <new-path>` afterwards, and stop any agent working in it first. Release a worktree after each run; if it is still on the branch, reuse it directly instead of acquiring.

## Lessons from real runs
- A Haiku builder with a narrow spec and revert-checked tests built whole specs in minutes with passing tests and a real run-through.
- With only 10 scenarios, 2 misses blocks a merge (80% < 90%). Write 10 or more, or accept that one miss is fatal.
- One attempt can cost on the order of 30 evaluator runs if you run 3 per scenario up front; running 1 and escalating only failures is much cheaper. A blind retry costs the same again, so retry only when the fix is clear.
- Some failures are the scenario being stricter than the spec ("imports no networking"). Write scenarios against what the spec says.
- Evaluators sometimes forget the final `VERDICT:` line; the evaluator prompt requires it as the last line, and a missing line counts as a fail.
- A spec can be wrong about an external API. Any spec statement about an external service's response shape must be checked against its docs before the spec is marked ready, and builders must flag doubts in their report. Stubbed tests only prove the code matches your assumptions, not the real API.
- Evaluators find real issues beyond the verdicts, and fixing them in-pipeline works: two rounds took one project from 6 to 0 real defects. Cosmetic notes are recorded but do not start another round.
- Spec sections over about 25 acceptance bullets still work but give evaluators a lot to cover.

## Codex builder and critic
- **Builder:** `python factory/codex_build.py <spec> <worktree> [--model gpt-6-luna] [--effort high]` builds one spec with the Codex CLI in a pooled worktree, using the factory-builder rules as its prompt. Luna is always available, effort high up to ultra/max; Terra 6.1 (`gpt-6.1-terra`) for in-depth work. Only gpt-6 or newer models are allowed. On Windows the helper runs `danger-full-access` because Codex's workspace-write sandbox cannot write or run python there; keep it inside pooled worktrees and check its log with `holdout_reads()` for any mention of `holdout/`.
- **Critic:** Luna is the critic. One shared prompt in `factory/critic-prompt.md` for the Codex critic (`codex exec -m gpt-6-luna -c model_reasoning_effort=high --sandbox read-only`, up to ultra/max as needed) and the Haiku `spec-critic` subagent. Luna is also the default for testing; Terra 6.1 when a test needs deeper thinking.
- **Split and usage:** see AGENTS.md "Worker roles and delegation" and "Quota strategy and routing rules". The strategy: burn Codex quota first, conserve Claude for orchestration, target Codex running out just before Claude does. Read Codex usage by sending `initialize`, `initialized` and `account/rateLimits/read` to `codex app-server` over stdin.
