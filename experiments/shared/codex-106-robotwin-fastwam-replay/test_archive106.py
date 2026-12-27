from copy import deepcopy
import json
import unittest

import archive106 as a


class TestArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc=a.source()

    def test_action_partition(self):
        report=a.audit()
        self.assertEqual(report,json.loads((a.HERE/'archive.json').read_bytes()))
        self.assertEqual(sum(report['action_substeps'][:111]),8038)
        self.assertEqual(report['action_substeps'][111:],[1]*20)
        self.assertFalse(report['physics_replay'])
        self.assertEqual(report['admitted_trials'],0)

    def test_official_flags_not_used(self):
        doc=deepcopy(self.doc)
        for e in doc['events']:
            e.pop('official_check_return',None)
        doc.pop('outcome')
        _,_,first=a.recover(doc)
        self.assertEqual(first,{'strict':8038,'relaxed':7817,'weak':4450})

    def test_bad_action_and_geometry(self):
        for key in ['executed_action','physical_state']:
            doc=deepcopy(self.doc)
            e=next(x for x in doc['events'] if x['kind']==key)
            if key=='executed_action':
                e['action'][4]=.99
            else:
                e['left_tcp_xyz'][2]=.3
            with self.assertRaises(ValueError):
                a.recover(doc)

    def test_wrong_hold_even_with_new_digest(self):
        doc=deepcopy(self.doc)
        e=next(e for e in reversed(doc['events']) if e['kind']=='executed_action')
        e['action'][0]=-9.
        e['action_sha256']=a.sha(a.encode(e['action']))
        with self.assertRaises(ValueError):
            a.recover(doc)
