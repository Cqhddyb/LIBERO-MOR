import json
from pathlib import Path
import tempfile
import unittest

import check141 as host
import echo141
import example141
from check141 import joint as j


class JointTests(unittest.TestCase):
    def test_single_call_for_shared_choices(self):
        seen = set()
        def ask(k,text,rgb):
            self.assertNotIn(k,seen)
            seen.add(k)
            if 'Which package' in text:
                return 'PUDDING'
            if 'Where should' in text:
                return 'PLATE'
            if 'Inspect the gripper' in text:
                return 'RETRACT'
            return 'incorrect declaration'
        doc,card,routed,supplied = j.panel(ask)
        self.assertEqual(j.score(doc),card)
        self.assertEqual(len(seen),card['accounting']['distinct'])
        self.assertEqual(card['accounting']['references'],280)
        k = set(supplied['answers']).intersection(a['question'] for a in routed['answers'])
        self.assertTrue(k)
        self.assertEqual(card['accounting']['intersection'],len(k))
        self.assertEqual(card['routed']['transfer']['combined']['reached_terminal'],32)
        self.assertGreater(card['routed']['transfer']['combined']['declaration']['invalid_positive'],0)
        self.assertEqual(card['supplied']['transfer']['arms']['gray']['distinct_inputs'],8)

    def test_abstention_is_not_observed_physics(self):
        doc,card,_,_ = j.panel(lambda *_:'unknown')
        self.assertEqual(card['accounting']['intersection'],0)
        self.assertEqual(card['accounting']['distinct'],98)
        self.assertIsNone(card['routed']['transfer']['combined']['strict_given_terminal']['rate'])
        self.assertIsNone(card['supplied']['transfer']['arms']['gray']['blocked']['strict']['rate'])
        self.assertEqual(set(doc['answers'].values()),{'INVALID'})

    def test_exact_union_required(self):
        doc,_,_,_ = j.panel(lambda *_:'INVALID')
        self.assertRaises(ValueError,j.score,{**doc,'roster':'wrong'})
        self.assertRaises(ValueError,j.score,{**doc,'accounting':{}})
        self.assertRaises(ValueError,j.score,{**doc,'answers':{**doc['answers'],'extra':'INVALID'}})
        doc['answers'].popitem()
        self.assertRaises(ValueError,j.score,doc)
        self.assertRaises(ValueError,host.merge,{'a':'RETRY'},{'a':'RETRACT'})

    def test_echo_is_one_shot_and_identifiers_are_private(self):
        rgb = [j.sha(j.x.f.GRAY)]*2
        packet = j.packet('a',rgb,{})
        self.assertEqual(set(json.loads(packet)),{'text','rgb'})
        k = j.tree.question_id('a',rgb)
        table = {k:'mock'}
        self.assertEqual(echo141.respond(packet,table),dict(question=k,answer='mock'))
        self.assertRaises(KeyError,echo141.respond,packet,table)
        self.assertRaises(ValueError,echo141.respond,json.dumps({**json.loads(packet),'goal':'secret'}),{})

    def test_demo_is_explicit_about_missing_data(self):
        _,card,_,_ = j.panel(lambda k,t,r:example141.decide(t,b'',b''))
        g = card['supplied']['transfer']['arms']
        self.assertIsNone(g['missing']['normal']['strict']['rate'])
        self.assertEqual(g['gray']['pair_counts']['invalid'],16)
        self.assertEqual(card['routed']['transfer']['combined']['declaration']['invalid_positive'],32)

    def test_incomplete_session_and_duplicate_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            j.tree.save(d/'pending.json',{})
            self.assertRaises(ValueError,j.verify,d)
            self.assertRaises(ValueError,j.run,None,d,None,1)
            (d/'dup.json').write_bytes(b'{"answers":{"k":"a","k":"b"}}')
            self.assertRaises(ValueError,j.tree.load_submission,d/'dup.json')


if __name__=='__main__':
    unittest.main()
