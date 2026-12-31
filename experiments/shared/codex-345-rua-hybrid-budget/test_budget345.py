from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import vla_diag_rua_hybrid_budget as b
from vla_diag_rua_hybrid_budget import oc
import single_example333 as fixture


class Roles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as store:
            cls.doc = fixture.example(store, index=1)
        cls.plan = oc.pin(cls.doc['control']['registration'])
        cls.seal = oc.pin(cls.doc)

    def test_four_permission_truth_tables(self):
        for arm, late, skill_at_open, vote, same in product(oc.ARMS, (False,True), (False,True), (False,True), (False,True)):
            can_route = arm in ('hybrid','takeover') and (not late or (arm=='takeover' and skill_at_open))
            skill = vote if can_route else (arm=='fixed' or (arm=='hybrid' and skill_at_open))
            row = dict(tick=10 if late else 0,delegate=vote,writer='skill' if skill else 'direct',
                       upper=['a'],skill=['a' if same else 'b'],ns=dict(upper_wait=13,skill_wait=5))
            d = b.decision(arm,row,'skill' if skill_at_open else 'direct')
            self.assertIs(d['vote_can_change_writer'],can_route)
            self.assertIs(d['vote_can_change_command'],can_route and not same)
            self.assertEqual(d['wait_ns']['writer'],5 if skill else 13)
            self.assertEqual(d['wait_ns']['upper_route_only'],13 if skill and can_route else 0)
            self.assertEqual(sum(d['wait_ns'].values()),18)

    def test_no_subtraction_or_double_charge(self):
        c = b.score(self.doc,self.plan,self.seal)
        t = c['totals']
        self.assertEqual(t['counts']['replies'],224)
        self.assertEqual(t['reply_roles']['writer'],112)
        self.assertEqual(t['wall_ns'],sum(w['wall_ns'] for w in self.doc['control']['arms']))
        self.assertEqual(t['wall_ns'],sum(t['control_parts_ns'].values()))
        self.assertEqual(t['sim_ns'],56_000_000_000)
        self.assertIsNone(c['task_score'])
        self.assertIsNone(c['deployment_time_ns'])
        for arm in ('direct','fixed'):
            self.assertEqual(c['arms'][arm]['totals']['reply_roles'],dict(writer=28,neither_now=28,upper_route_only=0))
        self.assertEqual(c['arms']['hybrid']['totals']['counts']['vote_can_change_writer'],14)

    def test_ledger_must_balance(self):
        t = b.score(self.doc,self.plan,self.seal)['totals']
        for key in b.PARTS:
            x = deepcopy(t)
            x['control_parts_ns'][key] += 1
            with self.subTest(key=key), self.assertRaises(ValueError):
                b.reconcile(x)

    def test_reject_tampering_even_if_resealed(self):
        for change in ('clock','hidden','camera','tick','writer','missing','grant','reuse','role','proposal'):
            src = deepcopy(self.doc)
            wire = src['control']['arms'][0]  # rotated first arm is the fixed skill
            read = src['records'][0]['reads'][0]
            first = wire['rows'][0]
            if change=='clock': wire['wall_ns']+=1
            if change=='hidden': first['ns']['upper_wait']=False
            if change=='camera': read['camera_ns']=first['ns']['packet']+1
            if change=='tick': read['images'][0]['stamp']['tick']=1
            if change=='writer': first['writer']='direct'
            if change=='missing': src['records'].pop()
            if change=='grant': wire['grants'].pop()
            if change=='reuse': src['records'][1]['episode']=src['records'][0]['episode']
            if change=='role': src['control']['arms'].reverse()
            if change=='proposal': first['upper'][0]='0'*64
            with self.subTest(change=change), self.assertRaises(ValueError):
                b.score(src,self.plan,oc.pin(src))

    def test_cannot_replace_commitments(self):
        for plan,seal in ((self.plan,'0'*64),('0'*64,self.seal)):
            with self.assertRaises(ValueError):
                b.score(self.doc,plan,seal)

    def test_measured_table_and_opportunities(self):
        card = oc.read(HERE/'budget.json')
        text = (HERE/'README.md').read_text(encoding='utf8').splitlines()
        start = next(i for i,s in enumerate(text) if s.startswith('| Arm |'))+2
        for i,k in enumerate((*oc.ARMS,'total')):
            tab = card['totals'] if k=='total' else card['by_permission'][k]
            c, p, r = tab['counts'], tab['control_parts_ns'], tab['reply_roles']
            expected = [f'{r[key]} / {p[key]/1e6:.3f}' for key in b.WAIT]
            expected += [f"{tab['actor_wait_ns']/1e6:,.3f}",
                         f"{c['vote_can_change_writer']} → {c['vote_can_change_command']}"]
            self.assertEqual([x.strip() for x in text[start+i].split('|')[2:-1]],expected)
        first = card['by_quartet'][0]['totals']['counts']
        self.assertEqual((first['vote_can_change_writer'],first['vote_can_change_command']),(42,0))
        d = card['by_permission']['takeover']
        self.assertEqual(round(100*d['control_parts_ns']['upper_route_only']/d['actor_wait_ns'],1),80.2)

    def test_user_entry(self):
        with TemporaryDirectory() as path:
            f = Path(path)/'quartet.json'
            f.write_bytes(oc.encode(self.doc))
            result = subprocess.check_output([sys.executable,'-I','-B',b.__file__,f,'--plan',self.plan,'--seal',self.seal])
            self.assertEqual(json.loads(result),b.score(self.doc,self.plan,self.seal))
            self.assertEqual(f.read_bytes(),oc.encode(self.doc))


if __name__=='__main__':
    unittest.main()
