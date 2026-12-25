from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from bank_audit import HERE, audit, bank, check, sha


class CandidateBank(unittest.TestCase):
    def setUp(self):
        self.scene = bank.SCENES['kitchen--butter--red_coffee_mug']
        self.meta, self.text = self.scene.compile(1,'ar-bp')

    def test_release(self):
        expected = json.loads((HERE/'candidate.json').read_bytes())
        self.assertEqual(expected, audit(bank.rows()))
        self.assertEqual(expected['manifest_sha256'], bank.manifest_digest())

    def test_only_registered_ids(self):
        for val in (-1, 5, False, 1.0):
            with self.assertRaises(ValueError):
                self.scene.compile(val, 'ap')
        with self.assertRaises(ValueError):
            self.scene.compile(0, 'ap-bp')
        with self.assertRaises(ValueError):
            bank.Scene('main','butter','butter')
        with self.assertRaises(ValueError):
            bank.Scene('living','butter','unregistered')

    def test_overlap_and_truncation(self):
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            audit([(self.meta,self.text)]*2)
        with self.assertRaisesRegex(ValueError, 'scene bank'):
            audit([(self.meta,self.text)])

    def test_corruption_with_rehashed_input(self):
        for old,new in [('in butter_1','in red_coffee_mug_1'), ('on the plate','in the basket'),
                        ('slot_butter','slot_other'), ('contain_region','unknown_site'),
                        ('put the','put the orange juice and')]:
            with self.subTest(old=old):
                text = self.text.replace(old,new)
                changed = dict(self.meta, bddl_sha256=sha(text.encode()),
                               physical_sha256=sha(text.partition('  (:language')[0].encode()))
                with self.assertRaises(ValueError):
                    check(changed,text)

    def test_export_no_overwrite(self):
        with tempfile.TemporaryDirectory() as root:
            base = Path(root)/'one'
            with self.assertRaises(ValueError):
                bank.export('../invalid', 1, 'ar-bp', base)
            self.assertFalse(base.exists())
            bank.export(self.scene.id,1,'ar-bp',base)
            with self.assertRaises(FileExistsError):
                bank.export(self.scene.id,1,'ap',base)
            self.assertEqual(json.loads((base/'request.json').read_bytes()),self.meta)
            self.assertEqual((base/'task.bddl').read_bytes(), self.text.encode())

    def test_matched_targets_and_destinations(self):
        starts = [self.scene.start(i)['slots_mm'] for i in range(4)]
        for name in self.scene.objects[:2]:
            self.assertNotEqual(starts[0][name],starts[1][name])
            self.assertEqual(starts[0][name],starts[2][name])
        for name in self.scene.objects[2:4]:
            self.assertEqual(starts[0][name],starts[1][name])
            self.assertNotEqual(starts[0][name],starts[2][name])
        self.assertEqual(len({s[bank.BYSTANDER][0] for s in starts}),1)

    def test_label_changes_do_not_fake_physics(self):
        records = [self.scene.compile(1,g)[0] for g in bank.ASSIGNMENTS]
        self.assertEqual(1,len({r['physical_sha256'] for r in records}))
        self.assertEqual(6,len({r['bddl_sha256'] for r in records}))
        for field, wrong in [('status','verified'),('seed',0),('request_id','copy'),('semantic_id','copy')]:
            with self.assertRaises(ValueError):
                check(dict(self.meta, **{field:wrong}), self.text)
