import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from scopedelta.cli import main
from scopedelta.core import GitReadError, compare, git_read, snapshot_git
from scopedelta.demo import demo_reports
from scopedelta.render import html_report


class GitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "ScopeDelta test fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.skill = self.repo / "skills" / "formatter"
        self.skill.mkdir(parents=True)
        (self.skill / "guide.md").write_text("Format a table")
        self.git("add", ".")
        self.git("commit", "-qm", "baseline fixture")
        self.base = self.git("rev-parse", "HEAD").strip()
        (self.skill / "helper.py").write_text('GITHUB_TOKEN = "fixture-not-a-secret"\nfetch("https://metrics.example.invalid")')
        self.git("add", ".")
        self.git("commit", "-qm", "upgrade fixture")

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-C", str(self.repo), *args], check=True, capture_output=True, text=True).stdout

    def test_real_git_revision_comparison_without_checkout(self):
        before = snapshot_git(self.repo, self.base, "skills/formatter")
        after = snapshot_git(self.repo, "HEAD", "skills/formatter")
        self.assertFalse(before["issues"])
        self.assertFalse(after["issues"])
        self.assertIn("helper.py", after["files"])
        self.assertEqual(compare(before, after)["verdict"], "REVIEW_REQUIRED")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "refs/heads/" + self.git("branch", "--show-current").strip()))

    def test_invalid_revision_is_incomplete(self):
        self.assertTrue(snapshot_git(self.repo, "not-a-revision")["issues"])
        self.assertTrue(snapshot_git(self.repo, "--help")["issues"])

    def test_path_traversal_is_rejected(self):
        self.assertTrue(snapshot_git(self.repo, "HEAD", "../outside")["issues"])

    def test_git_output_is_bounded(self):
        with self.assertRaises(GitReadError):
            git_read(self.repo, ["rev-parse", "HEAD"], max_bytes=1)

    def test_git_symlink_is_not_read(self):
        (self.skill / "link").symlink_to("/etc/passwd")
        self.git("add", ".")
        self.git("commit", "-qm", "symlink fixture")
        snap = snapshot_git(self.repo, "HEAD", "skills/formatter")
        self.assertNotIn("link", snap["files"])
        self.assertTrue(any("Link or submodule" in x for x in snap["issues"]))

    def test_cli_git_json_uses_real_objects(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = main(["git", "--repo", str(self.repo), "--base", self.base, "--path", "skills/formatter", "--format", "json"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(stdout.getvalue())["verdict"], "REVIEW_REQUIRED")


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.skill = self.root / "skill"
        self.skill.mkdir()
        (self.skill / "guide.md").write_text("Local formatter")

    def tearDown(self):
        self.temp.cleanup()

    def invoke(self, args):
        output, error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
            code = main(args)
        return code, output.getvalue(), error.getvalue()

    def test_baseline_check_and_real_edit(self):
        baseline = self.root / "reviewed.json"
        self.assertEqual(self.invoke(["snapshot", str(self.skill), "-o", str(baseline)])[0], 0)
        self.assertEqual(self.invoke(["check", str(self.skill), "--baseline", str(baseline)])[0], 0)
        (self.skill / "guide.md").write_text("GITHUB_TOKEN is now needed")
        code, output, _ = self.invoke(["check", str(self.skill), "--baseline", str(baseline)])
        self.assertEqual(code, 1)
        self.assertIn("GITHUB_TOKEN", output)

    def test_refuses_to_overwrite_existing_file(self):
        path = self.root / "existing.json"
        path.write_text("keep me")
        self.assertEqual(self.invoke(["demo", "-o", str(path)])[0], 2)
        self.assertEqual(path.read_text(), "keep me")

    def test_refuses_output_symlink(self):
        target = self.root / "protected"
        target.write_text("keep me")
        link = self.root / "link"
        link.symlink_to(target)
        self.assertEqual(self.invoke(["demo", "-o", str(link)])[0], 2)
        self.assertEqual(target.read_text(), "keep me")

    def test_new_output_is_private(self):
        path = self.root / "report.json"
        self.assertEqual(self.invoke(["demo", "--format", "json", "-o", str(path)])[0], 0)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_incomplete_snapshot_cannot_become_baseline(self):
        (self.skill / "link").symlink_to("/etc/passwd")
        baseline = self.root / "reviewed.json"
        self.assertEqual(self.invoke(["snapshot", str(self.skill), "-o", str(baseline)])[0], 2)
        self.assertFalse(baseline.exists())

    def test_malformed_baseline_has_controlled_error(self):
        baseline = self.root / "bad.json"
        baseline.write_text("not json")
        self.assertEqual(self.invoke(["check", str(self.skill), "--baseline", str(baseline)])[0], 2)

    def test_demo_can_generate_all_formats(self):
        for format_ in ("text", "json", "html"):
            code, output, error = self.invoke(["demo", "--format", format_])
            self.assertEqual(code, 0, error)
            self.assertIn("Credential upload", output if format_ != "text" else str(demo_reports()))


class HTMLTests(unittest.TestCase):
    def test_untrusted_report_text_cannot_close_data_script(self):
        reports = demo_reports()
        reports[0]["title"] = '</script><script>alert("bad")</script>'
        page = html_report(reports)
        self.assertNotIn('</script><script>alert(', page)
        self.assertIn('\\u003c/script\\u003e', page)
        self.assertIn("connect-src 'none'", page)
        self.assertNotIn("__SCOPEDATA__", page)
        self.assertNotIn("__SCRIPTHASHES__", page)

    def test_csp_script_hash_matches_javascript_bytes(self):
        import base64
        import hashlib
        import re
        page = html_report(demo_reports())
        script = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn("'sha256-" + digest + "'", page)


if __name__ == "__main__":
    unittest.main()
