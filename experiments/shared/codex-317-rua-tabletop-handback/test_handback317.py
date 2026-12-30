"""Synthetic windows only. Never execute the original controllers or queries here."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read317 import api, confirm


def samples(index):
    atoms = dict.fromkeys(('ap','ar','bp','br'),'0'*560)
    atoms[('ap','ar')[index]] = '0'*255+'3'*305
    return dict(atoms=atoms,fingers=dict.fromkeys('abcde','0'*560))


def row(i,j,slot=2):
    return dict(start='test'+str(slot),slot=slot,request=str((slot,i)),surface='test',
                **api.inspect(api.GOALS[i],samples(j)))


class Handback(unittest.TestCase):
    def test_one_second_early_and_end_excluded(self):
        stream = samples(0)
        before = api.inspect(api.GOALS[0],stream)
        self.assertEqual([v['location'] for v in before['windows'].values()],['unconfirmed','unconfirmed','tray'])
        stream['atoms']['ap'] = stream['atoms']['ap'][:280]+'0'*280
        stream['atoms']['ar'] = '0'*280+'3'*280
        self.assertEqual(api.inspect(api.GOALS[0],stream),before)
        confirm(stream,before['windows'])

    def test_any_finger_at_left_boundary_blocks_confirmation(self):
        for n in ('a','b','c','d','e'):
            for i,ready in [(270,True),(271,False),(280,False),(281,True)]:
                stream = samples(0)
                stream['fingers'][n] = '0'*(i-1)+'1'+'0'*(560-i)
                w = api.inspect(api.GOALS[0],stream)['windows']
                self.assertEqual(w['280']['free'],ready)
                self.assertEqual(w['280']['location'],'tray' if ready else 'unconfirmed')
                confirm(stream,w)

    def test_opposite_support_and_ambiguous(self):
        stream = samples(1)
        stream['atoms']['ar'] = '1'*560
        stream['atoms']['ap'] = '0'*279+'3'*281
        w = api.window(stream,280)
        self.assertEqual(w,dict(location='basket',free=True,supported=False,no_opposite=False))
        stream['atoms']['ap'] = '3'*560
        w = api.inspect(api.GOALS[0],stream)['windows']
        confirm(stream,w)
        self.assertEqual(w['280']['location'],'ambiguous')
        self.assertIsNone(w['280']['supported'])
        self.assertEqual(api.relative('ambiguous',api.GOALS[0]),'ambiguous')

    def test_swapped_is_not_aligned(self):
        direct = api.summarize([row(0,0),row(1,1)])
        reversed_pair = api.summarize([row(0,1),row(1,0)])
        constant = api.summarize([row(0,1),row(1,1)])
        for result,n,k in [(direct,1,1),(reversed_pair,1,0),(constant,0,0)]:
            w = result['windows']['280']
            self.assertEqual((w['opposed_resets'],w['aligned_resets']),(n,k))
            self.assertEqual(w['by_user_goal']['wrong_bin'],2)
            self.assertEqual(w['opposed_instruction_pairs'],2*n)
            self.assertEqual(result['windows']['220']['by_user_goal']['unconfirmed'],4)
            self.assertEqual(result['intent_positions'],4)

    def test_reject_missing_swapped_and_duplicate_rows(self):
        a,b = row(0,0),row(1,1)
        for rows in [[],[a],[b,a],[a,a],[a,b]*2,[a,dict(b,slot=3)],
                     [a,dict(b,start='another')],[a,dict(b,surface='changed')]]:
            self.assertRaises(ValueError,api.summarize,rows)

    def test_missing_and_altered_samples(self):
        s = samples(0)
        for tick in [219,270,281,560,280.0]:
            self.assertRaises(ValueError,api.window,s,tick)
        for bad in ['0'*559,'0'*279+'4'+'0'*280]:
            copy = deepcopy(s)
            copy['atoms']['ap'] = bad
            self.assertRaises(ValueError,api.window,copy,280)
        w = api.inspect(api.GOALS[0],s)['windows']
        w['280']['location'] = 'basket'
        self.assertRaisesRegex(ValueError,'streak',confirm,s,w)


if __name__=='__main__':
    unittest.main()
