from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import closed_loop as cl


class BeforeDispatch(unittest.TestCase):
    def test_control_stream_and_placebos(self):
        c=cl.control_ledger()
        self.assertEqual(len(c['rows']),20)
        for attack in ('torque','change','state','missing'):
            d=deepcopy(c)
            if attack=='torque':d['zero']['shoulder']['max_abs_sent_Nm']=0
            if attack=='change':d['rows'][0]['actions'][0][0]=.321
            if attack=='state':d['rows'][2]['detail']['states'][100]='a'*64
            if attack=='missing':d['rows'].pop()
            with self.subTest(attack=attack),self.assertRaises(ValueError):
                cl.verify_controls(d)

    def test_do_not_retry_unverified_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/cl.locked()['jobs'][0]['key']).mkdir()
            with self.assertRaises(ValueError):
                cl.verified(root,cl.control_ledger())

    def test_delivery_not_success_determines_promotion(self):
        rows=[dict(job=j,effect=dict(status='eligible')) for j in cl.locked()['jobs'][:8]]
        cl.development_gate(rows)
        for r in rows[::2]:
            r['effect']['status']='invalid'
        with self.assertRaises(ValueError):
            cl.development_gate(rows)
