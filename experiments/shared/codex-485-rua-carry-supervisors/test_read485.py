"""Synthetic adapters and exact cutoffs; no new model answers or simulation."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read485 as r
import audit485 as audit
from test_panel485 import artificial
from read485 import age, clock, panel, digest, read


def make_submission(plan,jobs,pick,wait_ns):
    # Fixture only; works on organizer identities, never an eligible policy.
    turns = artificial(plan,jobs,lambda j:pick(j)!=j['positive'])
    lookup = {}
    for job,turn in zip(jobs,turns,strict=True):
        turn['wait_ns'] = wait_ns
        lookup[turn['header']] = r.project(turn)
    doc = dict(actor=digest('synthetic'),support=age.SUPPORT)
    for v,folder in [('fresh',age.q.HERE),('old',age.HERE)]:
        cfg = read(folder/'questions.json')
        doc[v] = dict(questions=digest(cfg),answers=[lookup.pop(m['header']) for m in cfg['registration']])
    return doc, turns


class Reader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.jobs = panel.locked()
        cls.matrix,_ = clock.load()
        cls.points,cls.baseline = r.controls()
        cls.doc,cls.turns = make_submission(cls.plan,cls.jobs,lambda j:j['pair']%2==1,50_000_001)
        cls.entries = panel.join(cls.plan,cls.jobs,cls.turns)
        cls.report = r.compare(cls.doc['actor'],digest(cls.doc),cls.points,cls.baseline,cls.entries)

    def test_nearest_rank(self):
        ts = [dict(ns=k,wait_ns=k*10**7) for k in range(1,41)]
        s = r.times(ts)
        self.assertEqual(s['generation']['p50_ns'],20)
        self.assertEqual(s['generation']['p95_ns'],38)
        self.assertEqual(s['roundtrip']['within_ms'],{'50':5,'100':10,'350':35})
        for u in ([], [dict(ns=0,wait_ns=10)], [dict(ns=2,wait_ns=True)], [dict(ns=2,wait_ns=1)]):
            with self.assertRaises(ValueError):
                r.times(u)

    def test_both_doses_and_polarities(self):
        obj = self.report['candidate']
        for key in r.ARMS:
            v = obj['views'][key]
            self.assertEqual(v['wording_flips'],0)
            self.assertEqual([v['strict'][d]['all_four'] for d in r.SLOTS],[16,16,13,0,0,0,0,0,0,13])
            self.assertEqual(v['strict']['observed']['both_wordings'],29)
            for w in audit.WORDS:
                self.assertEqual(obj['immediate'][w][key]['action_changed_across_doses'],16)
                self.assertEqual(v['model'][w]['observed_wait']['diagnosis']['reasons']['lost_opportunity'],3)
            pair = self.report['candidate_vs_control'][key]['0']['all_four']
            self.assertEqual(pair,dict(n=16,gained=16,lost=0,both=0,neither=0))
            self.assertEqual(self.report['old_vs_fresh']['candidate']['0']['all_four']['both'],16)
        self.assertIsNone(self.report['online_score'])
        self.assertIs(self.report['certified'],False)

    def test_interpretation(self):
        text = r.text_card(self.report)
        self.assertIn('A fresh: true 64/64',text)
        self.assertIn('B fresh: true 32/64',text)
        self.assertIn('16/16 / 16/16; measured writable 64/64',text)
        self.assertIn('NOT an online score',text)

    def test_one_late_one_inverted(self):
        answers = deepcopy(self.entries)
        answers['fresh'][1,True]['wait_ns'] = 350_000_001
        answers['fresh'][3,False]['value'] = False
        answers['fresh'][0,True]['wait_ns'] = 350_000_000
        obj,_ = r.participant(self.matrix,self.points,answers)
        fresh = obj['views']['fresh']
        self.assertEqual(fresh['wording_flips'],1)
        self.assertEqual(fresh['strict']['0']['all_four'],15)
        self.assertEqual(fresh['model']['at_least']['observed_wait']['has_authority'],31)
        self.assertEqual(fresh['model']['at_least']['observed_wait']['diagnosis']['lost_after_expiry'],1)
        self.assertEqual(obj['views']['old']['strict']['0']['all_four'],16)

    def test_recount(self):
        grid,_ = audit.old.physical()
        doc = self.report['candidate']
        answers = audit.reindex(self.turns[::-1])
        audit.recount(grid,answers,doc,self.points)
        camera, fresh = audit.legacy(self.turns)
        self.assertEqual(camera,doc['immediate'])
        self.assertEqual(fresh,doc['views']['fresh']['model'])
        incorrect = deepcopy(doc)
        incorrect['views']['old']['strict']['2']['all_four']+=1
        with self.assertRaises(ValueError):
            audit.recount(grid,answers,incorrect,self.points)

    def test_complete_external(self):
        with patch.object(r,'archive',return_value=self.baseline):
            result = r.external(self.doc,self.doc['actor'],digest(self.doc))
            self.assertEqual(self.report,result)
            self.assertIn('external submission',r.text_card(result))
            copy = deepcopy(self.doc)
            copy['fresh']['answers'][0] = r.project(read(age.q.HERE/'turns.json')[0])
            with self.assertRaisesRegex(ValueError,'copied'):
                r.external(copy,copy['actor'],digest(copy))

    def test_reject_incomplete_or_swapped(self):
        for reason in ('actor','seal','missing','duplicate','swapped','stale','order','clock','label'):
            d = deepcopy(self.doc)
            a = d['fresh']['answers']
            if reason=='actor': d['actor'] = panel.peer.SNAPSHOT
            if reason=='missing': a.pop()
            if reason=='duplicate': a[1] = a[0]
            if reason=='swapped': d['fresh'],d['old'] = d['old'],d['fresh']
            if reason=='stale': a[0]['packet'] = d['old']['answers'][0]['packet']
            if reason=='order': a.reverse()
            if reason=='clock': a[0]['ns'] = a[0]['wait_ns']+1
            if reason=='label': a[1]['truth'] = 0
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                r.external(d,d['actor'],digest(None if reason=='seal' else d))


if __name__=='__main__':
    unittest.main()
