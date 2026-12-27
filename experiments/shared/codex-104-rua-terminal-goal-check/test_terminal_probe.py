import unittest

import terminal_probe as t
from feedback import probe


class TestTerminal(unittest.TestCase):
    def test_semantic_edit(self):
        for order in t.wire.ORDERS:
            for update in t.wire.UPDATES:
                meta=dict(stage=3,instruction=order,update=update,opening=.19,history=['CHEESE','PLATE','RETRACT'])
                for i,arm in enumerate(['package','destination']):
                    alt=t.edit(meta,arm)
                    self.assertEqual(dict(alt,instruction=order),meta)
                    self.assertEqual(t.edit(alt,arm),meta)
                    self.assertNotEqual(t.goal(alt)[i],t.goal(meta)[i])
                    self.assertEqual(t.goal(alt)[1-i],t.goal(meta)[1-i])

    def test_frozen_identity(self):
        rows,old=t.sources()
        manifest=t.frozen()
        self.assertEqual([r for r,_,_ in rows],manifest['rows'])
        fresh={c['identity'] for r in manifest['rows'] for c in r['arms'].values()}-set(old)
        self.assertEqual(set(manifest['queries']),fresh)
        self.assertEqual(len(fresh),80)
        self.assertEqual(len(set(manifest['queries'].values())),80)

    def test_negative_is_not_assumed(self):
        p={'process':{'terminal':{'terminal_contact_steps':{}}},'endpoint':{'predicates':{'ap':False,'bp':True}}}
        self.assertFalse(t.strict(p,'ap'))
        self.assertTrue(t.strict(p,'bp'))
        p['process']['terminal']['terminal_contact_steps']['cup']=1
        self.assertFalse(t.strict(p,'bp'))

    def test_separate_worker_and_read_only_trace(self):
        def fake(packet):
            reply=dict(query=t.sha(packet),choice='DONE',tokens=2,response='0'*64,ms=.03)
            return dict(reply=reply,input_tokens=5,prompt=t.sha(t.wire.unpack(packet)[1].encode()))
        receipt=probe(t.wire.synthetic(3),fake,expected_stage=3)
        self.assertEqual(receipt['manifest'], '2f5daca272907b7489c21c6dd9d525fc00ae5e356767bc1fd0a991f22108139f')
        self.assertEqual(receipt['usage']['tokens'],7)
        for raw,expected in [(3,2),(2,3),(0,0)]:
            with self.assertRaises(ValueError):
                probe(t.wire.synthetic(raw),fake,expected_stage=expected)
