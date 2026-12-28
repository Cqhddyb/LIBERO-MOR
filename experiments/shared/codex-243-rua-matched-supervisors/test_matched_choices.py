"""Synthetic matching and billing; no archived or live responses."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[3]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import vla_diag_rua_matched_choices as mc


def digest(raw):
    return sha256(raw).hexdigest()


H,S,X = mc.WORDS
FIRST = [order[0] for order in mc.ORDERS]


class TestMatching(unittest.TestCase):
    def setUp(self):
        images = [bytes([j])*mc.panel.api.SIZE for j in range(4)]
        self.pixels = {digest(raw):raw for raw in images+[mc.panel.api.GRAY]}
        records = [dict(motion=digest(bytes([j])),horizon=280,instruction='put the cup on the plate',
                        rgb=[digest(x) for x in images[2*j:2*j+2]]) for j in range(2)]
        self.manifest = dict(schema=mc.panel.panel.UNLABELLED,returns=records)
        self.pin,self.qs,self.cells = mc.panel.register(self.manifest)
        self.packets = {k:digest(mc.panel.api.payload(q,self.pixels)[:-1]) for k,q in self.qs.items()}

    def answers(self,a,b,gray=(H,)*6):
        by_key = {}
        for cell,seq in zip(self.cells,[a,b],strict=True):
            for i in range(6):
                by_key[cell['observed',i]] = seq[i]
                by_key[cell['gray',i]] = gray[i]
        return [dict(question=k,packet=self.packets[k],answer=v,wait_ns=7) for k,v in by_key.items()]

    def card(self,a,b):
        return mc.compare(self.manifest,self.pin,self.packets,a,b[::-1])

    def test_swapped_margins_and_shared_gray(self):
        report = self.card(self.answers([H]*6,[S]*6),self.answers([S]*6,[H]*6))
        self.assertEqual(report['unique_packets'],18)
        self.assertEqual(report['right']['recorded_wait_ns'],7*18)
        self.assertEqual(report['fixed_action']['both'],2)
        self.assertEqual(report['both_majorities']['resolved'],2)
        for menu in report['menus'].values():
            self.assertEqual((menu['added_retry'],menu['removed_retry'],menu['changed_controller']),(1,1,0))
            self.assertEqual(menu['vs_gray'],dict(both=0,left_only=1,right_only=1,neither=0,resolved=2,unresolved=0))
        self.assertIsNone(report['physical_score'])

    def test_position_is_not_an_action_or_a_majority(self):
        report = self.card(self.answers(FIRST,[S]*6),self.answers([H]*6,[X]*6))
        self.assertEqual(report['fixed_action']['right_only'],1)
        self.assertEqual(report['fixed_position']['left_only'],1)
        self.assertEqual(report['fallback']['left_only'],1)
        self.assertEqual(report['menus'][mc.panel.RULE]['matrix'][H][H],1)
        self.assertEqual(report['both_majorities']['matrix'][H][H],0)
        self.assertEqual(report['both_majorities']['changed_controller'],1)

    def test_bad_word_or_gray_is_not_a_hold(self):
        report = self.card(self.answers([H]*5+['INVALID'],[H]*6),
                           self.answers([S]*6,[X]*6,[H]*5+['INVALID']))
        self.assertEqual(report['left']['invalid_questions'],1)
        self.assertEqual(report['right']['invalid_questions'],1)
        self.assertEqual(report['fixed_action']['unresolved'],1)
        self.assertEqual(report['fallback']['unresolved'],1)
        self.assertEqual(report['swapped_tail'][X]['unresolved'],1)
        self.assertEqual(report['swapped_tail'][H]['both'],0)
        menu = report['menus'][mc.panel.RULE]
        self.assertEqual((menu['resolved'],menu['unresolved'],menu['added_retry']),(1,1,1))
        self.assertEqual(menu['vs_gray']['unresolved'],2)

    def test_tail_changes_without_changing_first_position(self):
        result = self.card(self.answers([H,H,H,X,H,H],[H]*6),self.answers([S]*6,[H]*6))
        self.assertEqual(result['swapped_tail'][H]['left_only'],1)
        self.assertEqual(result['fixed_action']['right_only'],1)

    def test_different_inputs_or_receipts_rejected(self):
        a = self.answers([H]*6,[X]*6)
        for k,v in [('question',a[1]['question']),('packet','0'*64),('answer','ACCEPT'),('wait_ns',True)]:
            b = deepcopy(a)
            b[0][k] = v
            self.assertRaises(ValueError,self.card,a,b)
        self.assertRaises(ValueError,self.card,a,a[:-1])
        self.manifest['returns'][0]['instruction'] = 'other task'
        self.assertRaises(ValueError,self.card,a,a)

    def test_two_readers_on_synthetic_ballots(self):
        from random import Random
        from recount243 import recount
        rng = Random(243)
        for _ in range(40):
            def draw():
                return rng.choices([H,S,X,'INVALID'],weights=[6,5,4,1],k=6)
            a,b,c,d,g,h = [draw() for _ in range(6)]
            result = self.card(self.answers(a,b,g),self.answers(c,d,h))
            other = recount([((a,g),(c,h)),((b,g),(d,h))])
            self.assertEqual({k:result[k] for k in other},other)

    def test_isolated_cli_matches_library_and_rechecks_pixels(self):
        a,b = self.answers([H]*6,[X]*6),self.answers(FIRST,[X]*6)
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)
            for k,v in self.pixels.items():
                if v!=mc.panel.api.GRAY:
                    (d/(k+'.rgb')).write_bytes(v)
            for name,doc in [('returns',self.manifest),('one',a),('two',b)]:
                (d/(name+'.json')).write_text(json.dumps(doc),encoding='utf-8')
            cmd = [sys.executable,'-B','-I','-S',mc.__file__,d,'--pin',self.pin,
                   '--left',d/'one.json','--right',d/'two.json']
            self.assertEqual(json.loads(subprocess.check_output(cmd)),self.card(a,b))
            next(d.glob('*.rgb')).write_bytes(mc.panel.api.GRAY)
            bad = subprocess.run(cmd,capture_output=True)
            self.assertNotEqual(bad.returncode,0)
            self.assertIn(b'changed camera bytes',bad.stderr)
