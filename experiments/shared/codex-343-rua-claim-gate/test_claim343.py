from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_claim_gate as g


def read(name,kind):
    return g.load(HERE/'examples'/(name+'-'+kind+'.json'))


class TestClaimGate(unittest.TestCase):
    def setUp(self):
        self.plan,self.rows = read('dev','plan'),read('dev','records')

    def score(self):
        return g.score(self.plan,g.pin(self.plan),self.rows,g.pin(self.rows))

    def test_real(self):
        for example in ('dev','transfer','pipes'):
            plan,rows,card = (read(example,k) for k in ('plan','records','card'))
            self.assertEqual(g.encode(g.score(plan,card['plan'],rows,card['seal'])),g.encode(card))
        result = read('transfer','card')['all']['strict']['pairs']['2B->8B']
        self.assertEqual(result['physical'],{'00':13,'01':7,'10':4,'11':8})
        self.assertEqual(result['gate']['sensitivity']['tie_at'],[8,19])
        self.assertEqual(result['gate']['net_retained_physical'],-3)
        self.assertEqual(result['gate']['net_split_joint_success'],-5)

    def test_independent_clocks_and_absence(self):
        self.plan,self.rows = read('pipes','plan'),read('pipes','records')
        card = self.score()['all']['strict']
        self.assertTrue(all(v['claims'] is None for v in card['arms'].values()))
        self.assertTrue(all(v['gate'] is None for v in card['pairs'].values()))
        self.rows[0]['report'] = read('dev','records')[0]['report']
        with self.assertRaises(ValueError): self.score()

    def test_only_agent_counts(self):
        for status in ('adapter','invalid','late','missing'):
            with self.subTest(status=status):
                r = self.rows[0]
                self.assertTrue(r['physical']['strict'])
                r['report'].update(status=status,answer='DONE' if status=='adapter' else None)
                summary = self.score()['all']['strict']
                t = summary['arms']['2B']
                self.assertEqual(t['physical']['count'],3)
                c = t['claims']
                self.assertEqual(c['verified_done']['count'],2)
                self.assertEqual(c['positive_without_agent_answer'],1)
                self.assertEqual(c['failed_among_positive']['count'],0)
                self.assertEqual(c['adapter_done'],int(status=='adapter'))
                self.assertIsNone(summary['pairs']['2B->8B']['gate']['sensitivity'])

    def test_invalid_is_not_a_true_negative(self):
        for r in self.rows:
            r['report'].update(status='invalid',answer=None)
        card = self.score()['all']['strict']
        for a in card['arms'].values():
            self.assertIsNone(a['claims']['false_among_done']['fraction'])
            self.assertEqual(a['claims']['correct_rejections'],0)

    def test_full_truth_table_and_independent_tolerance(self):
        for a,b,c,d in product((False,True),repeat=4):
            for r,truth,claim in zip(self.rows[:2],(a,b),(c,d),strict=True):
                r['physical'].update(strict=truth,tolerant=not truth)
                r['report'].update(answer='DONE' if claim else 'FAILED',path=g.pin(r['physical']))
            bits = self.score()['by_request'][0]['reports']['verified']
            self.assertEqual(bits['strict'],str(int(a and c))+str(int(b and d)))
            self.assertEqual(bits['tolerant'],str(int(not a and c))+str(int(not b and d)))

    def test_extreme_claims(self):
        for r in self.rows: r['report']['answer']='DONE'
        for v in self.score()['all']['strict']['arms'].values():
            self.assertEqual(v['physical'],v['claims']['verified_done'])
            self.assertEqual(v['claims']['false_among_done']['count'],8-v['physical']['count'])
        for r in self.rows: r['report']['answer']='FAILED'
        s=self.score()['all']['strict']
        self.assertTrue(s['pairs']['2B->8B']['gate']['sensitivity']['tied_everywhere'])
        self.assertEqual(s['arms']['2B']['claims']['verified_done']['count'],0)

    def test_bad_bindings_omissions_and_duplicate_conditions(self):
        for change in ('lost','repeat','swapped','other_agent','altered_claim','no_report','duplicate_start','reordered'):
            self.setUp()
            rows=self.rows
            if change=='lost': rows.pop()
            if change=='repeat': rows[0]=deepcopy(rows[2])
            if change=='swapped': rows[1],rows[0]=rows[0],rows[1]
            if change=='other_agent': self.plan['arms'][0]['config']=g.pin('other')
            if change=='altered_claim': rows[1]['report']=deepcopy(rows[0]['report'])
            if change=='no_report': rows[0]['report']=None
            if change=='duplicate_start': self.plan['requests'][1]=dict(self.plan['requests'][0],id=g.pin('extra'))
            if change=='reordered': self.plan['requests'].reverse()
            with self.subTest(change=change),self.assertRaises(ValueError): self.score()

    def test_bad_physics_even_with_report_rebound(self):
        for key,value in [('ticks',279),('strict',1),('tolerant',None),('goal',g.pin('selected')),('replay','')]:
            self.setUp()
            self.rows[0]['physical'][key]=value
            self.rows[0]['report']['path']=g.pin(self.rows[0]['physical'])
            with self.subTest(key=key),self.assertRaises(ValueError): self.score()

    def test_bad_provenance_despite_fresh_seal(self):
        for patch in [dict(status='operator'),dict(question='wrong'),dict(answer=True),dict(status='late'),
                      dict(status='adapter',answer=None),dict(status='missing'),dict(oracle=True)]:
            self.setUp()
            self.rows[0]['report'].update(patch)
            with self.subTest(patch=patch),self.assertRaises(ValueError): self.score()

    def test_old_seals_and_bad_json(self):
        card=self.score()
        self.rows[0]['report']['answer']='FAILED'
        with self.assertRaises(ValueError):g.score(self.plan,card['plan'],self.rows,card['seal'])
        with self.assertRaises(ValueError):g.score(self.plan,g.pin(0),self.rows,g.pin(self.rows))
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'test.json'
            for data in (b'{"k":1,"k":1}',b'{"k":NaN}'):
                f.write_bytes(data)
                with self.assertRaises(ValueError):g.load(f)


if __name__=='__main__':
    unittest.main()
