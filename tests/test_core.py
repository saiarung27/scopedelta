import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scopedelta.core import compare, finish, load_snapshot, snapshot_directory, snapshot_digest
from scopedelta.demo import make_snapshot
from scopedelta.render import text_report


class ComparisonTests(unittest.TestCase):
    def compare_files(self, before, after):
        return compare(make_snapshot(before, "before"), make_snapshot(after, "after"))

    def test_identical_bytes_and_modes_are_unchanged(self):
        report = self.compare_files({"guide.md": "same"}, {"guide.md": "same"})
        self.assertEqual(report["verdict"], "UNCHANGED")

    def test_plain_edit_still_requires_review(self):
        report = self.compare_files({"guide.md": "old"}, {"guide.md": "new"})
        self.assertEqual(report["verdict"], "REVIEW_REQUIRED")
        self.assertEqual(report["added_signals"], [])

    def test_new_credential_and_host_are_located(self):
        report = self.compare_files({"main.py": "pass"}, {"main.py": 'GITHUB_TOKEN = read()\npost("https://new.example/a")'})
        values = {(x["value"], x["line"]) for x in report["added_signals"]}
        self.assertEqual(values, {("GITHUB_TOKEN", 1), ("new.example", 2)})

    def test_url_control_cannot_reset_cli_terminal(self):
        report = self.compare_files({"a.md": "plain"}, {"a.md": "https://bad\x1bc.example"})
        output = text_report(report)
        self.assertNotIn("\x1b", output)
        self.assertIn("URL requires manual review", output)

    def test_reordering_lines_does_not_add_indicators(self):
        report = self.compare_files({"a.md": "https://example.com"}, {"a.md": "\n\nhttps://example.com"})
        self.assertFalse(report["added_signals"])

    def test_removed_credential_is_shown(self):
        report = self.compare_files({"a.md": "GITHUB_TOKEN"}, {"a.md": "No credentials"})
        self.assertEqual(report["removed_signals"][0]["kind"], "credential_reference")

    def test_new_code_without_matched_patterns_is_not_silent(self):
        report = self.compare_files({"a.md": "Text"}, {"a.md": "Text", "helper.py": "pass"})
        self.assertEqual(report["added_signals"][0]["kind"], "new_code_file")

    def test_binary_change_is_called_out(self):
        report = self.compare_files({"data": b"\x00a"}, {"data": b"\x00b"})
        self.assertEqual(report["added_signals"][0]["kind"], "opaque_artifact")

    def test_mode_only_change_requires_review(self):
        before = make_snapshot({"script": "echo hello"}, "before")
        after = copy.deepcopy(before)
        after["files"]["script"]["mode"] = "100755"
        finish(after)
        report = compare(before, after)
        self.assertEqual(report["verdict"], "REVIEW_REQUIRED")
        self.assertEqual(report["added_signals"][0]["kind"], "executable_file")

    def test_coverage_failure_never_becomes_unchanged(self):
        before = make_snapshot({"a": "same"}, "before")
        after = copy.deepcopy(before)
        after["issues"] = ["Unreadable file"]
        self.assertEqual(compare(before, after)["verdict"], "INCOMPLETE")

    def test_excluded_material_prevents_exhaustive_verdict(self):
        before = make_snapshot({"a": "same"}, "before")
        before["excluded"] = ["node_modules"]
        self.assertEqual(compare(before, before)["verdict"], "INCOMPLETE")


class DirectoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "skill"
        self.root.mkdir()
        (self.root / "guide.md").write_text("Local formatter", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_scan_is_deterministic_and_does_not_modify_inputs(self):
        path = self.root / "guide.md"
        before = path.stat()
        one, two = snapshot_directory(self.root), snapshot_directory(self.root)
        self.assertEqual(one, two)
        self.assertFalse(one["issues"])
        self.assertEqual(before.st_mtime_ns, path.stat().st_mtime_ns)

    def test_source_lines_and_secret_values_are_absent(self):
        (self.root / "secret.txt").write_text('GITHUB_TOKEN="super-private-value"')
        snap = snapshot_directory(self.root)
        self.assertNotIn("super-private-value", json.dumps(snap))

    def test_file_symlink_is_never_followed(self):
        outside = Path(self.temp.name) / "outside"
        outside.write_text("SECRET_API_KEY")
        (self.root / "link").symlink_to(outside)
        snap = snapshot_directory(self.root)
        self.assertNotIn("link", snap["files"])
        self.assertTrue(any("Symbolic link" in x for x in snap["issues"]))

    def test_directory_symlink_and_root_symlink_are_rejected(self):
        (self.root / "loop").symlink_to(self.root, target_is_directory=True)
        self.assertTrue(snapshot_directory(self.root)["issues"])
        alias = Path(self.temp.name) / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        self.assertFalse(snapshot_directory(alias)["files"])

    def test_special_file_is_not_opened(self):
        os.mkfifo(self.root / "pipe")
        snap = snapshot_directory(self.root)
        self.assertTrue(any("Special file" in x for x in snap["issues"]))

    def test_missing_and_empty_inputs_are_incomplete(self):
        self.assertTrue(snapshot_directory(self.root / "missing")["issues"])
        (self.root / "guide.md").unlink()
        self.assertTrue(snapshot_directory(self.root)["issues"])

    def test_oversized_file_is_not_read(self):
        (self.root / "large").write_bytes(b"x" * 100)
        with patch("scopedelta.core.MAX_FILE_BYTES", 50):
            snap = snapshot_directory(self.root)
        self.assertNotIn("large", snap["files"])
        self.assertTrue(any("Byte limit" in x for x in snap["issues"]))

    def test_total_budget_is_bounded(self):
        (self.root / "a").write_bytes(b"a" * 30)
        (self.root / "b").write_bytes(b"b" * 30)
        with patch("scopedelta.core.MAX_TOTAL_BYTES", 40):
            snap = snapshot_directory(self.root)
        self.assertTrue(snap["issues"])
        self.assertLessEqual(sum(v["size"] for v in snap["files"].values()), 40)

    def test_directory_inventory_is_bounded(self):
        for index in range(5):
            (self.root / str(index)).write_text("a")
        with patch("scopedelta.core.MAX_ENTRIES", 3):
            snap = snapshot_directory(self.root)
        self.assertTrue(any("entry limit" in x for x in snap["issues"]))

    def test_execution_bit_is_recorded(self):
        path = self.root / "script"
        path.write_text("echo hello")
        path.chmod(0o700)
        self.assertEqual(snapshot_directory(self.root)["files"]["script"]["mode"], "100755")

    def test_ignored_dependency_directory_is_explicit(self):
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules" / "payload.js").write_text("eval(secret)")
        snap = snapshot_directory(self.root)
        self.assertIn("node_modules", snap["excluded"])
        self.assertNotIn("node_modules/payload.js", snap["files"])

    def test_control_characters_in_filenames_cannot_spoof_terminal(self):
        (self.root / "a\x1b[31m.txt").write_text("changed")
        report = compare(make_snapshot({}, "before"), snapshot_directory(self.root))
        self.assertNotIn("\x1b", str(report))

    def test_baseline_round_trip_and_tampering(self):
        snap = snapshot_directory(self.root)
        baseline = Path(self.temp.name) / "baseline.json"
        baseline.write_text(json.dumps(snap))
        self.assertEqual(load_snapshot(baseline), snap)
        snap["files"]["guide.md"]["size"] = 1
        baseline.write_text(json.dumps(snap))
        with self.assertRaises(ValueError):
            load_snapshot(baseline)

    def test_invalid_baseline_shapes_are_rejected(self):
        baseline = Path(self.temp.name) / "baseline.json"
        for value in ([], {"schema": "unknown"}, "text", {"schema": "scopedelta.snapshot.v1", "label": [], "files": {}}):
            baseline.write_text(json.dumps(value))
            with self.assertRaises(ValueError):
                load_snapshot(baseline)

    def test_baseline_symlink_is_not_followed(self):
        target = Path(self.temp.name) / "real.json"
        target.write_text(json.dumps(snapshot_directory(self.root)))
        link = Path(self.temp.name) / "link.json"
        link.symlink_to(target)
        with self.assertRaises(ValueError):
            load_snapshot(link)

    def test_baseline_pipe_is_rejected_without_blocking(self):
        pipe = Path(self.temp.name) / "baseline-pipe"
        os.mkfifo(pipe)
        with self.assertRaises(ValueError):
            load_snapshot(pipe)

    def test_baseline_size_limit_is_checked_before_reading(self):
        baseline = Path(self.temp.name) / "large-baseline.json"
        baseline.write_bytes(b"x" * 100)
        with patch("scopedelta.core.MAX_TOTAL_BYTES", 50):
            with self.assertRaisesRegex(ValueError, "too large"):
                load_snapshot(baseline)

    def test_forged_traversal_in_baseline_is_rejected(self):
        snap = snapshot_directory(self.root)
        snap["files"]["../outside"] = snap["files"].pop("guide.md")
        snap["digest"] = snapshot_digest(snap["files"])
        baseline = Path(self.temp.name) / "baseline.json"
        baseline.write_text(json.dumps(snap))
        with self.assertRaises(ValueError):
            load_snapshot(baseline)


if __name__ == "__main__":
    unittest.main()
