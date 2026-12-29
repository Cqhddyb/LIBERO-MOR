"""Recheck actual pilot and independent negative controls, never issue motions."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import card270 as card
from card270 import audit, run
from test_witness270 import example


class Joins(unittest.TestCase):
    def test_pilot(self):
        pilot = card.build(False)
        self.assertEqual(card.sha(card.encode(pilot)),'f4f50dc8fd058ff4ab4d527d43cc2d118892b569188df81ddad18b1772d253f4')
        self.assertEqual(pilot['core']['square_slots'],[0,1,2,3])
        self.assertIsNone(pilot['policy_score'])

    def test_missing_or_wrong_key(self):
        x,r,y,t = audit.inputs(False)
        for args in [(x,r,y,t[:-2]),(x[:-2],r[:-2],y,t),(x,r[::-1],y,t)]:
            with self.assertRaises(ValueError):
                card.join(*args)
        bad = deepcopy(r)
        bad[0]['physical']['reset'] = bad[2]['physical']['reset']
        bad[0]['replay'] = audit.digest(bad[0]['physical'])
        with self.assertRaises(ValueError):
            audit.count(0,x[0],bad[0])

    def test_single_component_lost(self):
        x,r,y,t = audit.inputs(False)
        change = deepcopy(r)
        change[0]['physical']['streams']['atoms']['ap'] = '0'*560
        change[0]['replay'] = audit.digest(change[0]['physical'])
        core,_,hist = card.join(x,change,y,t)
        self.assertEqual(core['square_slots'],[1,2,3])
        self.assertEqual(hist['3'],1)
        self.assertEqual(core['edges']['A'],dict(changed=7,fixed=8,strict=7,witness=7))
        self.assertEqual(core['edges']['B'],dict(changed=8,fixed=7,strict=7,witness=7))

    def test_union_run_and_off_by_one(self):
        for end in [529,530,531]:
            d = example()
            s = d['streams']
            s['atoms']['ap'] = '0'*end+'3'*(560-end)
            for n,pattern in zip(s['robot'],('010','101'),strict=True):
                s['robot'][n] = s['fingers'][n] = pattern+'0'*557
                s['collateral']['by_body'][n]['contact_ticks'] = pattern.count('1')
            s['collateral'].update(contact_ticks=3,minimal_effect=False)
            row = dict(ticket=run.ticket(0),physical=d,replay=audit.digest(d))
            result = audit.count(0,run.job(0),row)
            self.assertEqual(result,run.inspect(0,row))
            self.assertTrue(result['other_run3'])
            self.assertEqual(result['followed'],end<=530)
