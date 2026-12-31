"""Invented role controls only. Non-executing, stdlib."""
from copy import deepcopy
import csv
import io
from itertools import product
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(HERE.parent/'codex-375-rua-visual-triad-card')]
import vla_diag_rua_reciprocal_verdicts as r
from test375 import demo


def fake(label):
    return dict(strict=label=='requested',swapped=label=='reverse',relation=label!='unaligned')


def make(codes):
    block = []
    for i, values in enumerate(codes):
        row = dict(index=i)
        for m, code in zip(r.MODES,values,strict=True):
            events = ['aligned_only' if v=='-' else 'requested' if v=='AB'[j] else 'reverse'
                      for j,v in enumerate(code)]
            row[m] = dict(code=code,events=events,same_actions=False)
        for a,b in r.COMPARISONS:
            row[r.pair_name(a,b)] = [x!=y for x,y in zip(row[a]['events'],row[b]['events'],strict=True)]
        block.append(row)
    return block


class Tests(unittest.TestCase):
    def test_invertible_four_way(self):
        for j, e in product((0,1), r.EVENTS):
            name, obj = r.classify(j, fake(e))
            self.assertEqual(name,e)
            self.assertEqual(obj, ('AB'[j] if e=='requested' else 'BA'[j] if e=='reverse' else '-'))
        for bad in [dict(fake('requested'),swapped=True),dict(fake('reverse'),relation=False),
                    dict(fake('requested'),relation=False),dict(fake('unaligned'),relation=0)]:
            self.assertRaises(ValueError,r.classify,0,bad)

    def test_nine_by_nine(self):
        block = make((a,b,a) for a,b in product(r.CODES,repeat=2))
        x = r.summarize(block)
        for m in r.MODES:
            v = x['modes'][m]
            self.assertEqual(set(v['codes'].values()),{9})
            self.assertEqual((v['relation'],v['both_aligned'],v['both_with_role']),(162,81,36))
            self.assertEqual((v['same_object'],v['both_requested'],v['one_requested']),(18,9,36))
        p = x['pairs']['direct_to_skill']
        self.assertEqual(sum(v==1 for row in p['codes'].values() for v in row.values()),81)
        self.assertEqual(len(p['gained_both']),8)
        self.assertEqual(len(p['lost_both']),8)
        self.assertEqual(x['pairs']['direct_to_hybrid']['gained_both'],[])

    def test_matching_totals_not_coverage(self):
        v = r.summarize(make([('AB','AA','A-'),('--','BB','-B')]))['modes']
        self.assertEqual([v[m]['events']['requested'] for m in r.MODES],[2,2,2])
        self.assertEqual([v[m]['any_requested'] for m in r.MODES],[1,2,2])
        self.assertEqual([v[m]['both_requested'] for m in r.MODES],[1,0,0])
        self.assertEqual([v[m]['same_object'] for m in r.MODES],[0,2,0])

    def test_inconsistent_same_action(self):
        a = dict(front='one',x=4,z=[4,5],chain=[1,2],request='A',motion=dict(commands='a',start='s',raw='r',key='k'))
        b = dict(deepcopy(a),request='B')
        b['motion']['key'] = 'b'
        self.assertTrue(r.same_actions(a,b))
        for field in ['front','x','z','chain']:
            self.assertRaises(ValueError,r.same_actions,a,dict(b,**{field:[7,3]}))
        b['motion']['raw'] = 'x'
        self.assertRaises(ValueError,r.same_actions,a,b)
        b['motion']['commands'] = 'b'
        self.assertFalse(r.same_actions(a,b))

    def test_complete_host(self):
        doc = demo()
        plan, seal = r.pin(doc['plan']),r.pin(doc)
        summary, starts = r.analyze(doc,plan,seal)
        self.assertEqual(summary['requests'],32)
        self.assertEqual(summary['resets'],16)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(r.table(starts).decode())))),16)
        self.assertEqual([b['requests'] for b in summary['by_surface'].values()],[16,16])
        for m in r.MODES:
            self.assertEqual(summary['modes'][m]['events'],dict(requested=16,unaligned=16,reverse=0,aligned_only=0))
        self.assertRaises(ValueError,r.analyze,doc,plan,plan)
        self.assertRaises(ValueError,r.analyze,doc,seal,seal)
        doc['trials'].pop()
        self.assertRaises(ValueError,r.analyze,doc,plan,r.pin(doc))

    def test_reversed_and_unsafely_aligned(self):
        doc = demo()
        # First request: direct moves the other object, skill does so without
        # contact evidence. Hybrid keeps its original failure. Prefix is fixed.
        gap = r.card.references()[0]['screens'][0]['start']['gap_um']
        for n in (0,1):
            record = doc['trials'][n]
            signals = record['motion']['signals']
            if n == 0:
                signals[255][12] = 2
            for signal in signals[255:]:
                signal[4] = -gap
            record['replay'] = r.pin([record['x'],record['z'],record['motion']])
        summary, starts = r.analyze(doc,r.pin(doc['plan']),r.pin(doc))
        self.assertEqual(starts[0]['direct']['events'][0],'reverse')
        self.assertEqual(starts[0]['direct']['code'],'B-')
        self.assertEqual(starts[0]['skill']['events'][0],'aligned_only')
        self.assertEqual(summary['pairs']['direct_to_skill']['events']['reverse']['aligned_only'],1)


if __name__ == '__main__':
    unittest.main()
