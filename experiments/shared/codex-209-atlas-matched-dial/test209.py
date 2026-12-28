from copy import deepcopy
import unittest

import run209 as run
from run209 import audit, panel, indices, task, triplet
from test208 import fake


def group(k):
    out = dict(plan=audit.PLAN,screen=[],rows=[])
    for i in indices(k):
        job = task(i)[0]
        sample = 3*(2*k+int(job['initial']))+i%3
        row = fake(sample%24)
        row.update(bddl=job['bddl'],index=i)
        row['reset']['end'] = audit.sha(audit.encode(i))
        for key,d in row['arms'].items():
            d.update(key=job['keys'][key])
            d['motion']['start'] = row['reset']['end']
            d['replay'] = audit.sha(audit.encode(d['motion']))
        geo = dict(dial_base=[.6,.1,.01*i],dial_tcp=[.1,.1,.01*i],other_base=[.2,.2,.2])
        out['rows'].append(row)
        out['screen'].append(dict(key=job['keys']['screen'],reset=deepcopy(row['reset']),geometry=geo))
    return out


class Matched(unittest.TestCase):
    def test_unique_starts(self):
        plan,pin = panel.locked()
        self.assertEqual(pin,audit.PLAN)
        self.assertEqual([job['shift_mm'] for job in plan['jobs']],[0,0,110]*8)
        self.assertEqual(len({job['bddl'] for job in plan['jobs']}),24)
        self.assertIn('0.062 0.155 0.066 0.159',task(2)[1])
        self.assertIn('-0.048 0.155 -0.044 0.159',task(0)[1])
        self.assertRaises(ValueError,task,True)
        self.assertRaises(ValueError,indices,8)

    def test_pairing(self):
        doc = group(0)
        self.assertTrue(triplet(0,doc['screen'])['eligible'])
        doc['screen'][1]['geometry']['dial_tcp'][0] += .001
        self.assertFalse(triplet(0,doc['screen'])['eligible'])
        self.assertRaises(ValueError,audit.group,0,doc)
        doc['rows'] = []
        self.assertFalse(audit.group(0,doc)['gate']['eligible'])
        self.assertRaises(ValueError,triplet,0,doc['screen'][::-1])

    def test_reject_unmatched_joint_or_reset(self):
        for which in (0,-1):
            doc = group(0)
            doc['screen'][1]['reset']['q'][which] += .002
            self.assertFalse(triplet(0,doc['screen'])['eligible'])
        doc = group(0)
        doc['screen'][0]['reset']['background'] = True
        self.assertRaises(ValueError,audit.group,0,doc)
        doc = group(1)
        doc['rows'][1]['reset']['mm'] = .7
        self.assertRaises(ValueError,audit.group,1,doc)

    def test_opposing_intents(self):
        doc = audit.report([group(k) for k in range(8)])
        scores = doc['results']['all']
        self.assertEqual(scores['objectives']['restore'],dict(passive=0,once=0,cycle=24))
        self.assertEqual(scores['objectives']['keep'],dict(passive=0,once=24,cycle=0))
        self.assertEqual(doc['eligible_triplets'],list(range(8)))
        self.assertEqual((doc['grants'],doc['with_ticks'],doc['policy_calls']),(72,48,0))
        self.assertRaises(ValueError,audit.report,[group(0)])

    def test_old_tickets_stay_closed(self):
        original,text = panel.p.compile_task(0)
        self.assertRaises(ValueError,run.runner.session,None,original,text,'passive',False,None,None)
        self.assertRaises(RuntimeError,run.runner.run,None,None)
        self.assertEqual(panel.audit.check_stop()['unissued'],64)

    def test_stopped_panel(self):
        result = audit.check_stop()
        self.assertIsNone(result['full_score'])
        self.assertEqual(result['unscreened'],21)
        self.assertEqual((result['paired'],result['unpaired'],result['interrupted'],result['unissued']),(6,1,1,64))
        self.assertRaises(RuntimeError,run.run,None,None)
        for r in result['controls']:
            self.assertEqual(r['objectives']['keep'],dict(passive=False,once=True,cycle=False))
            self.assertEqual(r['objectives']['restore'],dict(passive=False,once=False,cycle=True))
        doc = audit.read(audit.HERE/'stopped.json')
        self.assertRaises(ValueError,audit.stopped,dict(doc,all_score=0))
        doc['unpaired']['key'] = doc['interrupted']['key']
        self.assertRaises(ValueError,audit.stopped,doc)
