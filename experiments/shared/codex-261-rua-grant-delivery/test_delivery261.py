from itertools import product
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import card261
from vla_diag_rua_grant_delivery import SCHEMA, pin, read, freeze, grade


class Delivery(unittest.TestCase):
    def setUp(self):
        self.plan = dict(schema=SCHEMA, protocol='a'*64, block=4, cut=4,
                         branches={'stay':'SSS', 'switch':'SDS'},
                         pairs=[dict(case='one',left='rl',right='rr')])
        self.old = freeze(self.plan)
        self.a = dict(key='rl', evidence='1'*64, decision='stay', ticks=6, direct_ticks=0, grants=2, returns=2)
        self.b = dict(key='rr', evidence='2'*64, decision='stay', ticks=12, direct_ticks=0, grants=3, returns=3)
        self.book = dict(plan=self.old, rows=[self.b, self.a])

    def report(self):
        return grade(self.plan, self.book, self.old, pin(self.book))

    def test_partial_grant_is_not_completion(self):
        r = self.report()
        self.assertEqual(r['sides']['left']['returns'], 2)
        a = r['sides']['left']['after']
        self.assertEqual((a['full'],a['partial'],a['partial_ticks'],a['not_issued']), (0,1,2,1))
        self.assertEqual((a['missing_issued_ticks'],a['missing_unissued_ticks']), (2,4))
        self.assertEqual(r['paired']['after_ticks_right_minus_left'], 6)
        self.assertIsNone(r['task_score'])
        self.assertFalse(r['callback_identity_checked'])

    def test_same_cutoff_with_zero_vs_unissued(self):
        self.a.update(ticks=4,grants=1,returns=1)
        x = self.report()['sides']['left']['after']
        self.a.update(grants=2,returns=2)
        y = self.report()['sides']['left']['after']
        self.assertEqual((x['not_issued'],x['zero_ticks']), (2,0))
        self.assertEqual((y['not_issued'],y['zero_ticks']), (1,1))
        self.assertEqual(x['skill_ticks'], y['skill_ticks'])
        self.assertEqual(y['missing_issued_ticks'], 4)

    def test_direct_cut_different_decision(self):
        self.a.update(decision='switch',direct_ticks=2,grants=1,returns=1)
        r = self.report()
        self.assertIsNone(r['paired'])
        self.assertEqual(r['same_decision'], 0)
        w = r['sides']['left']['after']
        self.assertEqual((w['direct_ticks'],w['partial'],w['skill_ticks'],w['not_issued']), (2,0,0,1))

    def test_lost_return_kept_separate(self):
        self.b.update(returns=2)
        r = self.report()['sides']['right']
        self.assertEqual((r['all']['full'], r['all']['issued'],r['returns']), (3,3,2))

    def test_missing_or_unknown(self):
        for changes in [dict(ticks=3),dict(ticks=13),dict(ticks=True),dict(grants=2.0),dict(returns=False),
                        dict(returns=3),dict(decision=None),dict(decision='other'),dict(direct_ticks=1),
                        dict(grants=1,returns=1),dict(grants=3),dict(key='rr'),dict(key='unknown'),
                        dict(evidence='2'*64),dict(evidence='not-a-proof')]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.book['rows'][1] = dict(self.a,**changes)
                self.report()
        self.book['rows'].pop()
        with self.assertRaises(ValueError):
            self.report()

    def test_plan_and_ledger_substitution(self):
        for changes in [dict(cut=True),dict(cut=2),dict(block=0),dict(cut=12),dict(pairs=[]),
                        dict(branches={'a':'DDS','b':'SDS'}),dict(branches={'a':'SS','b':'SDS'}),
                        dict(branches={'a':'SYS'}),dict(pairs=self.plan['pairs']*2)]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                freeze(dict(self.plan,**changes))
        with self.assertRaises(ValueError):
            grade(dict(self.plan,protocol='d'*64),self.book,self.old,pin(self.book))
        with self.assertRaises(ValueError):
            grade(self.plan,self.book,self.old,'0'*64)
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/'bad'
            p.write_bytes(b'{"key":1,"key":2}')
            with self.assertRaises(ValueError):
                read(p)

    def test_all_schedules_up_to_four_blocks(self):
        # Independent tick-wise oracle, including no skills and no supplied prefix.
        total = 0
        for length in range(1,5):
            for owners in product('DS',repeat=length):
                roles = ''.join(owners)
                tape = ''.join(w*3 for w in roles)
                for cut in range(0,len(tape),3):
                    plan = dict(self.plan, branches={'stay':roles}, block=3,cut=cut)
                    for n in range(cut,len(tape)+1):
                        can_open = n < len(tape) and n%3 == 0 and tape[n]=='S'
                        for zero in range(1+int(can_open)):
                            grants = sum(tape[i]=='S' for i in range(0,n,3)) + zero
                            rows = [dict(a,ticks=n,direct_ticks=tape[:n].count('D'),grants=grants,returns=grants)
                                    for a in [self.a,self.b]]
                            book = dict(plan=freeze(plan),rows=rows)
                            w = grade(plan,book,pin(plan),pin(book))['sides']['left']['after']
                            self.assertEqual(w['skill_ticks'],tape[cut:n].count('S'))
                            self.assertEqual(w['direct_ticks'],tape[cut:n].count('D'))
                            self.assertEqual(w['zero_ticks'],zero)
                            self.assertEqual(w['missing_ticks'],len(tape)-n)
                            total += 1
        self.assertEqual(total, 875)

    def test_published(self):
        doc = card261.verified()
        self.assertEqual(pin(doc),'125eba95ab72037fe780b9237fe795eebf20ac2cad196808e49ce204b102d577')
        transfer = doc['splits']['transfer']['result']
        self.assertEqual(transfer['same_decision'], 8)
        self.assertEqual(transfer['paired']['after_ticks_right_minus_left'], 45)
        self.assertTrue(all(s['strict'] is None for s in doc['splits']['transfer']['stops']))
        values = transfer['sides']['left']
        self.assertEqual((values['returns'],values['all']['full'],values['after']['skill_ticks']), (216,215,235))


if __name__ == '__main__':
    unittest.main()
