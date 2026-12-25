from collections import Counter
from dataclasses import FrozenInstanceError, replace
import unittest
import experience_bank as b


class Bank(unittest.TestCase):
    def test_paired_protocol(self):
        cases,frozen = b.schedule()
        self.assertEqual(Counter(c.lesson.arm for c in cases),dict.fromkeys(b.ARMS,16))
        self.assertEqual(Counter(c.goal for c in cases),dict.fromkeys(b.ROUTES,24))
        self.assertEqual(Counter(l['ticks'] for l in frozen['lessons']),{560:4,0:2})
        for a in cases:
            self.assertNotIn(str(a.init),a.lesson.sources)
            self.assertNotIn('Correction',a.lesson.text)
            self.assertNotIn('strict',a.lesson.text)
            self.assertFalse(any(k in a.lesson.text for k in a.lesson.sources))
            x = replace(a,swap=1-a.swap)
            self.assertIs(x.lesson,a.lesson)
            self.assertNotEqual(x.goal,a.goal)
            self.assertIn(x,cases)
            with self.assertRaises(FrozenInstanceError): a.lesson.text='observed answer'
            with self.assertRaises(ValueError): replace(a,init=1)
            with self.assertRaises(ValueError): replace(a,order=1-a.order)

    def test_immutable_frames(self):
        rows = []
        control = b.controls()
        for i in b.EXAM:
            for j,g in enumerate(b.ROUTES):
                c = control[i,g]
                d = c['data']
                rows.append(dict(control=c['key'],pick=d['pick'],first=d['first'],
                                 end=[d['physical'][k] for k in ('commands','states')],
                                 before=['0'*64]*2,after=[str(j+1)*64]*2))
        self.assertEqual(b.report(rows)['summary']['new_physical_trials'],0)
        with self.assertRaises(ValueError): b.report(rows[::-1])
        rows[1]['before'][0]='a'*64
        with self.assertRaises(ValueError): b.report(rows)


if __name__=='__main__': unittest.main()
