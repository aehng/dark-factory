"""Run one spec through the Codex CLI as the builder, inside a pooled worktree. Stdlib only.

    python factory/codex_build.py <spec> <worktree> [--model MODEL] [--effort EFFORT] [--timeout SECONDS]

The prompt is the factory-builder rules (.claude/agents/factory-builder.md) plus this
spec. Codex builds, tests and commits to the worktree branch, like the Claude builder.
Sandbox: on Windows, Codex's workspace-write sandbox denies writes and denies running
python.exe even in the worktree (tested 2026-12-02), so this runs danger-full-access,
the same mode as the user's own Codex config (user approved 2026-12-02). Nothing
technically stops it reading the main checkout, so after each run check its log with
holdout_reads(). Never uses a 5.x model. Default model is Luna (gpt-6-luna), always
available, effort high up to ultra/max; Terra 6.1 (gpt-6.1-terra) for in-depth work.
Prints the path of the file holding Codex's
final report; the full Codex log goes to <report dir>/log.txt.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_MODEL = "gpt-6-luna"
DEFAULT_EFFORT = "high"
ALLOWED_EFFORTS = ("low", "medium", "high", "xhigh", "ultra", "max")


class BuildError(Exception):
    pass


def check_model(model):
    """Only gpt-6.x or newer models are allowed; never a 5.x model."""
    m = re.match(r"^gpt-(\d+)(?:\.(\d+))?-", model)
    if not m or int(m.group(1)) < 6:
        raise BuildError(f"model {model!r} is not allowed: use gpt-6 or newer")


def builder_rules(repo):
    text = (repo / ".claude" / "agents" / "factory-builder.md").read_text(encoding="utf-8")
    parts = text.split("---", 2)
    return parts[2].strip() if len(parts) == 3 else text.strip()


def build_prompt(repo, spec_rel, worktree):
    rules = builder_rules(repo)
    return (
        f"{rules}\n\n"
        f"## This run\n"
        f"- Worktree (your only working directory): {worktree}\n"
        f"- Spec to build: {spec_rel} (inside the worktree). Build exactly it.\n"
        f"- Where the spec has Open questions, use each question's recommended default and list the defaults you used in your report.\n"
        f"- Commit to the current branch when done. Never git push, git checkout another branch, merge or open PRs.\n"
        f"- Python: use {sys.executable} (full path) in place of `python`.\n"
        f"- The holdout/ folder in the main checkout is off limits: never open, list or search it, and do not leave temporary folders in the worktree.\n"
        f"- The spec may have Status: draft; that is expected for this run.\n"
        f"- Run Python with PYTHONPATH=src from the worktree. Use python -m unittest discover -s tests for the test suite.\n"
        f"- Your final message is the report described above, with one line per acceptance criterion: the command you ran and what you saw, or 'NOT RUN: reason'.\n"
    )


def run_codex(worktree, prompt, model, effort, timeout):
    codex = shutil.which("codex")
    if not codex:
        raise BuildError("codex CLI not found on PATH")
    out = Path(tempfile.mkdtemp(prefix="codex-build-")) / "report.md"
    cmd = [
        codex, "exec", "-m", model,
        "-c", f'model_reasoning_effort="{effort}"',
        "-c", 'service_tier="default"',
        "-c", 'approval_policy="never"',
        "--sandbox", "danger-full-access",
        "--skip-git-repo-check",
        "-C", str(worktree),
        "--output-last-message", str(out),
        "-",
    ]
    try:
        with open(out.parent / "log.txt", "w", encoding="utf-8") as log:
            subprocess.run(cmd, input=prompt, text=True, encoding="utf-8", timeout=timeout,
                           stdout=log, stderr=subprocess.STDOUT, check=False)
    except subprocess.TimeoutExpired:
        raise BuildError(f"codex did not finish within {timeout}s")
    return out


def holdout_reads(log_path):
    """Commands Codex ran that mention the holdout folder (empty list is good).

    Only the command blocks are checked (the line `exec` up to the line that reports
    how it ended), not the text it printed, so reading AGENTS.md, which names holdout/,
    is not a false alarm.
    """
    lines = Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines()
    hits, block, inside = [], [], False
    for line in lines:
        if line.strip() == "exec":
            inside, block = True, []
            continue
        if inside and re.match(r"^\s*(succeeded|exited|failed|timed out)\b", line):
            text = chr(10).join(block)
            if re.search(r"holdout", text, re.IGNORECASE):
                hits.append(text.splitlines()[0][:200])
            inside = False
            continue
        if inside:
            block.append(line)
    return hits


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("spec")
    p.add_argument("worktree")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--effort", default=DEFAULT_EFFORT, choices=ALLOWED_EFFORTS)
    p.add_argument("--timeout", type=int, default=3000)
    args = p.parse_args(argv)
    try:
        check_model(args.model)
        worktree = Path(args.worktree).resolve()
        spec = Path(args.spec)
        spec_rel = spec.as_posix()
        if not (worktree / spec_rel).is_file():
            raise BuildError(f"spec {spec_rel} is not in the worktree {worktree}")
        repo = Path(__file__).resolve().parent.parent
        report = run_codex(worktree, build_prompt(repo, spec_rel, worktree), args.model, args.effort, args.timeout)
    except BuildError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    leaks = holdout_reads(report.parent / "log.txt") if (report.parent / "log.txt").exists() else []
    if leaks:
        print(f"warning: {len(leaks)} Codex command(s) mention holdout; read them in {report.parent / 'log.txt'} "
              f"and discard the build if any opened it", file=sys.stderr)
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
