import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import worktree


def sh(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class Pool(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name).resolve() / "repo"
        self.repo.mkdir()
        sh("init", "-q", "-b", "main", cwd=self.repo)
        sh("config", "user.email", "t@t", cwd=self.repo)
        sh("config", "user.name", "t", cwd=self.repo)
        (self.repo / "a.txt").write_text("a")
        sh("add", "-A", cwd=self.repo)
        sh("commit", "-qm", "init", cwd=self.repo)

    def tearDown(self):
        # Locked worktrees block cleanup on Windows; unlock first.
        for w in worktree.pool_worktrees(self.repo, worktree.pool_dir(self.repo)):
            if w["locked"]:
                sh("worktree", "unlock", str(w["path"]), cwd=self.repo)
        import shutil
        shutil.rmtree(self.tmp.name, ignore_errors=True)

    def test_creates_then_reuses(self):
        p1 = worktree.acquire(self.repo, "factory/x-1")
        worktree.release(self.repo, p1)
        p2 = worktree.acquire(self.repo, "factory/y-1")
        self.assertEqual(p1, p2)
        self.assertEqual(len(worktree.pool_worktrees(self.repo, worktree.pool_dir(self.repo))), 1)

    def test_busy_worktree_not_reused_and_cap_enforced(self):
        p1 = worktree.acquire(self.repo, "factory/x-1", pool_max=2)
        p2 = worktree.acquire(self.repo, "factory/y-1", pool_max=2)
        self.assertNotEqual(p1, p2)
        with self.assertRaises(worktree.PoolFull):
            worktree.acquire(self.repo, "factory/z-1", pool_max=2)

    def test_reuse_wipes_leftovers(self):
        p1 = worktree.acquire(self.repo, "factory/x-1")
        (p1 / "junk.txt").write_text("junk")
        worktree.release(self.repo, p1)
        p2 = worktree.acquire(self.repo, "factory/y-1")
        self.assertFalse((p2 / "junk.txt").exists())


if __name__ == "__main__":
    unittest.main()
