"""Validate files in specs/. Stdlib only. Exit 1 on any problem."""
import re
import sys
from pathlib import Path

REQUIRED = ["Intent", "Behavior", "Acceptance", "Out of scope"]
STATUSES = {"draft", "ready", "built"}


def check_spec(text):
    errors = []
    if not re.match(r"# Spec: \S", text):
        errors.append("first line must be '# Spec: <title>'")
    m = re.search(r"^Status: (\S+)\s*$", text, re.M)
    if not m:
        errors.append("missing 'Status:' line")
    elif m.group(1) not in STATUSES:
        errors.append(f"invalid status '{m.group(1)}' (use one of {sorted(STATUSES)})")
    for heading in REQUIRED:
        pattern = rf"^## {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)"
        sec = re.search(pattern, text, re.M | re.S)
        if not sec:
            errors.append(f"missing section '## {heading}'")
        elif not sec.group(1).strip():
            errors.append(f"section '## {heading}' is empty")
    return errors


def spec_files(root):
    for p in sorted(Path(root).glob("*.md")):
        if p.name != "README.md" and not p.name.startswith("_"):
            yield p


def main(root="specs"):
    failed = False
    for p in spec_files(root):
        for e in check_spec(p.read_text(encoding="utf-8")):
            print(f"{p}: {e}")
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
