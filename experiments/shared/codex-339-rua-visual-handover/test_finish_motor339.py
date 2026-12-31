"""Reject lost, reordered or repeated tail keys before any physical process."""
from copy import deepcopy
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import finish_motor339 as f


class Remaining(TestCase):
    def test_after_rejection_only(self):
        jobs = f.m.tickets()
        keys = [j['key'] for j in jobs]
        tail = f.suffix(jobs,keys[:14])
        self.assertEqual([r['key'] for r in tail],keys[14:])
        for bad in (keys[:13],keys[:15],keys[1:15],keys[:13]+[keys[0]],keys[:14][::-1]):
            with self.assertRaises(ValueError): f.suffix(jobs,bad)
        for fault in ('duplicate','swap','change','cut','extra'):
            r = deepcopy(jobs)
            if fault=='duplicate': r[-1] = r[13]
            if fault=='swap': r[14],r[15] = r[15],r[14]
            if fault=='change': r[14]['id'] = 'other'
            if fault=='cut': r.pop()
            if fault=='extra': r.append(r[1])
            with self.subTest(fault=fault), self.assertRaises(ValueError): f.suffix(r,keys[:14])

    def test_audit_required(self):
        p = f.proof()
        self.assertIsNone(p['score'])
        for key in ('row','source','earlier_replay','actor_calls','key'):
            with patch.object(f,'read',return_value=dict(p,**{key:None})), self.assertRaises(ValueError):
                f.proof()
        with self.assertRaises(ValueError): f.check_row({'id':p['trial']})
