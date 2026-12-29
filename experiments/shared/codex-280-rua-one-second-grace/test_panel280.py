"""Exercise the public format and deliberately damage one commitment at a time."""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture280 import digest,fixture,panel,reseal


class Tests(unittest.TestCase):
    def setUp(self):
        self.plan,self.data = fixture()
        self.pin = digest(self.plan)

    def reject(self,doc):
        with self.assertRaises(ValueError):
            panel.check(self.plan,doc,self.pin)

    def test_same_scores_different_trials(self):
        card = panel.check(self.plan,self.data,self.pin)['card']
        self.assertEqual(card['all']['n'],4)
        self.assertEqual(card['changed']['n'],3)
        self.assertEqual([u['strict'] for u in card['all']['arms'].values()],[2,2,2])
        patterns = card['all']['paired']['strict']['patterns']
        self.assertEqual({s for s,v in patterns.items() if v},{'101','110','011','000'})
        self.assertEqual(card['handback']['direct_ticks'],3*254)

    def test_opening(self):
        for t in (6,259,260,261,280):
            tape = [0.]*(t-6)+[1.]*3+[-1.]*3+[0.]*(280-t)
            raw = b''.join(bytes(24)+struct.pack('<f',v) for v in tape)
            self.assertEqual(panel.trajectory(raw.hex()),(raw,t))
            self.assertEqual(panel.return_tick(t,'delayed'),t+20 if t<260 else None)
        for buf in [bytes(4),struct.pack('<f',float('nan'))*1960,struct.pack('<f',2.)*1960]:
            with self.assertRaises(ValueError):
                panel.trajectory(buf.hex())

    def test_wrong_grant(self):
        for k,v in [('stale_refused',False),('opening',True),('direct',255),('skill',27)]:
            doc = deepcopy(self.data)
            doc['rows'][0]['delayed']['host'][k]=v
            self.reject(doc)

    def test_signed_zero_and_state(self):
        for field in ['applied','states','process']:
            doc = deepcopy(self.data)
            r = doc['rows'][0]['delayed']
            if field=='applied':
                self.assertTrue(r[field].endswith('00000080'))
                r[field] = r[field][:-2]+'00'
            elif field=='states':
                r[field][25]=digest('wrong')
            else:
                r[field]['close_segments']=[]
            reseal(r)
            self.reject(doc)

    def test_swapped_or_missing(self):
        for mode in ('repeat','reordered','missing','wrong_reuse','bad_replay'):
            doc = deepcopy(self.data)
            if mode=='reordered':
                doc['rows'].reverse()
            elif mode=='repeat':
                doc['rows'][3]=doc['rows'][0]
            elif mode=='missing':
                del doc['rows'][0]['immediate']
            elif mode=='bad_replay':
                doc['rows'][1]['continue']['replay']=digest('unknown')
            else:
                doc['rows'][3]['delayed']['reuse']=digest('other')
            self.reject(doc)

    def test_roster(self):
        self.plan['rows'][2]=self.plan['rows'][0]
        with self.assertRaises(ValueError):
            panel.lock(self.plan)
        self.reject(self.data)


if __name__=='__main__':
    unittest.main()
