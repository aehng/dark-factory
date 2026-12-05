"""Run a Codex spec writer, builder, or critic in a worktree. Stdlib only.

    python factory/codex_build.py [--role build] <spec> <worktree> [--model MODEL]
        [--effort EFFORT] [--timeout SECONDS]
    python factory/codex_build.py --role spec <output-spec> <worktree> --brief FILE
        [--model MODEL] [--effort EFFORT] [--timeout SECONDS]
    python factory/codex_build.py --role critic <spec> <worktree> --verdict FILE
        [--model MODEL] [--effort EFFORT] [--timeout SECONDS]

Build and spec prompts use danger-full-access because Windows Codex workspace-write
blocks writes and running Python in the worktree. Critique runs read-only; its final
verdict is copied from Codex's report to the requested verdict file. Since the CLI
can still read outside the worktree, check logs with holdout_reads(). Only gpt-6 or
newer models are allowed. Build and critic default to Luna (gpt-6-luna); spec defaults
to Terra 6.1 (gpt-6.1-terra). Prints the report path; the full log is in log.txt.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_MODEL = "gpt-6-luna"
SPEC_DEFAULT_MODEL = "gpt-6.1-terra"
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


def spec_prompt(repo, output_rel, brief_path, worktree):
    text = (repo / ".claude" / "agents" / "spec-writer.md").read_text(encoding="utf-8")
    parts = text.split("---", 2)
    rules = parts[2].strip() if len(parts) == 3 else text.strip()
    return (
        f"{rules}\n\n"
        f"## This run\n"
        f"- Worktree: {worktree}\n"
        f"- Output spec path: {output_rel} (inside the worktree).\n"
        f"- Read the feature brief at: {Path(brief_path).resolve()}\n"
        f"- set Status: draft.\n"
        f"- Run python factory/check_specs.py specs and fix complaints.\n"
        f"- Never read or write holdout/.\n"
        f"- list assumptions and open questions in your final message.\n"
    )


def critic_prompt(repo, spec_rel, worktree, verdict_path):
    text = (repo / "factory" / "critic-prompt.md").read_text(encoding="utf-8")
    parts = text.split("---", 1)
    if len(parts) != 2:
        raise BuildError("critic prompt is missing its --- separator")
    header, rules = parts
    match = re.search(r"^Task line \(verbatim\):\s*\"(.*)\"\s*$", header, re.MULTILINE)
    if not match:
        raise BuildError("critic prompt is missing its task line")
    return (
        f"{match.group(1)}\n\n{rules.strip()}\n\n"
        f"## This run\n"
        f"- Worktree: {worktree}\n"
        f"- Review only this spec: {spec_rel}\n"
        f"- This run is read-only. Print the required verdict and any numbered blockers "
        f"in your final message; the runner will write that message to {verdict_path}.\n"
    )


def write_critic_verdict(report_path, verdict_path):
    """Write the critic's verdict file from its final report; return the exit code.

    The shared critic prompt answers `PASS` (no material concern), a list of concerns,
    or `REVIEW FAILED`. These map to `VERDICT: READY`, `VERDICT: NOT READY` plus the
    concerns as the numbered blockers, and no verdict (exit 2). An explicit
    `VERDICT:` line in the report is also accepted.
    """
    text = Path(report_path).read_text(encoding="utf-8", errors="replace").strip()
    verdicts = re.findall(r"^VERDICT:\s*(.*?)\s*$", text, re.MULTILINE)
    verdict = verdicts[-1] if verdicts else ""
    out = None
    if verdict in ("READY", "NOT READY"):
        out = text + "\n"
    elif not verdict:
        first = text.splitlines()[0].strip().strip("*").strip() if text else ""
        if first == "PASS":
            out = "VERDICT: READY\n"
        elif text and "REVIEW FAILED" not in text:
            out = "VERDICT: NOT READY\n\n" + text + "\n"
    if out is None:
        print("error: critic report has no usable verdict (empty, REVIEW FAILED, or an odd VERDICT line)", file=sys.stderr)
        return 2
    Path(verdict_path).write_text(out, encoding="utf-8")
    return 0


def run_codex(worktree, prompt, model, effort, timeout, sandbox="danger-full-access"):
    codex = shutil.which("codex")
    if not codex:
        raise BuildError("codex CLI not found on PATH")
    out = Path(tempfile.mkdtemp(prefix="codex-build-")) / "report.md"
    cmd = [
        codex, "exec", "-m", model,
        "-c", f'model_reasoning_effort="{effort}"',
        "-c", 'service_tier="default"',
        "-c", 'approval_policy="never"',
        "--sandbox", sandbox,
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


def parse_args(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--role", choices=("build", "spec", "critic"), default="build")
    p.add_argument("spec", help="spec path, or output spec path for --role spec")
    p.add_argument("worktree")
    p.add_argument("--brief", help="feature brief file (required for --role spec)")
    p.add_argument("--verdict", help="verdict output file (required for --role critic)")
    p.add_argument("--model")
    p.add_argument("--effort", default=DEFAULT_EFFORT, choices=ALLOWED_EFFORTS)
    p.add_argument("--timeout", type=int, default=3000)
    args = p.parse_args(argv)
    if args.role == "spec" and not args.brief:
        p.error("--brief is required for --role spec")
    if args.role != "spec" and args.brief:
        p.error("--brief is only valid for --role spec")
    if args.role == "critic" and not args.verdict:
        p.error("--verdict is required for --role critic")
    if args.role != "critic" and args.verdict:
        p.error("--verdict is only valid for --role critic")
    if args.model is None:
        args.model = SPEC_DEFAULT_MODEL if args.role == "spec" else DEFAULT_MODEL
    return args


def main(argv=None):
    args = parse_args(argv)
    try:
        check_model(args.model)
        worktree = Path(args.worktree).resolve()
        spec = Path(args.spec)
        spec_rel = spec.as_posix()
        repo = Path(__file__).resolve().parent.parent
        if args.role != "spec" and not (worktree / spec_rel).is_file():
            raise BuildError(f"spec {spec_rel} is not in the worktree {worktree}")
        if args.role == "build":
            prompt = build_prompt(repo, spec_rel, worktree)
            sandbox = "danger-full-access"
        elif args.role == "spec":
            brief = Path(args.brief)
            if not brief.is_file():
                raise BuildError(f"brief file not found: {brief}")
            prompt = spec_prompt(repo, spec_rel, brief, worktree)
            sandbox = "danger-full-access"
        else:
            prompt = critic_prompt(repo, spec_rel, worktree, args.verdict)
            sandbox = "read-only"
        report = run_codex(worktree, prompt, args.model, args.effort, args.timeout, sandbox=sandbox)
    except BuildError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    leaks = holdout_reads(report.parent / "log.txt") if (report.parent / "log.txt").exists() else []
    if leaks:
        print(f"warning: {len(leaks)} Codex command(s) mention holdout; read them in {report.parent / 'log.txt'} "
              f"and discard the build if any opened it", file=sys.stderr)
    print(report)
    if args.role == "critic":
        try:
            return write_critic_verdict(report, args.verdict)
        except OSError as e:
            print(f"error: critic verdict file: {e}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
