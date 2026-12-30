from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam292 as e
from exam292 import controls as c


class Control(unittest.TestCase):
    def test_channels(self):
        questions,labels = c.design()
        self.assertEqual(questions,e.plan()['requests'])
        self.assertEqual(len(questions),192)
        self.assertTrue(all(q['source'] is None for q in questions))
        for q in questions:
            if labels[q['key']][0]=='state':
                cue = q['text'].splitlines()[4]
                self.assertNotRegex(cue,r'\b[A-D]\b|[Cc]ontinue|[Ww]rong|[Rr]eview|[Cc]orrect|[Ss]top')

    def test_perfect(self):
        for constant in (True,False):
            _,labels = c.design()
            a = {k:'A' if constant else v[-1] for k,v in labels.items()}
            rows = c.score(a)
            e.recount(dict(calls=[dict(logits=[float(letter==v) for letter in 'ABCD']) for v in a.values()]),rows)
            for row in rows.values():
                self.assertEqual(row['correct'],16 if constant else 64)
                self.assertEqual(row['complete'],0 if constant else 16)

    def test_reject_missing(self):
        _,labels = c.design()
        replies = dict.fromkeys(labels,'INVALID')
        self.assertTrue(all(v['correct']==0 for v in c.score(replies).values()))
        replies.popitem()
        with self.assertRaises(ValueError):
            c.score(replies)
