from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import run201 as run
from run201 import panel as p


class FixedStarts(unittest.TestCase):
    def test_assignment_and_balance(self):
        left,right = p.inventories()
        refs = p.allocate(left,right)
        self.assertEqual(refs,p.allocate(left[::-1],right[::-1]))
        self.assertEqual(p.sha(p.encode(refs)),'8d3d10e6e519ab82f3870ab01597f6129b7237126218a627746bc1212fd708b0')
        self.assertEqual(len({r[:2] for r in refs}),68)
        self.assertEqual(Counter(r[-1] for r in refs),dict.fromkeys(p.GOALS,17))
        for room in p.ROOMS:
            counts = Counter(g for s,i,g in refs if p.source.bank.SCENES[s].arena==room)
            self.assertEqual(len(counts),4)
            self.assertLessEqual(max(counts.values())-min(counts.values()),1)
        self.assertRaises(ValueError,p.allocate,left[:-1]+left[:1],right)
        self.assertRaises(ValueError,p.allocate,left,right[:-1])

    def test_all_outcomes_retained(self):
        doc,pin = p.locked()
        self.assertEqual(pin,run.PLAN)
        rows = doc['anchors']
        counts = Counter(tuple(sorted((a['initial'],b['initial']))) for a,b in zip(rows[::2],rows[1::2],strict=True))
        self.assertEqual((counts['negative','negative'],counts['positive','positive'],counts['negative','positive']),
                         (47,2,14))
        self.assertEqual(sum(x['initial']=='other' for x in rows),5)

    def test_sensor_only_and_reuse(self):
        ids = [i for s in range(-1,p.SHARDS) for i in p.slots(s)]
        self.assertEqual(len(set(ids)),124)
        self.assertEqual(len({p.ticket(i)['key'] for i in ids}),124)
        for i in set(range(136))-set(ids):
            self.assertRaises(ValueError,p.ticket,i)
        views = {i for i in ids if p.ticket(i)['mode']=='views_only'}
        self.assertEqual(views,{41,111,135})
        for i in views:
            self.assertNotEqual(p.ticket(i)['key'],p.anchor(i)['hold'])
            self.assertRaises(ValueError,run.replay,None,i)

    def test_one_pilot(self):
        with TemporaryDirectory() as temp:
            d = Path(temp)/'run'
            self.assertEqual(run.authorize(d,-1,None),[0,1])
            d.mkdir()
            self.assertRaises(ValueError,run.authorize,d,-1,None)
            self.assertRaises(FileNotFoundError,run.authorize,d,0,'dummy')

    def test_first_packet_filter(self):
        obs = run.runner.base.gate.inputs('base')
        a = run.first_input(obs,'a')
        self.assertNotEqual(a,run.first_input(obs,'b'))
        self.assertEqual(a,run.first_input(dict(obs,label='negative',goal=1),'a'))
        tbd = run.gate.contract(run.runner.base.gate.adapter.INTERFACE)
        self.assertEqual(a,p.sha(run.gate.packet(dict(obs,instruction='a'),tbd)))
