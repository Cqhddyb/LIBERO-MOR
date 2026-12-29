"""Public tests, including negative adapters with unchanged total success."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import card273 as card
from card273 import judge, example_host, controls273


class Agreement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc,cls.batches = card.checked()

    def test_sources(self):
        self.assertEqual(judge.pin(self.doc),'aabd219f6b54fc7d46ad1eb0f9d722ed452d73aeb46f5a8f3ed2094721184398')
        self.assertIsNone(self.doc['policy_score'])
        self.assertEqual(self.doc['new_trials'],0)
        for batch in self.batches.values():
            self.assertEqual(example_host.reply(batch),judge.reference(batch,judge.pin(batch)))

    def test_same_number_different_outcomes(self):
        b = self.batches['controls']
        expected = example_host.reply(b)
        submitted = deepcopy(expected)
        for x,row in zip(b['cases'],submitted['results'],strict=True):
            row['synchronized'] = card.trace(x['case'])['latch_any_window']
        self.assertEqual([sum(r['synchronized'] for r in d['results']) for d in (expected,submitted)],[673,673])
        report = judge.compare(b,judge.pin(b),submitted)
        self.assertFalse(report['ok'])
        self.assertEqual(report['mismatch'],dict(strict=0,tolerant=0,synchronized=4))
        self.assertEqual(len(report['errors']),4)

    def test_selection(self):
        p = self.doc['panels']
        self.assertEqual([p[k]['complete'] for k in ('all','selected','excluded','synthetic')],[700,604,96,13])
        self.assertEqual(self.doc['hidden_by_selection'],['one_target','use_local'])
        self.assertEqual(p['selected']['errors']['one_target']['fp'],0)
        self.assertEqual(p['excluded']['errors']['one_target']['fp'],19)
        self.assertIsNone(p['all']['truncated_as_failure']['disagreements'])
        self.assertEqual(p['synthetic']['undetected'],[])


class Boundaries(unittest.TestCase):
    def setUp(self):
        self.rows = controls273.cases()
        self.batch = judge.challenge(self.rows)
        self.pin = judge.pin(self.batch)
        self.reply = example_host.reply(self.batch)

    def test_terminal_truth_table(self):
        # In order: strict, low impact, synchronized local placements.
        self.assertEqual([''.join('-' if c is None else str(int(c)) for c in judge.evaluate(r).values())
                          for r in self.rows],['111','000','000','000','011','110','101','101','111',
                                               '101','111','110','000','---','---'])

    def test_never_fill_a_truncated_window(self):
        for row in self.reply['results'][-2:]:
            row.update(dict.fromkeys(judge.COLUMNS,False))
        report = judge.compare(self.batch,self.pin,self.reply)
        self.assertEqual(len(report['errors']),2)
        self.assertEqual(report['mismatch'],dict.fromkeys(judge.COLUMNS,2))
        with self.assertRaises(ValueError):
            judge.evaluate(dict(self.rows[-1],measurement=self.rows[0]['measurement']))

    def test_validate_contact_bounds(self):
        r = self.rows[0]
        m = r['measurement']
        for value in [True,-1,1,561]:
            with self.assertRaises(ValueError):
                judge.evaluate(dict(r,measurement=dict(m,other_union=value)))
        for value in [-1,True,181,float('nan')]:
            with self.assertRaises(ValueError):
                judge.evaluate(dict(r,measurement=dict(m,others=dict(m['others'],x=dict(m['others']['x'],max_deg=value)))))
        m['fingers']['x'] = '1'+'0'*559
        with self.assertRaises(ValueError):
            judge.evaluate(r)

    def test_cannot_inject_claim_or_drop_bystander(self):
        r = self.rows[0]
        for item in [dict(r,report='DONE'),dict(r,selected='ap-bp'),dict(r,goal='bp-ap'),dict(r,ticks=True)]:
            with self.assertRaises(ValueError):
                judge.evaluate(item)
        del r['measurement']['others']['r']
        with self.assertRaises(ValueError):
            judge.evaluate(r)

    def test_bad_bindings_and_types(self):
        with self.assertRaises(ValueError):
            judge.compare(self.batch,'0'*64,self.reply)
        for rows in [self.reply['results'][:-1],self.reply['results'][::-1],
                     [dict(self.reply['results'][0],strict=1),*self.reply['results'][1:]]]:
            with self.assertRaises(ValueError):
                judge.compare(self.batch,self.pin,dict(self.reply,results=rows))
        self.batch['cases'][0]['ticket'] = self.batch['cases'][1]['ticket']
        with self.assertRaises(ValueError):
            judge.reference(self.batch,judge.pin(self.batch))

    def test_missing_ticks(self):
        for key in ('atoms','fingers'):
            series = self.rows[0]['measurement'][key]
            name = next(iter(series))
            for delta in ('0'*559,'0'*561,'1'*559+'8'):
                with self.subTest(key=key,length=len(delta)),self.assertRaises(ValueError):
                    judge.evaluate(dict(self.rows[0],measurement=dict(self.rows[0]['measurement'],
                                   **{key:dict(series,**{name:delta})})))
