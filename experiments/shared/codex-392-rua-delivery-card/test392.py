"""Public pilot signals with synthetic wrappers. No proposed robot action or model score."""
from copy import deepcopy
import csv
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_delivery_card as card
from vla_diag_rua_delivery_card import src, pin, encode
from read391 import path


def fixture():
    # Only the source is measured. Fake service counters exercise the reader,
    # never an experiment or evidence that a third-party host is authentic.
    actor = pin('nonphysical-test-only')
    jobs = card.jobs_for(actor,0,0)
    base = src.parent()[0]['arms'][0]['motion']
    rows = []
    for job in jobs:
        key, fault = job['key'], job['fault']
        m = deepcopy(base)
        m['key'] = key
        if fault:
            m['commands'] = pin(['simulation-free-unit-test',fault])
        meta = dict(fault=fault,ticks=560,physical_ns=100,wall_ns=101,photos=['c'*64]*18,camera_ns=30,
                    reads=36,captures=18,hits=18,receipts=pin([path.receipt(t) for t in range(560)]),
                    grants=path.promised(),retired=[140,420])
        wire = dict(proposed=base['commands'],applied=m['commands'],segments=['d'*64]*5,
                    changed=list(range(fault,fault+20)) if fault else [],first_request_change=None,
                    first_write_change_after=None)
        rows.append(dict(key=key, motion=m, host=meta, wire=wire, state_blocks=['e'*64]*5,
                         replay_ns=100,replayed=pin(m)))
    return dict(actor=actor,index=0,first=0,records=rows)


class Delivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = fixture()

    def exercise(self, data, seal=None):
        with TemporaryDirectory() as root:
            p = Path(root)/'fixture.json'
            p.write_bytes(encode(data)+b'\n')
            return card.report(*card.external(p,seal or pin(data)))

    def test_zero_opportunity(self):
        self.assertIsNone(card.contrast([[True,True,True],[False,False,True]])['fraction'])
        self.assertEqual(card.contrast([[True,False,True],[True,False,False],[True,True,False]]),
                         dict(both=0, rescued=1, harmed=1, neither=1, opportunities=2, restored=1, fraction=[1,2]))

    def test_single_request(self):
        data = self.exercise(self.packet)
        self.assertEqual(data['totals']['returns'],10)
        self.assertEqual(data['totals']['mismatched_ticks'],80)
        self.assertIsNone(data['counts'][card.CLEAN]['both_orders'])
        self.assertFalse(data['certified'])
        self.assertEqual(len(data['absolute_gap_um']), 4)
        self.assertTrue(all(len(trace) == 560 for trace in data['absolute_gap_um'].values()))
        files = card.files(data)
        self.assertEqual(len(list(csv.DictReader(files['requests.csv'].decode().splitlines()))),5)
        self.assertNotIn('<script',files['report.html'].decode())
        self.assertEqual(files['report.html'].count(b'<polyline '), 4)

    def test_bad_binding(self):
        with self.assertRaises(ValueError):
            self.exercise(self.packet,'a'*64)
        with self.assertRaises(ValueError):
            self.exercise(dict(self.packet,actor='b'*64))
        with self.assertRaises(ValueError):
            self.exercise(dict(self.packet,records=self.packet['records'][:-1]))

    def test_prefix_and_receipt(self):
        for edit in (lambda r:r['host']['grants'][0].update(returned=False),
                     lambda r:r['wire']['changed'].append(160),lambda r:r['host'].update(hits=19),
                     lambda r:r['state_blocks'].__setitem__(1,'a'*64),lambda r:r.update(replayed='f'*64)):
            packet = deepcopy(self.packet)
            edit(packet['records'][1])
            with self.assertRaises(ValueError):
                self.exercise(packet)


if __name__ == '__main__':
    unittest.main()
