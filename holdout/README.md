# Holdout scenarios

Scenarios the builder must never see. Each built branch is judged against them by evaluator subagents that read and run the real code.

- One scenario per file, `holdout/<spec-slug>/<scenario>.md`, copied from `_template.md`. `/factory` runs only the folder named after the spec; `_archive/` and anything starting with `_` is never run. Aim for 6 to 10 scenarios per spec.
- Scenario files are **gitignored on purpose**: builder agents work in git worktrees, which only contain tracked files, so the scenarios are never in their checkout. The `/factory` command reads them from the main checkout.
- Because they are not in git they are not backed up or shared. Back them up yourself, or keep them in a separate private repo cloned beside this one (then point `/factory` at it).
- Write them as observable behavior, not code. See `docs/factory.md` for what makes a good one.
- With zero scenarios the gate passes vacuously.
