from copy import deepcopy
import unittest

import gate121 as g


class Admission(unittest.TestCase):
    def test_roster(self):
        doc = g.locked()
        self.assertEqual(len(list(g.groups(doc))),90)
        self.assertEqual(len({j['semantic'] for j in doc['jobs']}),180)
        self.assertEqual([j['goal'] for j in doc['jobs'][:4]],['ap-br','ar-bp','ar-bp','ap-br'])
        self.assertEqual(doc['identity']['reset_seed'],60500)
        self.assertEqual(doc['budget'],560)

    def test_order_invariant_and_witness_required(self):
        rows = g.read(g.SOURCE,g.GRAPHS)
        self.assertEqual(list(g.choose(rows)),list(g.choose(rows[::-1])))
        for kind in ('wrong','duplicate','unknown'):
            broken = deepcopy(rows)
            if kind=='wrong':
                broken[0]['paired'] = not broken[0]['paired']
            elif kind=='duplicate':
                broken[0] = broken[1]
            else:
                broken[0]['workspace'] = 'invalid'
            with self.assertRaises(ValueError):
                list(g.choose(broken))

    def test_no_dual_faults_or_unmatched_handover(self):
        doc = g.locked()
        j = doc['jobs'][0]
        with self.assertRaises(ValueError):
            g.base.sim.Trial(j['scene'],j['init'],j['goal'],'zero').key(budget=560,**doc['identity'])
        with self.assertRaises(ValueError):
            g.admission.paired_goals(('ap-br','ap-br'))
        with self.assertRaises(ValueError):
            g.report(doc,[])

    def test_pilot_and_shards_disjoint(self):
        import run121 as r
        proof = dict(pairs=[i for i in range(90) if i not in (0,6,40)])
        partitions = [r.slots(proof,i) for i in range(-1,r.SHARDS)]
        self.assertEqual(partitions[0],[2,3])
        self.assertEqual(sorted(sum(partitions,[])),[i for i in range(180) if i//2 in proof['pairs']])
        for part in partitions:
            self.assertTrue(all(i^1 in part for i in part))
        with self.assertRaises(ValueError):
            r.branch({},proof,0)
        with self.assertRaises(ValueError):
            r.slots(proof,4)

    def test_no_substitution_for_failed_visibility(self):
        import run121 as r
        plan,proof = r.dispatch()
        self.assertEqual(len(proof['pairs']),89)
        self.assertEqual(proof['rejected'],{'living--cream_cheese--popcorn':['pixels']})
        seen = [i for k in range(-1,r.SHARDS) for i in r.slots(proof,k)]
        self.assertEqual(sorted(seen),[i for i in range(180) if i not in (80,81)])
        for i in (80,81):
            with self.assertRaises(ValueError):
                r.branch(plan,proof,i)
        self.assertEqual(len({r.branch(plan,proof,i)[1] for i in seen}),178)
        mutated = deepcopy(proof['rows'])
        mutated[1]['gpu'][0]['rgb']['agentview'] = '1'*64
        self.assertNotIn(1,g.report(plan,mutated)['pairs'])

class Platform(unittest.TestCase):
    def test_separate_layer(self):
        import layer121 as layer
        import run121 as r
        plan,original = r.dispatch()
        _,proof = layer.reference()
        delta = layer.changes(plan,original,proof)
        self.assertEqual(original['pairs'],proof['pairs'])
        self.assertEqual(original['rejected'],proof['rejected'])
        self.assertTrue(delta)
        self.assertNotEqual(layer.RESPONSE,layer.ORIGINAL)
        self.assertNotEqual(layer.REFERENCE,r.ADMISSION)
        self.assertEqual(layer.reconstruct(original,delta),proof)
        for pair in proof['rows']:
            self.assertEqual(pair['gpu'][0]['rgb'],pair['gpu'][1]['rgb'])

    def test_reject_extra_layer_drift(self):
        import layer121 as layer
        import run121 as r
        plan,base = r.dispatch()
        for kind in ('wrist','one_side','pixels'):
            other = deepcopy(base)
            sides = other['rows'][0]['gpu']
            if kind=='wrist':
                for row in sides:
                    row['rgb']['robot0_eye_in_hand'] = 'b'*64
            elif kind=='pixels':
                for row in sides:
                    row['pixels'][0] += 1
            else:
                sides[1]['rgb']['agentview'] = '1'*64
            with self.assertRaises(ValueError):
                layer.changes(plan,base,other)

class Recount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import card121 as c
        cls.c = c
        cls.plan,cls.proof = c.reference()
        cls.docs = c.read(c.HERE/'pilot.json')

    def test_pilot_cannot_substitute_for_missing_shards(self):
        result = self.c.combine(self.plan,self.proof,{-1:self.docs})
        self.assertEqual(result['measured'],2)
        self.assertEqual(len(result['pending']),176)
        self.assertNotIn(80,result['pending'])
        self.assertNotIn(81,result['pending'])
        self.assertIsNone(result['scores'])
        self.assertFalse(result['complete'])
        for bad in (self.docs[::-1],self.docs[:1],self.docs*2):
            with self.assertRaises(ValueError):
                self.c.combine(self.plan,self.proof,{-1:bad})

    def test_reference_pair_alignment_and_clock(self):
        docs = self.c.partition(self.plan,self.proof,-1,self.docs)
        part = self.c.measure(self.plan,self.proof,docs)
        self.assertEqual((part['steps'],part['policy_calls']),(1120,94))
        self.assertEqual(part['dual']['components']['ever']['d'],4)
        self.assertEqual(part['dual']['pairs']['both_strict']['d'],1)
        self.assertEqual(part['clocks']['exclusive_boundary']['n'],2)
        self.assertAlmostEqual(part['clocks']['exclusive_boundary']['sim_s'],56)
        self.assertIsNone(part['clocks']['shared_boundary']['sim_s'])
        self.assertEqual(part['events']['strict20']['d'],part['events']['followed']['n'])
        self.assertEqual(part['events']['ever_strict']['n'],part['events']['endpoint_strict_loss']['d'])

    def test_wrong_profile_or_retimed_detection(self):
        import layer121
        for field,x in [('profile',layer121.ORIGINAL),('admission','a'*64)]:
            with self.assertRaises(ValueError):
                self.c.read_receipt(self.plan,self.proof,0,dict(self.docs[0],**{field:x}),self.c.RESPONSE)
        row = deepcopy(self.docs[0])
        row['result']['online']['clock']['full']['blocked_s'] = 0.0
        with self.assertRaises(ValueError):
            self.c.read_receipt(self.plan,self.proof,0,row,self.c.RESPONSE)
        bad = deepcopy(self.docs[0]['result'])
        bad['physical']['process']['quality']['first_pass'] = not bad['physical']['process']['quality']['first_pass']
        with self.assertRaises(ValueError):
            self.c.validate_events(bad)

    def test_serial_handoff_rejects_pending_or_shared_results(self):
        import chain121 as chain
        import tempfile
        self.assertEqual(chain.PILOT,self.c.PILOT)
        with tempfile.TemporaryDirectory() as work:
            root = self.c.Path(work)
            for r in self.docs:
                key = r['result']['key']
                path = root/key
                path.mkdir()
                self.c.save(path/'attempt.json',dict(slot=r['slot'],key=key,admission=r['admission'],profile=r['profile']))
                self.c.save(path/'replay.json',dict(key=key,digest=r['result']['replay']))
                self.c.save(path/'receipt.json',r)
            self.assertEqual(chain.ready(self.plan,self.proof,root,0),[self.c.PILOT])
            with self.assertRaises(ValueError):
                chain.ready(self.plan,self.proof,root,1)
            (path/'receipt.json').write_bytes(self.c.encode(dict(r,exclusive_at_end=False))+b'\n')
            with self.assertRaises(ValueError):
                chain.ready(self.plan,self.proof,root,0)
            (root/self.plan['jobs'][2]['key']).mkdir()
            with self.assertRaises(ValueError):
                chain.ready(self.plan,self.proof,root,0)
