from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import check332 as audit
from check332 import r


class TransferTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = r.inputs()
        cls.questions = [q for q,_,_ in cls.data]
        cls.dev = r.panel.panel()

    def test_coverage(self):
        plan = r.blocks(self.data)
        self.assertEqual(r.pin(plan),audit.SCHEDULE)
        self.assertEqual([i for j in range(r.BLOCKS) for i in r.ids(j)],list(range(640)))
        self.assertEqual(len({s for row in plan['blocks'] for s in row['slots']}),160)
        self.assertEqual(len({row['digest'] for row in plan['blocks']}),40)
        self.assertEqual([row['first'] for row in plan['blocks']],list(range(0,640,16)))
        for bad in (-1,40,True,1.5,'0'):
            with self.assertRaises(ValueError):
                r.ids(bad)

    def test_reject_overlapping_missing_and_reordered(self):
        qs = self.questions
        for broken in (qs[:-1],qs+[qs[0]],self.dev+qs[16:],qs[16:]+qs[:16],qs[:16]*40):
            with self.assertRaises(ValueError):
                r.check(broken,self.dev)

    def test_reject_substitutions(self):
        for field in ('index','slot','question','rgb','prefix','handback','goal','reset','prompts'):
            qs = deepcopy(self.questions)
            qs[0][field] = qs[5][field]
            with self.subTest(field=field),self.assertRaises(ValueError):
                r.check(qs,self.dev)
        ticket = self.data[0][1]
        view = r.panel.read(r.reference.PARENT/'rest.json.gz')[0]['views'][-1]
        with self.assertRaises(ValueError):
            r.make(ticket,dict(view,tick=260),self.questions[0]['goal'],0)

    def test_eligibility_is_not_a_score(self):
        report = audit.verify()
        self.assertIsNone(report['participant_score'])
        self.assertEqual(report['states'],dict(ready=318,wrong_bin=318,unconfirmed=4))
        self.assertEqual(report['positions'],640)
        self.assertEqual(report['opportunities']['fixed_goal']['strict']['must_switch'],57)
        self.assertEqual(report['opportunities']['fixed_observation']['strict']['must_switch'],127)


if __name__=='__main__':
    unittest.main()
