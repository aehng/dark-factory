import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import codex_build


class CodexBuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.worktree = self.root / "worktree"
        self.worktree.mkdir()
        (self.worktree / "specs").mkdir()
        self.spec = self.worktree / "specs" / "example.md"
        self.spec.write_text("# Spec\n", encoding="utf-8")
        self.brief = self.root / "brief.md"
        self.brief.write_text("Describe the feature.\n", encoding="utf-8")
        self.repo = Path(codex_build.__file__).resolve().parent.parent

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_prompt_unchanged_shape(self):
        prompt = codex_build.build_prompt(self.repo, "specs/example.md", self.worktree)
        self.assertIn(str(self.worktree), prompt)
        self.assertIn("Spec to build: specs/example.md", prompt)
        self.assertIn("holdout/ folder in the main checkout is off limits", prompt)

    def test_spec_prompt_contains_rules_and_brief_path(self):
        prompt = codex_build.spec_prompt(self.repo, "specs/new.md", self.brief, self.worktree)
        self.assertIn("You write specs for the software factory", prompt)
        self.assertIn(str(self.brief.resolve()), prompt)
        self.assertIn("set Status: draft", prompt)
        self.assertIn("python factory/check_specs.py specs", prompt)
        self.assertIn("assumptions", prompt)
        self.assertIn("open questions", prompt)

    def test_spec_default_model_is_terra(self):
        with patch.object(codex_build, "run_codex", return_value=self.root / "report.md") as run:
            self.assertEqual(codex_build.main(["--role", "spec", "specs/new.md", str(self.worktree),
                                               "--brief", str(self.brief)]), 0)
        self.assertEqual(run.call_args.args[2], "gpt-6.1-terra")

    def test_critic_uses_read_only_sandbox_and_luna(self):
        def fake_run(cmd, **kwargs):
            output = Path(cmd[cmd.index("--output-last-message") + 1])
            output.write_text("VERDICT: READY\n", encoding="utf-8")

        with patch.object(codex_build.shutil, "which", return_value="codex"), \
                patch.object(codex_build.subprocess, "run", side_effect=fake_run) as run:
            result = codex_build.main(["--role", "critic", "specs/example.md", str(self.worktree),
                                       "--verdict", str(self.root / "verdict.md")])
        cmd = run.call_args.args[0]
        self.assertEqual(result, 0)
        self.assertEqual(cmd[cmd.index("--sandbox") + 1], "read-only")
        self.assertEqual(cmd[cmd.index("-m") + 1], "gpt-6-luna")

    def test_critic_verdict_file_written_and_exit_codes(self):
        cases = (("VERDICT: READY\n", 0), ("VERDICT: NOT READY\n1. blocker\n", 0),
                 ("", 2), ("VERDICT: MAYBE\n", 2), ("REVIEW FAILED\n", 2),
                 ("VERDICT: READY\nVERDICT: ODD\n", 2))
        for message, expected in cases:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as d:
                d = Path(d)
                verdict = d / "verdict.md"
                output = d / "last-message.md"
                output.write_text(message, encoding="utf-8")
                with contextlib.redirect_stderr(io.StringIO()):
                    result = codex_build.write_critic_verdict(output, verdict)
                self.assertEqual(result, expected)
                if expected == 0:
                    self.assertEqual(verdict.read_text(encoding="utf-8"), message)
                else:
                    self.assertFalse(verdict.exists())

    def test_critic_pass_and_concerns_map_to_verdicts(self):
        cases = (("PASS", "VERDICT: READY\n", 0), ("**PASS**\n", "VERDICT: READY\n", 0),
                 ("The spec leaves X open.\nFix: say Y.",
                  "VERDICT: NOT READY\n\nThe spec leaves X open.\nFix: say Y.\n", 0))
        for message, expected_text, expected in cases:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as d:
                d = Path(d)
                verdict = d / "verdict.md"
                output = d / "last-message.md"
                output.write_text(message, encoding="utf-8")
                self.assertEqual(codex_build.write_critic_verdict(output, verdict), expected)
                self.assertEqual(verdict.read_text(encoding="utf-8"), expected_text)

    def test_five_x_models_refused_for_every_role(self):
        for role in ("build", "spec", "critic"):
            with self.subTest(role=role), contextlib.redirect_stderr(io.StringIO()):
                args = ["--role", role, "specs/example.md", str(self.worktree), "--model", "gpt-5.6-luna"]
                if role == "spec":
                    args.extend(["--brief", str(self.brief)])
                if role == "critic":
                    args.extend(["--verdict", str(self.root / "verdict.md")])
                self.assertEqual(codex_build.main(args), 1)

    def test_default_role_is_build(self):
        with patch.object(codex_build, "run_codex", return_value=self.root / "report.md") as run:
            self.assertEqual(codex_build.main(["specs/example.md", str(self.worktree)]), 0)
        self.assertEqual(run.call_args.args[2], codex_build.DEFAULT_MODEL)


if __name__ == "__main__":
    unittest.main()
