"""Reusable worktree pool for the factory. Stdlib only.

acquire <branch>: reuse an idle (unlocked) pool worktree, else create one if the
pool is below its cap. The worktree is locked while in use, reset to a clean
copy of the base branch, and put on <branch>. Prints the worktree path.
release <path>: clean it, detach HEAD, unlock it so the next run can reuse it.

The pool lives inside the repo folder (gitignored): <repo>/<repo-name>-worktrees/wt-N.
Holdout scenarios are gitignored, so they never appear in pool worktrees.
"""
import subprocess
import sys
from pathlib import Path

LOCK_REASON = "factory-busy"
DEFAULT_POOL_MAX = 3


class PoolFull(Exception):
    pass


def git(*args, cwd):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def main_repo(cwd="."):
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd).strip()
    return Path(common).parent


def pool_dir(repo):
    return repo / f"{repo.name}-worktrees"


def pool_worktrees(repo, pool):
    """Return [{'path': Path, 'locked': bool}] for worktrees inside the pool dir."""
    pool = pool.resolve()
    out, cur = [], None
    for line in git("worktree", "list", "--porcelain", cwd=repo).splitlines() + [""]:
        if line.startswith("worktree "):
            cur = {"path": Path(line[9:]).resolve(), "locked": False}
        elif line.startswith("locked") and cur is not None:
            cur["locked"] = True
        elif line == "" and cur is not None:
            if cur["path"].parent == pool:
                out.append(cur)
            cur = None
    return out


def clean(path):
    git("reset", "--hard", cwd=path)
    git("clean", "-fd", cwd=path)


def acquire(repo, branch, base="main", pool_max=DEFAULT_POOL_MAX):
    pool = pool_dir(repo)
    existing = pool_worktrees(repo, pool)
    idle = [w for w in existing if not w["locked"]]
    if idle:
        path = idle[0]["path"]
    elif len(existing) < pool_max:
        pool.mkdir(parents=True, exist_ok=True)
        taken = {w["path"].name for w in existing}
        n = next(i for i in range(1, pool_max + 2) if f"wt-{i}" not in taken)
        path = pool / f"wt-{n}"
        git("worktree", "add", "--detach", str(path), base, cwd=repo)
        path = path.resolve()
    else:
        raise PoolFull(f"all {pool_max} pool worktrees are in use")
    git("worktree", "lock", "--reason", LOCK_REASON, str(path), cwd=repo)
    try:
        clean(path)
        git("checkout", "-B", branch, base, cwd=path)
    except Exception:
        git("worktree", "unlock", str(path), cwd=repo)
        raise
    return path


def release(repo, path):
    clean(path)
    git("checkout", "--detach", cwd=path)
    git("worktree", "unlock", str(path), cwd=repo)


def main(argv):
    ok = (len(argv) in (2, 3) and argv[0] == "acquire") or (len(argv) == 2 and argv[0] == "release")
    if not ok:
        print("usage: worktree.py acquire <branch> [base] | release <path>")
        return 2
    repo = main_repo()
    try:
        if argv[0] == "acquire":
            print(acquire(repo, argv[1], base=argv[2] if len(argv) == 3 else "main"))
        else:
            release(repo, Path(argv[1]).resolve())
    except PoolFull as e:
        print(f"Pool full: {e}")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
