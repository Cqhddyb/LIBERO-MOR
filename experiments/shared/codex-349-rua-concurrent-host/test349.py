"""Fresh synthetic arms only. No simulator calls or access to private trial keys."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read349 as audit
import audit349
from read349 import one, oc, parallel, pin, encode
import probe349
from open_worker333 import Observation
from single_example333 import Display, fixture


def symbolic():
    lanes = [dict(index=i,anchor=pin(['fake',i]),end=pin([0,False]),text=fixture.TEXT) for i in range(3)]
    spec = dict(schema=parallel.SCHEMA,lanes=lanes,code=pin('fixture'),upper=pin('u'),skill=pin('s'),arm='takeover')
    runs = []
    with TemporaryDirectory() as root:
        for k,j in enumerate(parallel.jobs(spec)):
            key,nonce = j['key'],pin(['synth',k])
            episode = pin([key,nonce])
            upper,skill = map(probe349.Probe,('upper','skill'))
            tape,wire,record = one.execute(root,j['reg'],'takeover',fixture.TEXT,episode,Display(episode),
                lambda p:(p.digest(),*upper(Observation(*p))),lambda p:(p.digest(),skill(Observation(*p))),
                clock=fixture.LogicalClock())
            spans = []
            start = min(k,3)*100000000
            for q in wire['rows']:
                end = start+sum(q['ns'].values())
                spans.append([start,end])
                start = end
            run = dict(key=key,nonce=nonce,wire=wire,record=record,spans=spans)
            audit.check_job(spec,j,run)
            runs.append(run)
    return spec, dict(plan=pin(spec),runs=runs)


class Parallel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design, cls.doc = symbolic()

    def read(self, doc):
        return parallel.verify(self.design,pin(self.design),doc,pin(doc))

    def test_recount(self):
        card = self.read(self.doc)
        self.assertTrue(card['matched'])
        self.assertEqual(card['timing']['whole_blocks'],[28]*3)
        self.assertIsNone(card['score'])
        for side in card['accounting'].values():
            self.assertEqual(side['sums']['returned'],63)
            self.assertEqual(side['sums']['actionable_returns'],60)
            self.assertEqual(side['sums']['takeovers'],21)

    def test_second_reader_works_without_simulation(self):
        card = self.read(self.doc)
        audit349.check(self.design,self.doc,card,pin(self.design),pin(self.doc))
        card['accounting']['serial']['sums']['wall_ns'] += 1
        with self.assertRaisesRegex(ValueError,'clock sums'):
            audit349.check(self.design,self.doc,card,pin(self.design),pin(self.doc))

    def test_no_credit_for_swapping_the_same_pixels(self):
        for row in self.read(self.doc)['indistinguishable'].values():
            self.assertEqual(row['pairs'],84)
            self.assertTrue(all(v==84 for v in row['equal'].values()))

    def test_real_synthetic_workers(self):
        j = parallel.jobs(self.design)[0]
        nonce = pin('fresh-synthetic-pipe')
        episode = pin([j['key'],nonce])
        args = [sys.executable,'-B','-I',str(audit.HERE/'probe349.py')]
        with TemporaryDirectory() as store:
            _,wire,record = one.execute_pipes(store,j['reg'],'takeover',fixture.TEXT,episode,Display(episode),
                                              args+['upper'],args+['skill'])
        for i,q in enumerate(wire['rows']):
            expected = audit.proposals(i,q['packet'])
            self.assertEqual(expected,{k:q[k] for k in expected})
        self.assertEqual(one.check_arm(j['reg'],wire,record,episode)['returned'],21)

    def test_liveness_is_not_overlap(self):
        changed = deepcopy(self.doc)
        spans = changed['runs'][-1]['spans']
        offset = spans[-1][1]-spans[0][0]-1
        for s in spans:
            s[0]+=offset
            s[1]+=offset
        card = self.read(changed)
        self.assertFalse(card['matched'])
        self.assertEqual(card['timing']['common_ns'],1)

    def test_malformed_times(self):
        for s in ([0,1], [0,False], [-1,1], [10,5]):
            bad = deepcopy(self.doc)
            bad['runs'][0]['spans'][0] = s
            with self.assertRaises(ValueError):
                self.read(bad)

    def test_overlapping_control(self):
        bad = deepcopy(self.doc)
        bad['runs'][1]['spans'] = bad['runs'][0]['spans']
        with self.assertRaisesRegex(ValueError,'serial'):
            self.read(bad)

    def test_reused_or_incomplete(self):
        for edit in ('reuse','omit','swap','rename'):
            bad = deepcopy(self.doc)
            rows = bad['runs']
            if edit=='reuse':
                rows[4]['nonce']=rows[0]['nonce']
            elif edit=='omit':
                rows.pop()
            elif edit=='rename':
                rows[4]['record']['episode']=pin('unknown')
            else:
                rows[4],rows[5]=rows[5],rows[4]
            with self.assertRaises(ValueError):
                self.read(bad)

    def test_shutdown_cannot_replace_handback(self):
        bad = deepcopy(self.doc)
        bad['runs'][4]['wire']['grants'][-1]['returned']=False
        with self.assertRaises(ValueError):
            self.read(bad)

    def test_changed_component_on_equal_physics(self):
        bad = deepcopy(self.doc)
        r = bad['runs'][3]
        obs = r['record']['delivered']['observations'][2]
        obs['wrist'] = pin('other-episode')
        q = r['wire']['rows'][2]
        q['packet'] = pin([obs[k] for k in one.pc.FIELDS])
        q.update(audit.proposals(2,q['packet']))
        r['record']['reads'][2]['images'][1]['rgb']=obs['wrist']
        r['record']['delivered']['wire']=pin(r['wire'])
        card = self.read(bad)
        self.assertFalse(card['matched'])
        self.assertEqual(card['comparison'][0]['differences'],[dict(tick=20,channels=['wrist'],decisions=['upper'])])
        self.assertEqual(card['comparison'][0]['shared_ticks'],280)

    def test_stale_echo_even_if_equal_both_times(self):
        bad = deepcopy(self.doc)
        for index in (0,3):
            row = bad['runs'][index]
            row['wire']['rows'][0]['upper'][0]=pin('bad echo')
            row['record']['delivered']['wire']=pin(row['wire'])
        self.assertTrue(self.read(bad)['matched'])  # generic agreement is not a correctness proof
        with self.assertRaisesRegex(ValueError,'byte witness'):
            audit.check_job(self.design,parallel.jobs(self.design)[0],bad['runs'][0])

    def test_lost_common_prefix(self):
        left, right = deepcopy(self.doc['runs'][0]),deepcopy(self.doc['runs'][3])
        right['wire']['rows'][1]['applied'][2] = pin('changed')
        right['record']['states'][12:14] = [pin('a'),pin('b')]
        out = parallel.compare(left,right)
        self.assertEqual((out['shared_ticks'],out['inputs_compared'],out['unequal_states']),(12,2,[12]))
        self.assertFalse(out['equal'])

    def test_wrong_pin(self):
        with self.assertRaises(ValueError):
            parallel.verify(self.design,pin(self.design),self.doc,pin('different'))


if __name__=='__main__':
    unittest.main()
