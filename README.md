# dark-factory

A small, cheap "dark factory" for building software: Claude orchestrates and Codex does most of the building (about 70/30). You write (or approve) a plain-English spec, and the factory builds it, tests it, judges it against hidden scenarios, and merges it when every gate passes. No API key and no CI agent jobs; it runs from Claude Code, with Codex sessions doing most of the coding.

This repo is only the scaffolding. Copy it into a new project (or merge it into an existing one) and replace the product paragraph in `AGENTS.md`.

## What is in it
| Path | What it is |
|---|---|
| `AGENTS.md` / `CLAUDE.md` | The rules every agent follows (workflow, orchestrator, builder, cost rules) |
| `.claude/commands/factory.md` | `/factory specs/<slug>.md`: the orchestrator that runs the whole pipeline |
| `.claude/agents/spec-writer.md` | Terra 6.1 / Sonnet: turns a description into a checkable spec |
| `.claude/agents/factory-builder.md` | Claude builder (Haiku) for context-heavy pieces; most builds run on Codex (Luna) |
| `factory/codex_build.py` | Codex builder (Luna default, high to ultra/max): builds one spec in a pooled worktree |
| `.claude/agents/holdout-evaluator.md` | Luna / Haiku (high effort): runs the built code against one hidden scenario, returns PASS/FAIL |
| `factory/worktree.py` | Pool of reusable git worktrees (max 3), so runs do not pile up checkouts |
| `factory/gate.py` | The gate arithmetic: 2 of 3 on escalated scenarios, 90% of scenarios overall |
| `factory/check_specs.py` | Spec validator (required sections, valid status), also run in CI |
| `specs/` | One plain-English spec per unit of work (`_template.md`) |
| `holdout/` | Hidden scenarios, gitignored on purpose so builders never see them (`_template.md`) |
| `docs/factory.md` | Operations guide, limits, and lessons from real runs |
| `docs/design.md` | Why it is built this way |
| `.github/workflows/ci.yml` | CI: validate specs, run the factory and product tests |

## Using it
1. Put your project in the repo and describe it in `AGENTS.md`.
2. Ask for a feature. The spec-writer drafts `specs/<slug>.md`; you read it and set `Status: ready`.
3. Write 6 to 10 holdout scenarios in `holdout/<slug>/` (copy `holdout/_template.md`).
4. Run `/factory specs/<slug>.md` in Claude Code. If everything passes it opens a PR, waits for CI, and squash-merges.
5. In GitHub, require the `checks` job on `main`.

Requirements: Claude Code, git, the GitHub CLI (`gh`), and Python 3.11+ (the scripts use only the standard library).

Run the scaffolding's own tests with `python -m unittest discover -s factory/tests`.
