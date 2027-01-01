"""Synthetic checks only. No physics, model, archived frames or actual reservations."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_stream_audit as audit


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = audit.demo()
        cls.stream = audit.prepare(*cls.data)
        order = []
        def mock(route,binding):
            order.append(('open',route))
            return lambda result:order.append(('closed',route))
        cls.report = audit.collect(cls.stream,mock)
        cls.order = order

    def test_block_boundary_and_final_return(self):
        summaries = audit.verify(self.report,self.stream.binding)
        self.assertEqual(self.order,[(s,r) for r in audit.ROUTES for s in ('open','closed')])
        self.assertEqual(self.stream.binding['nonternary_grip_ticks'],558)
        self.assertEqual(self.stream.commands[279*28+24:280*28],b'\0\0\0\x80')
        self.assertEqual(self.stream.commands[280*28+24:281*28],b'\0\0\0\x00')
        self.assertEqual(summaries['alternate']['next_direct'],35)
        self.assertEqual(summaries['delegate']['usable_returns'],69)
        self.assertEqual(summaries['delegate']['next_direct'],0)
        self.assertEqual(len({x['commands'] for x in summaries.values()}),1)
        self.assertEqual(self.report['routes']['alternate']['writes'][35]['start'],280)
        self.assertIn('210 (140 + 70)',audit.text_card([summaries]))

    def test_unknown_receipt_is_not_retried(self):
        with patch.object(audit.w.runtime,'peer') as child:
            with self.assertRaises(ValueError):
                audit.collect(self.stream,lambda *_:None)
            child.assert_not_called()

    def test_reject_missing_reordered_or_edited_sensor(self):
        p,t,obs = self.data
        for other in [obs[:-1],obs[::-1],obs+[obs[-1]],[(obs[0][0][:-1]+b'x',obs[0][1])]+obs[1:]]:
            self.assertRaises(ValueError,audit.prepare,p,t,other)
        self.assertRaises(ValueError,audit.prepare,p,t+' ',obs)
        for key,v in [('first_rgb',{}),('ticks',280),('width',9),('commands','0'*64)]:
            self.assertRaises(ValueError,audit.prepare,dict(p,**{key:v}),t,obs)
        same = dict(p,packets=[p['packets'][0]]*70)
        self.assertRaises(ValueError,audit.prepare,same,t,[obs[0]]*70)

    def test_reject_bad_command_and_lossy_scalars(self):
        p,t,obs = self.data
        for k in (True,1.1,0.3333333333333333,1.):
            answer = json.loads(obs[0][1])
            answer['chunk'][0][-1] = k
            bad = json.dumps(answer).encode()+b'\n'
            self.assertRaises(ValueError,audit.prepare,p,t,[(obs[0][0],bad)]+obs[1:])

    def test_reject_wrong_owner_or_wrong_tick_in_otherwise_complete_trace(self):
        for group,name,key,value in [('alternate','writes','writer','direct'),('delegate','writes','acknowledged',7),
                                     ('delegate','grants','remaining',280),('delegate','grants','returned',1),
                                     ('alternate','grants','physical_can_act',False)]:
            report = deepcopy(self.report)
            report['routes'][group][name][0][key] = value
            self.assertRaises(ValueError,audit.verify,report,self.stream.binding)

    def test_cache_is_not_model_evidence(self):
        for field in ('requests','captures','hits'):
            report = deepcopy(self.report)
            report['routes']['delegate']['summary']['camera'][field] += 1
            self.assertRaises(ValueError,audit.verify,report,self.stream.binding)
        self.assertRaises(ValueError,audit.verify,dict(self.report,success=True),self.stream.binding)
        self.assertRaises(ValueError,audit.verify,dict(self.report,new_model_calls=70),self.stream.binding)
        self.assertRaises(ValueError,audit.verify,self.report,dict(self.stream.binding,commands='3'*64))


if __name__=='__main__':
    unittest.main()
