# Dark factory design

## Intent
Set a repo up as a software factory so that specs go in and tested, merged code comes out with minimal human effort. Cheap to run is a hard requirement.

## Approaches considered
1. Spec-driven development (Spec Kit, Kiro, BMAD): the spec is the source of truth. The foundation for the others.
2. Human-gated agentic factory: agents build and test, humans approve specs and merges.
3. Dark factory: specs in, merged code out, quality gated by holdout scenarios judged by a separate LLM evaluator.
4. DORA / trunk-based CI/CD baseline: CI, tests, small PRs, trunk-based.

Chosen: 3, building on 1 and 4. Claude orchestrates; Codex (Luna by default) does most of the building, with Claude builders and evaluators on small, cheap models (Haiku) for the rest, to keep cost low.

## Goals
- Specs in `specs/`, plain English, versioned.
- Holdout scenarios the builder never sees, judged by a separate evaluator that reads and runs the real code.
- CI on every PR; merge only when the holdout gate passes.
- Cost control: attempt caps and escalation only on failure.

## Anti-goals (failure even if it technically works)
- A factory that approves broken code because the evaluator is weak.
- Spend that exceeds what a small team can afford.

## Known risk
The main documented risk of a dark factory is evaluator accuracy: LLM judgments are probabilistic and could approve broken code. A smaller, cheaper evaluator raises that risk. Whether a given model is accurate enough is an empirical question to test, not assume.

## Defaults
- Each scenario runs once; a failed run is escalated to 3 runs and needs 2 passes.
- 90% of scenarios must pass before a PR can advance.
- On failure the builder gets a one-line message, never scenario text.
- Attempts capped at 3 per spec.
- Human audit of the first 50 auto-merged PRs.
- `AGENTS.md` with progressive-disclosure docs.

## Hosting
No API key. The factory runs from Claude Code (`/factory` orchestrates; Codex sessions build); GitHub Actions only runs spec validation and tests.
