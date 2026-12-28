"""Check the second reader using archived controls and artificial outcomes only."""
from copy import deepcopy
import unittest

import independent202 as reader
import plan202 as p


class TestSecondReader(unittest.TestCase):
    def test_historical_and_slot_partition(self):
        self.assertEqual(reader.audit(),dict(archived=24,new=0,missing=228,verified_sensitivity=None))
        for (arm,shard),keys in reader.assignment().items():
            self.assertEqual([2*i+int(k=='b') for i,k in keys],p.slots(arm,shard))

    def test_measured_arm_rejects_authority_clock_and_input_changes(self):
        history = reader.history()
        for key in [(24,'a'),(24,'b')]:
            base = history[key]
            for group,k,v in [('wire','acknowledged',559),('wire','grants',27),('wire','direct',1),
                              ('wire','elapsed_ns',180_000_000_000),('prefix','commands','0'*64)]:
                bad = deepcopy(base)
                bad[group][k] = v
                self.assertRaises(ValueError,reader.check,key,bad)
            for k in ('input','applied'):
                bad = deepcopy(base)
                bad['wire']['queries'][0][k] = '0'*64
                self.assertRaises(ValueError,reader.check,key,bad)
            bad = deepcopy(base)
            bad['clock']['full']['blocked_s'] = 0
            self.assertRaises(ValueError,reader.check,key,bad)
            self.assertRaises(ValueError,reader.check,(0,key[1]),base)

    def test_terminal_slice_is_not_a_full_block(self):
        key = (24,'a')
        row = reader.history()[key]
        final = row['wire']['queries'][-1]
        self.assertEqual((final['frame'],final['size']),(556,4))
        final['native'] = final['output']
        self.assertRaises(ValueError,reader.check,key,row)

    def test_paired_reweighting_and_concrete_allocation(self):
        values = [-2,-1,2,0,1,2,2]
        self.assertEqual(reader.difference(values),p.api.paired_contrast(values[::-1]))
        table = {}
        for i in range(8):
            arms = {mode:dict(calls=n,strict=bool(i&flag),supported=bool(i&flag and i%3))
                    for flag,mode,n in [(4,'hold',0),(2,'a',24),(1,'b',28)]}
            table[i] = dict(source='ab'[i%2],**arms)
        for ids in (list(range(8)),[0,2,4,6]):
            output = p.api.score({i:table[i] for i in ids})
            if len(ids)==8:
                for m in p.api.METRICS:
                    diffs = [sum(table[i]['ba'[i%2]][m]-table[i]['ab'[i%2]][m] for i in (j,j+1)) for j in ids[::2]]
                    output[m]['paired'] = p.api.paired_contrast(diffs)
            reader.verify_group(ids,table,output)
            output['strict']['policies']['switch']['skill_calls']+=1
            self.assertRaises(ValueError,reader.verify_group,ids,table,output)
