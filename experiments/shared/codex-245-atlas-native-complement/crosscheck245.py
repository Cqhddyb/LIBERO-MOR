"""Development-only cross-checks. No policy or environment. Run separately from the stdlib reader."""
from copy import deepcopy
import unittest

import checks245 as fixtures
import independent245 as review
import run245 as runtime


class IndependentChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {k:[fixtures.fixture(k,i) for i in review.indices(-1)] for k in review.BLOCKS}
        cls.doc = review.roster()

    def test_full_partition_and_targets(self):
        positions = []
        for shard in range(-1,16):
            ids = review.indices(shard)
            self.assertEqual(ids,runtime.ids(shard))
            for i in ids:
                _,record,_ = runtime.branch('molmo',i)
                self.assertEqual(review.bodies(self.doc['rows'][i]),[obj+'_1' for obj in record['objects']])
            positions.extend(ids)
        self.assertEqual(sorted(positions),list(range(190)))

    def test_paired_synthetic(self):
        events = {k:[runtime.check(k,i,row) for i,row in zip(runtime.ids(-1),v,strict=True)]
                  for k,v in self.rows.items()}
        checked = review.paired(self.rows,-1)
        self.assertEqual(checked,dict(slots=runtime.ids(-1),events=runtime.pin(events),ledger=runtime.pin(self.rows),
                                     inputs=runtime.compare_inputs(self.rows),calls={'molmo':224,'tbd':188},score=None))

    def test_unobserved_versus_lost(self):
        for i,row in zip(review.indices(-1),self.rows['tbd'],strict=True):
            ref = self.doc['rows'][i]
            _,rec,_ = runtime.branch('tbd',i)
            streams = deepcopy(row['physical']['streams'])
            for lo,hi,expected in [(530,560,True),(531,560,None),(200,211,False),(0,0,None)]:
                for k in ref['goal'].split('-'):
                    streams['atoms'][k] = '0'*lo+'3'*(hi-lo)+'0'*(560-hi)
                f = review.outcome(ref,streams)
                self.assertEqual(f,runtime.verify_streams(rec,streams))
                self.assertIs(f['strict20'],expected)
                self.assertIs(f['lost'],None if not hi else hi<560)

    def test_wrong_receiver_and_bystander(self):
        ref = self.doc['rows'][85]
        _,rec,_ = runtime.branch('tbd',85)
        streams = deepcopy(self.rows['tbd'][-1]['physical']['streams'])
        streams['atoms']['ap'] = '0'*550+'3'*10
        result = review.outcome(ref,streams)
        self.assertTrue(result['reversed_predicate'])
        self.assertEqual(result,runtime.verify_streams(rec,streams))
        streams['fingers']['white_yellow_mug_1'] = '3'*560
        self.assertRaises(ValueError,review.outcome,ref,streams)

    def test_incomplete_or_rerouted(self):
        for case in ('one','short','duplicate','order','wrong_policy','same_packet','disagreement'):
            bad = deepcopy(self.rows)
            if case=='one': del bad['tbd']
            if case=='short': bad['tbd'].pop()
            if case=='duplicate': bad['tbd'].append(bad['tbd'][0])
            if case=='order': bad['tbd'].reverse()
            if case=='wrong_policy': bad['tbd']=bad['molmo']
            if case=='same_packet':
                for side in bad.values(): side[1]['inputs'][0] = side[0]['inputs'][0]
            if case=='disagreement': bad['tbd'][0]['inputs'][0] = 'd'*64
            self.assertRaises(ValueError,review.paired,bad,-1)

    def test_failed_gates(self):
        for field in ('admission','replay','terminal','bad_query','full_calls','changed_prefix','wrong_timing',
                      'full_chunk','partial_chunk','tick_bool'):
            row = deepcopy(self.rows['tbd'][0])
            if field=='admission': row['exclusive_at_end'] = False
            if field=='replay': row['physical']['end'] = '0'*64
            if field=='terminal': row['online']['clock']['first_strict'] = None
            if field=='bad_query': row['online']['query_ticks'][-1] -= 1
            if field=='tick_bool': row['online']['query_ticks'][0] = True
            if field=='full_calls': row['online']['clock']['full']['complete_calls'] += 1
            if field=='changed_prefix': row['online']['clock']['first_strict']['ticks'] += 1
            if field=='wrong_timing': row['online']['clock']['full']['blocked_s'] /= 2
            if field=='full_chunk': row['chunks']['submitted'] = 'd'*64
            if field=='partial_chunk': row['chunks']['used'][-1] = 12
            self.assertRaises(ValueError,review.check,self.doc,'tbd',0,row)


if __name__=='__main__':unittest.main()
