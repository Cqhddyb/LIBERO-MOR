"""Artificial labels for bookkeeping plus offline recounts of the two control panels."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import paired333 as p
import example333 as fixture


def synthetic(i=0, worker=fixture.skill):
    with TemporaryDirectory() as store:
        wire = fixture.example(store,i,worker=worker)
    verdicts = {r['key']:dict(receipt=p.pin(r),replay=p.pin(['fixture',r['arm']]),strict=False,tolerant=False)
                for r in wire['arms']}
    return p.pin(wire['registration']),dict(transport=wire,seal=p.pin(wire),verdicts=verdicts)


class Pairing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.sample = synthetic()

    def test_all_patterns(self):
        flags = [''.join(k) for k in product('01',repeat=4)]
        data = p.transitions(flags)
        self.assertEqual(set(data['patterns_ABCD'].values()),{1})
        for c in data['paired'].values():
            self.assertEqual([c[t] for t in ('both_pass','both_fail','gain','loss')],[4]*4)
        for row in data['by_reference'].values():
            self.assertEqual(row['hybrid'],p.rate(2,4))
            self.assertEqual(row['takeover'],p.rate(2,4))

    def test_equal_success_rate_not_identity(self):
        row = p.transitions(['1011','0100'])
        self.assertEqual(row['success']['A'],row['success']['B'])
        ba = row['paired']['B->A']
        self.assertEqual((ba['gain'],ba['loss']),(1,1))
        self.assertIsNone(row['by_reference']['both']['takeover']['fraction'])

    def test_partial_and_unsigned(self):
        for key in ('seal','order','missing','receipt','replay','incomplete','nonbool','unknown','extra'):
            with self.subTest(key=key):
                item = deepcopy(self.sample)
                plan = self.plan
                verdict = next(iter(item['verdicts'].values()))
                if key == 'seal':
                    item['seal'] = 'a'*64
                if key == 'order':
                    plan = 'b'*64
                if key == 'missing':
                    item['transport']['arms'].pop()
                    item['seal'] = p.pin(item['transport'])
                if key == 'receipt':
                    verdict[key] = 'c'*64
                if key == 'replay':
                    verdict[key] = None
                if key == 'incomplete':
                    item['verdicts'].popitem()
                if key == 'nonbool':
                    verdict['tolerant'] = 0
                if key == 'unknown':
                    verdict['strict'] = None
                if key == 'extra':
                    verdict['self_report'] = True
                with self.assertRaises(ValueError):
                    p.summarize([plan],[item])

    def test_same_requests_renumbered(self):
        plan, other = synthetic(i=1)
        for plans,samples in [([],[]),([self.plan,plan],[self.sample]),
                              ([self.plan,plan],[self.sample,other]),([self.plan]*2,[self.sample]*2)]:
            with self.assertRaises(ValueError):
                p.summarize(plans,samples)

    def test_reclaimed_but_no_change(self):
        def same(pkt):
            digest,_,commands = fixture.upper(pkt)
            return digest,commands
        plan, item = synthetic(worker=same)
        data = p.summarize([plan],[item])
        self.assertEqual(data['takeover']['accepted_takeovers'],7)
        self.assertEqual(data['takeover']['requests_with_command_difference'],0)
        self.assertIsNone(data['changed_CD_strict']['gain_given_failure']['fraction'])
        next(iter(item['verdicts'].values()))['strict'] = True
        with self.assertRaises(ValueError):
            p.summarize([plan],[item])

    def test_sealed_panel_cli(self):
        plans = [self.plan]
        cases = [self.sample]
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'plans').write_bytes(p.oc.encode(plans))
            (root/'cases').write_bytes(p.oc.encode(cases))
            args = [sys.executable,'-B','-I',p.__file__,'--panel',str(root/'cases'),
                    '--roster',str(root/'plans'),'--plan',p.pin(plans),'--seal',p.pin(cases)]
            result = json.loads(subprocess.check_output(args,timeout=30))
            self.assertEqual(result,dict(source_seal=p.pin(cases),**p.summarize(plans,cases)))
            self.assertEqual(result['by_request'][0]['patterns_ABCD']['strict'],'0000')
            bad = subprocess.run(args[:-1]+['f'*64],capture_output=True,timeout=30)
            self.assertNotEqual(bad.returncode,0)
            self.assertFalse(bad.stdout)

    def test_invalid_pattern(self):
        for mask in ('100', 'x000', '00000', None):
            with self.assertRaises(ValueError):
                p.transitions([mask])

    def test_examples_stay_separate(self):
        for name in ('338','339'):
            card = p.example(name)
            self.assertEqual((card['requests'],card['arms']),(4,16))
            self.assertIsNone(card['score'])
            for part in card['endpoints'].values():
                self.assertEqual(sum(part['patterns_ABCD'].values()),4)
            if name=='338':
                cd = card['endpoints']['strict']['paired']['C->D']
                self.assertEqual((cd['gain'],cd['loss']),(0,0))
                self.assertEqual(card['takeover']['requests_with_command_difference'],2)
