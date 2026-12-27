from copy import deepcopy
import unittest

import freeze179 as f
import forks179 as run


class Schedule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.pin = f.checked()

    def test_opportunity_is_not_a_request(self):
        cases = self.plan['cases']
        self.assertEqual(self.pin,run.PIN)
        self.assertEqual(len(set(c['history'] for c in cases)),72)
        self.assertEqual(len({c['request'] for c in cases}),80)
        self.assertEqual(len(self.plan['cells']),160)
        self.assertEqual(len({r['motion'] for r in self.plan['cells'].values()}),144)
        for c in cases:
            before = self.plan['cells'][c['actions'][c['selected']]]
            self.assertEqual(before['source'],c['index'])
            self.assertEqual(before['goal'],c['goal'])
            self.assertEqual(set(c['actions']),set(f.ACTIONS))

    def test_known_tapes_and_partitions(self):
        jobs = run.schedule()['jobs']
        self.assertEqual(sum(j['known'] is not None for j in jobs),6)
        self.assertEqual(sum(len(j['masks']) for j in jobs),80)
        ids = [i for s in range(-2,4) for i in run.slots(s)]
        self.assertEqual(sorted(ids),list(range(75)))
        self.assertTrue(all((i<16)==(f.PLAN[j['source']['index']].init==0) for i,j in enumerate(jobs)))
        for s in (False,-3,4):
            with self.assertRaises(ValueError):
                run.slots(s)
        with self.assertRaises(ValueError):
            f.build({})

    def test_prefix_actuation_and_action_identity(self):
        j = self.plan['jobs'][0]
        src = deepcopy(j['source'])
        self.assertNotEqual(f.motion_key(src,'RETRACT'),j['key'])
        src['requested_prefix'] = 'a'*64
        self.assertNotEqual(f.motion_key(src,'RETRY'),j['key'])
        src['fault'] = not src['fault']
        with self.assertRaises(ValueError):
            f.opportunity(src)
        self.assertEqual([x['start'] for x in run.grants('RETRY')],[0,140,260])
        self.assertEqual([x['start'] for x in run.grants('RETRACT')],[0,140,240])

    def test_factual_fixture_for_both_actions(self):
        for act in f.ACTIONS:
            i = next(c['index'] for c in self.plan['cases'] if c['selected']==act)
            c = f.PLAN[i]
            r = f.records()[i]
            pin = self.plan['pins'][c.key]
            p = r['row']['physical']
            src,_ = f.original(i,r,pin)
            job = dict(action=act,source=src,masks={c.goal:p['target_mask']},key=f.motion_key(src,act),reuse=i,
                       known=f.stream(p))
            detail = {k:p[k] for k in ('process','target_mask','motion')}
            common = {k:v for k,v in p.items() if k not in detail}
            primary = dict(key=job['key'],common=common,outcomes={c.goal:detail},requested_prefix=pin['prefix'],
                           first_tail=pin['first_tail'])
            item = dict(primary=primary,replay=f.sha(f.encode(primary)),accounting=None)
            self.assertEqual(run.verify(job,item),{c.goal:p})
            for key in ('requested_prefix','first_tail' if act=='RETRY' else 'key'):
                wrong = dict(primary,**{key:'c'*64})
                with self.assertRaises(ValueError):
                    run.verify(job,dict(item,primary=wrong,replay=f.sha(f.encode(wrong))))
            with self.assertRaises(ValueError):
                run.verify(job,dict(item,replay='b'*64))
