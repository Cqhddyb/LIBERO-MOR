"""Compare the direct physical-order audit with the original role-reordered judge."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit426 as a


class Oracle(unittest.TestCase):
    def test_contact_and_release_boundaries(self):
        s = dict(code='400',axis='reference',screen=dict(start=dict(gaps_um=[90000,-90000])))
        for j in (0,1):
            gap = s['screen']['start']['gaps_um'][j]
            for brush in range(4):
                for error in (0,20000,20001):
                    for end in (260,261):
                        rows = []
                        for tick in range(1,281):
                            row = [0]*14+[7,0]
                            if tick<=brush:
                                row[12] = 1
                            if tick==end:
                                row[12] = 4
                            if tick>=end:
                                row[8] = -gap+(error if j==0 else -error)
                                row[15] = 1<<j
                            rows.append(row)
                        outcome = a.grade(rows,gap,j)
                        self.assertEqual(outcome['strict'],brush==0 and error<=20000 and end==260)
                        self.assertEqual(outcome['low_impact'],brush<=2 and error<=20000 and end==260)
                        native = a.d.h.pairs.judge(s,j,rows)[0]
                        self.assertEqual(outcome,dict(strict=native['strict'],low_impact=native['low_impact'],
                                        nominal=native['nominal20'],protected=native['first_other'] is not None))

    def test_action_without_touch_is_not_strict(self):
        rows = [[0]*8+[-90000]+[0]*5+[7,1] for _ in range(280)]
        self.assertEqual(a.grade(rows,90000,0),dict(strict=False,low_impact=False,nominal=True,protected=False))


if __name__=='__main__':
    unittest.main()
