from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import analyze381 as a


def toy():
    rows = []
    for i in range(8):
        for j in (0,1):
            for condition in ('sham','target','reference'):
                for bank in 'AB':
                    seen = 'AB'[j]==bank
                    for view in a.px.VIEWS:
                        target = condition=='target'
                        act = target and (view=='difference' or view=='current' and seen)
                        rows.append(dict(key=a.pin([i,j,condition]),index=i,role=j,condition=condition,view=view,
                                         bank=bank,coverage=a.SPLITS[not seen],choose_redirect=act,keep=not target,
                                         redirect=target,correct=act==target,strict=act==target,ties=view=='before'))
    return rows


class TestExposure(unittest.TestCase):
    def test_known_interaction(self):
        r = a.analyze(toy())
        self.assertEqual(r['difference_vs_current_by_coverage'],dict(strict=-16,correct=-16))
        self.assertEqual(r['exposure']['seen']['before']['decision_triples'],0)
        self.assertEqual(r['exposure']['reference_only']['difference']['rescued'],16)
        self.assertEqual(r['banks']['B']['current']['all']['strict'],40)
        self.assertEqual(r['reference_to_seen']['current']['correct']['gained'],16)

    def test_incomplete_or_future(self):
        rows = toy()
        with self.assertRaises(ValueError):
            a.analyze(rows[1:])
        rows[0]['choose_redirect'] = True
        with self.assertRaises(ValueError):
            a.analyze(rows)
        with self.assertRaises(ValueError):
            a.flow(rows[:1],rows[-1:],'correct')


if __name__=='__main__':
    unittest.main()
