import unittest
import practice_views as p


class PracticeViews(unittest.TestCase):
    def test_separate_replay(self):
        sources,exam=p.lock()
        rows=[]
        for i,c in enumerate(sources):
            d=c['data']
            rows.append(dict(control=c['key'],pick=d['pick'],first=d['first'],
                             end=[d['physical'][k] for k in ('commands','states')],
                             before=['0'*64]*2,after=[str(i+1)*64]*2))
        self.assertEqual(p.report(rows)['summary']['new_physical_trials'],0)
        for other in (rows[::-1],exam[:2],[rows[0],rows[0]],rows[:1]):
            with self.assertRaises(ValueError):p.report(other)
        rows[0]['after']=exam[0]['before']
        with self.assertRaises(ValueError):p.report(rows)
        with self.assertRaises(ValueError):p.bank.verify_views(rows,(0,1))


if __name__=='__main__':unittest.main()
