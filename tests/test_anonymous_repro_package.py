from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts.build_anonymous_repro_package import build, screen
from scripts.contact_review import score
from scripts import verify_paper_claims_and_repro as audit
import paper_replay as pr


ROOT = Path(__file__).resolve().parents[1]


class AnonymousReproPackageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.expanded = cls.root/'expanded'
        cls.archive = cls.root/'a.zip'
        cls.manifest = build(cls.expanded, cls.archive)
        cls.files = {f.name: f.read_bytes() for f in (cls.expanded/'data').iterdir()}

    def test_complete_bindings_and_explicit_boundary(self):
        self.assertEqual(self.manifest['audit_status'], 'PASS')
        self.assertFalse(self.manifest['human_review_certified'])
        self.assertFalse(self.manifest['simulation_replay_included'])
        bindings = {item['id']: item for item in self.manifest['paper_bindings']}
        for key in [f'Figure {i}' for i in range(1, 6)] + [f'Table {i}' for i in range(1, 4)]:
            self.assertEqual(bindings[key]['status'], 'BOUND')
            self.assertTrue(bindings[key]['outputs'])
            self.assertTrue(bindings[key]['inputs'] or key == 'Table 2')
        report = json.loads((self.expanded/'recomputed.json').read_bytes())
        self.assertEqual(sum(x['n'] for x in report['models'].values()), 5255)
        self.assertEqual(report['calibration']['prior'], report['calibration']['released'])
        self.assertEqual(report['calibration']['eligible_for_lift'], 24)
        self.assertEqual(report['contact']['paired'], 39)
        self.assertEqual(sum(arm['dual'] for arm in report['repair']), 0)
        self.assertEqual(len(report['repair']), 13)
        self.assertEqual(report['historical']['cells'], [39, 40, 0, 0])
        self.assertEqual(report['models']['molmoact2_libero']['paired']['lost'], 26)
        self.assertEqual(report['models']['tbdvla']['paired']['gained'], 5)

    def test_archive_is_reproducible_and_does_not_include_repository_paths(self):
        second = self.root/'b.zip'
        build(self.root/'second', second)
        self.assertEqual(self.archive.read_bytes(), second.read_bytes())
        with zipfile.ZipFile(second) as z:
            names = set(z.namelist())
            self.assertEqual(names, {'MANIFEST.json'} | {f['path'] for f in self.manifest['files']})
            self.assertFalse(any(p.startswith(('experiments/', 'artifacts/', 'paper/build/')) for p in names))
            self.assertNotIn('EXPERIMENT_PLAN.md', names)
            self.assertIn('paper/main.tex', names)
            self.assertIn('scripts/verify_paper_claims_and_repro.py', names)
            for item in z.infolist():
                self.assertEqual(item.date_time[:3], (1980, 1, 1))
                screen(item.filename, z.read(item))
        with self.assertRaises(ValueError):
            build(self.expanded)

    def test_corruption_and_missing_output_fail_offline(self):
        for path in ('data/ledger.json', 'paper/generated/main.tex'):
            with self.subTest(path=path), tempfile.TemporaryDirectory() as tmp:
                with zipfile.ZipFile(self.archive) as z:
                    z.extractall(tmp)
                p = Path(tmp)/path
                if p.suffix == '.tex':
                    p.unlink()
                else:
                    p.write_bytes(p.read_bytes()+b' ')
                proc = subprocess.run([sys.executable, '-I', '-B', 'scripts/verify_paper_claims_and_repro.py'],
                                      cwd=tmp, capture_output=True)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn(b'integrity:', proc.stderr)

    def test_nc_is_not_a_zero_even_if_hash_is_refreshed(self):
        d = self.files.copy()
        ledger = json.loads(d['ledger.json'])
        entry = ledger['models']['intact_zero']
        entry['core'] = entry['core'].replace('-', '0', 1)
        d['ledger.json'] = pr.encoded(ledger)
        audit_table = json.loads(d['aggregate.json'])
        audit_table['ledger_sha256'] = sha256(d['ledger.json']).hexdigest()
        d['aggregate.json'] = pr.encoded(audit_table)
        with self.assertRaisesRegex(ValueError, 'NC was scored'):
            pr.native(d, *pr.validate_manifest(json.loads(d['manifest.json'])))

    def test_reserved_source_index_fails_before_hash_check(self):
        m = json.loads(self.files['manifest.json'])
        e = next(x for x in m['episodes'] if x['suite'] == 'libero_object')
        for bad in (7, 8, 9):
            e['suite_task_index'] = bad
            with self.assertRaisesRegex(ValueError, 'ineligible task'):
                pr.validate_manifest(m)

    def test_commitment_gate_precedes_classification(self):
        files = dict(self.files, **{'unsealed_ground_truth_key.json': b'{}'})
        with patch.object(pr, 'classify', side_effect=AssertionError('not reached')):
            with self.assertRaisesRegex(ValueError, 'ground_truth_key'):
                pr.calibration(files, json.loads(files['manifest.json']))

    def test_coverage_and_identity_filters(self):
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            pr.historical(b'\n'.join(self.files['example.csv'].splitlines()[:-1]))
        for name, content in [('../x.py', b''), ('x.json', b'/home/demo'), ('x.csv', b'C:\\Users\\demo'),
                              ('x.py', b'https://github.com/example/author'), ('x.npz', b'a')]:
            with self.assertRaises(ValueError):
                screen(name, content)

    def test_release_is_pinned_not_just_rehashed(self):
        with patch.object(audit, 'load_json', wraps=audit.load_json) as load:
            load.side_effect = lambda path: {} if path.name == 'paper_claim_audit.json' else json.loads(path.read_bytes())
            with self.assertRaisesRegex(ValueError, 'pinned manuscript'):
                audit.check_release(ROOT)

    def test_human_review_does_not_turn_uncertain_into_a_match(self):
        key = {'A': {'recorded': ['cube', 4]}, 'B': {'recorded': [None, None]}, 'C': {'recorded': ['cup', 3]}}
        tracks = {'A': {'cube': {'bits': '0333'}}, 'B': {}, 'C': {'cup': {'bits': '3330'}}}
        answers = {'A': {'name': 'cube', 'step': 3}, 'B': {'name': '-'}, 'C': {'name': '?'}}
        self.assertEqual(score(key, tracks, answers), dict(total=3, scorable=2, exact=1,
                                                        disagreement=['A'], uncertain=['C']))
        with self.assertRaises(ValueError):
            score(key, tracks, {})
