"""Upgrade regression cases and parity of the two shipped review engines."""
import copy
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from scopedelta.core import compare, finish, load_snapshot, snapshot_digest
from scopedelta.demo import make_snapshot
from scopedelta.signals import analyze_text

ROOT = Path(__file__).resolve().parents[1]


class UpgradeTests(unittest.TestCase):
    def compare_files(self, before, after):
        return compare(make_snapshot(before, 'before'), make_snapshot(after, 'after'))

    def test_identical_move_shows_review_without_repeated_indicators(self):
        report = self.compare_files({'old.py': 'GITHUB_TOKEN\nhttps://api.example.com'}, {'scripts/new.py': 'GITHUB_TOKEN\nhttps://api.example.com'})
        self.assertEqual(report['verdict'], 'REVIEW_REQUIRED')
        self.assertEqual(len(report['changes']), 1)
        self.assertEqual(report['changes'][0]['previous_path'], 'old.py')
        self.assertEqual(report['changes'][0]['status'], 'renamed')
        self.assertFalse(report['added_signals'])
        self.assertFalse(report['removed_signals'])

    def test_duplicates_pair_deterministically_and_do_not_swallow_additions(self):
        report = self.compare_files({'b.py': 'TOKEN', 'a.py': 'TOKEN'}, {'y.py': 'TOKEN', 'z.py': 'TOKEN', 'x.py': 'TOKEN'})
        self.assertEqual([(x['path'], x.get('previous_path')) for x in report['changes']], [('x.py', 'a.py'), ('y.py', 'b.py'), ('z.py', None)])
        self.assertEqual({x['path'] for x in report['added_signals']}, {'z.py'})

    def test_copy_is_still_new(self):
        report = self.compare_files({'a.py': 'TOKEN'}, {'a.py': 'TOKEN', 'b.py': 'TOKEN'})
        self.assertEqual(report['changes'][0]['status'], 'added')
        self.assertEqual(len(report['added_signals']), 2)

    def test_edited_move_is_not_claimed_identical(self):
        report = self.compare_files({'old.py': 'TOKEN'}, {'new.py': 'TOKEN\nnew'})
        self.assertEqual({x['status'] for x in report['changes']}, {'added', 'removed'})

    def test_move_and_executable_change_remains_highlighted(self):
        before = make_snapshot({'old.py': 'TOKEN'}, 'before')
        after = make_snapshot({'new.py': 'TOKEN'}, 'after')
        after['files']['new.py']['mode'] = '100755'
        report = compare(before, finish(after))
        self.assertEqual(report['changes'][0]['status'], 'renamed')
        self.assertEqual([s['kind'] for s in report['added_signals']], ['executable_file'])

    def test_move_from_document_to_code_requires_full_review(self):
        report = self.compare_files({'old.txt': 'pass'}, {'new.py': 'pass'})
        self.assertEqual(report['added_signals'][0]['kind'], 'new_code_file')

    def test_binary_move_does_not_repeat_opaque_warning(self):
        report = self.compare_files({'old': b'\x00x'}, {'new': b'\x00x'})
        self.assertFalse(report['added_signals'])
        self.assertEqual(report['changes'][0]['status'], 'renamed')

    def test_namespace_map_scalar_and_xml_declarations_are_references(self):
        for text in ('NS = {\n    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",\n}', 'WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"', '<w xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>'):
            signals, refs = analyze_text(text)
            self.assertFalse(signals)
            self.assertEqual(refs[0]['kind'], 'namespace_reference')

    def test_namespace_map_context_ends(self):
        signals, refs = analyze_text('NS = {\n  "w": "http://schemas.example.com/x"\n}\nURL = "https://api.example.com"')
        self.assertEqual([s['value'] for s in signals], ['api.example.com'])
        self.assertEqual(len(refs), 1)

    def test_http_call_is_never_reclassified_as_namespace_reference(self):
        signals, refs = analyze_text('WORD_NS = "http://schemas.example.com"; requests.get(WORD_NS)')
        self.assertIn('network_host', [s['kind'] for s in signals])
        self.assertFalse(refs)

    def test_namespaces_are_retained_in_report_and_still_require_review(self):
        report = self.compare_files({'a.xml': '<w/>'}, {'a.xml': '<w xmlns:w="http://schemas.example.com"/>'})
        self.assertFalse(report['added_signals'])
        self.assertEqual(len(report['reference_changes']), 1)
        self.assertEqual(report['verdict'], 'REVIEW_REQUIRED')

    def test_old_baseline_without_references_still_loads(self):
        snap = make_snapshot({'a': 'TOKEN'}, 'old')
        for record in snap['files'].values():
            record.pop('references', None)
        snap['digest'] = snapshot_digest(snap['files'])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'old.json'
            path.write_text(json.dumps(snap))
            self.assertEqual(load_snapshot(path), snap)

    def test_baseline_references_are_validated_and_sanitized(self):
        snap = make_snapshot({'a': 'WORD_NS = "https://schemas.example.com"'}, 'baseline')
        snap['files']['a']['references'][0]['value'] += '\x1b'
        finish(snap)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'baseline.json'
            path.write_text(json.dumps(snap))
            self.assertNotIn('\x1b', str(load_snapshot(path)))
            snap['files']['a']['references'][0]['level'] = 'high'
            finish(snap)
            path.write_text(json.dumps(snap))
            with self.assertRaises(ValueError):
                load_snapshot(path)

    @unittest.skipUnless(shutil.which('node'), 'Node is a development parity-test dependency')
    def test_browser_engine_matches_python_on_shared_fixtures(self):
        texts = json.loads((ROOT / 'dev/fixtures/engine.json').read_text())
        texts.extend(['A' * 200000, 'curl ' * 10000])
        cases = []
        for before, after in [({'old.py':'TOKEN'}, {'new.py':'TOKEN'}), ({'x':'same'}, {'x':'changed'}), ({'a.py':'TOKEN','b.py':'TOKEN'}, {'x.py':'TOKEN','y.py':'TOKEN','z.py':'TOKEN'}), ({'a.xml':'<w/>'},{'a.xml':'<w xmlns:w="https://schemas.example.com"/>'}), ({'a':'TOKEN'}, {'a':'no credential'})]:
            cases.append({'before':before,'after':after,'expected':self.compare_files(before,after)})
        value = {'texts':[{'text':text,'signals':analyze_text(text)[0],'references':analyze_text(text)[1]} for text in texts], 'cases':cases}
        result = subprocess.run(['node', 'dev/check_engine.cjs'], cwd=ROOT, input=json.dumps(value), capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)


if __name__ == '__main__':
    unittest.main()
