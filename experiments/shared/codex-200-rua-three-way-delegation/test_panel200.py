from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import exam200 as exam
import vla_diag_rua_action_panel as panel


class ExternalMenu(unittest.TestCase):
    def setUp(self):
        def row(i):
            return dict(handover='0'*64,motion=str(i)*64,instruction='put the cup in the basket',horizon=280,
                        window=('3' if i==1 else '0')*10,strict_first=279 if i==1 else None,contact_ticks=0,
                        target_released=True,rgb=[str(2*i+1)*64,str(2*i+2)*64])
        self.doc = dict(schema=panel.returns.VERSION,pairs=[[row(1),row(2)]])
        self.pin,self.qs,self.cs = panel.register(self.doc,three_way=True)
        self.packets = {k:exam.sha(k.encode()) for k in self.qs}
        self.rows = [dict(question=k,packet=self.packets[k],answer='SWITCH',wait_ns=100) for k in self.qs]

    def test_menu_scope(self):
        self.assertNotEqual(self.pin,panel.register(self.doc)[0])
        self.assertRaises(ValueError,panel.tally,self.doc,self.rows,self.packets)
        summary = panel.tally(self.doc,self.rows,self.packets,three_way=True)
        self.assertEqual((summary['stable'],summary['questions'],summary['unique_gray']),(2,9,3))
        self.assertEqual((summary['changed_by_rotation'],summary['unresolved']),(0,0))
        self.assertIsNone(summary['physical_score'])
        self.assertEqual(summary['by_menu']['switch_first']['gray'],{'SWITCH':1})

    def test_withhold_one_menu(self):
        rows = deepcopy(self.rows)
        for state,answer in [('positive','INVALID'),('negative','HOLD')]:
            k = self.cs[0][state,1]
            next(r for r in rows if r['question']==k)['answer'] = answer
        doc = panel.tally(self.doc,rows,self.packets,three_way=True)
        self.assertEqual((doc['stable'],doc['changed_by_rotation'],doc['unresolved']),(0,1,1))
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'out'
            panel.export_choices(doc,out)
            self.assertEqual({f.stem for f in out.iterdir()},{'actions','hold_first','switch_first'})

    def test_no_substitution(self):
        for field,value in [('packet','a'*64),('answer','RETRY'),('question',self.rows[1]['question'])]:
            rows = deepcopy(self.rows)
            rows[0][field] = value
            self.assertRaises(ValueError,panel.tally,self.doc,rows,self.packets,three_way=True)
