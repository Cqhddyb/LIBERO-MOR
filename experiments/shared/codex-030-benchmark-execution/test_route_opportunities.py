"""Branch opportunity, upper decision and executed fallback are distinct observations."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import vla_diag_route_opportunities as opp


def trial(x, y, answer='PLATE'):
    return opp.Decision('PLATE', answer, 'PLATE', dict(PLATE=x, STOVE=y))


class Opportunities(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = [HERE/f'route_{s}.json' for s in ('2b', '8b')]
        cls.docs = [json.loads(f.read_bytes()) for f in cls.paths]
        cls.results = opp.compare(*cls.docs)

    def test_all_branch_types(self):
        data = opp.summarize([[trial(a,b)] for a in (True,False) for b in (True,False)],1)
        self.assertEqual(data['cells'],dict.fromkeys(opp.KINDS,1))
        self.assertEqual([data[k]['k'] for k in ('possible','requested_succeeds','discriminating',
            'answers_correct','lookup_strict','joint')],[3,2,1,4,2,2])
        self.assertEqual(data['correct_if_discriminating'],dict(k=1,n=1,rate=1.))

    def test_correct_answers_can_have_no_possible_joint_success(self):
        ok, blocked = trial(True,False), trial(False,False)
        item = opp.summarize([[ok,ok,ok,blocked]],4)
        self.assertEqual(item['answers_correct']['k'],1)
        self.assertEqual(item['possible']['k'],0)
        self.assertIsNone(item['correct_if_discriminating']['rate'])
        for key in ('lookup_strict','answers_correct','joint','possible','discriminating'):
            self.assertIs(type(item[key]['k']),int)
        with self.assertRaisesRegex(ValueError,'Partial'):
            opp.summarize([[ok,blocked]],4)
        with self.assertRaisesRegex(ValueError,'strict bits'):
            opp.summarize([[trial(1,False)]],1)

    def test_fallback_is_not_answer_credit(self):
        rejected = trial(True, False, 'REJECT')
        unscored = opp.Decision(None, 'STOVE', 'PLATE', {})
        item = opp.summarize([[rejected],[unscored]],1)
        self.assertEqual((item['scored'],item['unscored'],item['groups_with_rejection']),(1,1,1))
        self.assertEqual([item[k]['k'] for k in ('lookup_strict','answers_correct','joint')],[1,0,0])
        self.assertEqual(item['correct_if_discriminating'],dict(k=0,n=1,rate=0.))

    def test_dual_receipts_and_distinct_denominators(self):
        for item in self.results:
            self.assertFalse(item['formal_n'] or item['new_episodes'])
            self.assertEqual(item['primary']['grip']['discriminating'],opp.fraction(5,8))
            self.assertEqual(item['pairs']['grip_truth_changed']['discriminating'],opp.fraction(1,6))
            self.assertEqual(item['pairs']['reverse_grip_rule']['discriminating'],opp.fraction(2,8))
            self.assertEqual(item['quartets']['spatial']['discriminating'],opp.fraction(3,4))
            grip = item['quartets']['grip_changed']
            self.assertEqual(grip['possible'],opp.fraction(0,3))
            self.assertEqual(grip['cells']['neither'],5)
            self.assertEqual(grip['correct_if_discriminating'],opp.fraction(0,0))
            self.assertEqual(item['quartets']['grip_stable']['scored'],1)
        rule = self.results[1]['pairs']['reverse_grip_rule']
        self.assertEqual([rule[k]['k'] for k in ('answers_correct','joint')],[3,1])

    def test_cli_and_drift(self):
        cmd = [sys.executable,str(HERE.parents[2]/'scripts/vla_diag_route_opportunities.py'),
               str(self.paths[0]),'--compare',str(self.paths[1])]
        self.assertEqual(json.loads(subprocess.check_output(cmd)),self.results)
        text = subprocess.check_output(cmd+['--markdown'],text=True)
        self.assertEqual(text,opp.markdown(self.results)+'\n')
        self.assertIn('No opportunity',text)
        self.assertNotIn('False/',text)
        with self.assertRaisesRegex(ValueError,'routers'):
            opp.compare(self.docs[0],self.docs[0])
        doc = deepcopy(self.docs[0])
        dest = next(iter(doc['pairs'].values()))['opposite']['scores']['PLATE']
        dest['strict'] = not dest['strict']
        with self.assertRaisesRegex(ValueError,'mismatch'):
            opp.report(doc)
