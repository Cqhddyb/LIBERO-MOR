from copy import deepcopy
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import example203

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_action_panel as panel


class UnlabelledHandbacks(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)/'demo'
        example203.demo(self.folder)
        self.doc,self.pin,self.qs,self.pixels,self.packets = panel.prepare(self.folder,unlabelled=True)
        self.rows = [dict(question=k,packet=v,answer='SAME',wait_ns=123) for k,v in self.packets.items()]

    def test_one_return_without_a_partner(self):
        card = panel.tally(self.doc,self.rows[::-1],self.packets,unlabelled=True)
        self.assertEqual((card['questions'],card['unique_gray'],card['unique_observed']),(6,3,3))
        self.assertEqual((card['stable'],card['returns'],card['host_wait_ns']),(1,1,738))
        self.assertEqual(card['by_menu']['switch_first'],dict(observed={'SAME':1},gray={'SAME':1}))
        self.assertIsNone(card['physical_score'])
        self.assertRaises(ValueError,panel.register,self.doc,three_way=True)
        self.assertRaises(ValueError,panel.prepare,self.folder,'0'*64,unlabelled=True)

    def test_same_observation_two_physical_histories(self):
        doc = deepcopy(self.doc)
        row = doc['returns'][0]
        doc['returns'].append(dict(row,motion='e'*64))
        pin,qs,_ = panel.register(doc,unlabelled=True)
        self.assertNotEqual(pin,self.pin)
        self.assertEqual(self.qs,qs)
        card = panel.tally(doc,self.rows,self.packets,unlabelled=True)
        self.assertEqual((card['stable'],card['returns'],card['shared_observed']),(2,2,3))
        self.assertEqual((card['questions'],card['host_wait_ns']),(6,738))
        self.assertEqual(card['by_menu']['hold_first'],dict(observed={'SAME':2},gray={'SAME':1}))
        self.assertEqual(set(card['decisions']['same_first']),{row['motion'],'e'*64})
        doc['returns'][1]['rgb'] = row['rgb'][::-1]
        self.assertEqual(len(panel.register(doc,unlabelled=True)[1]),9)

    def test_no_label_or_privileged_metadata(self):
        for k in ('source','label','strict','state','answer','goal','previous','endpoint'):
            data = deepcopy(self.doc)
            data['returns'][0][k] = 1
            self.assertRaises(ValueError,panel.register,data,unlabelled=True)
        r = self.doc['returns'][0]
        for rows in ([],[r,r],[dict(r,horizon=280.0)],[dict(r,horizon=281)],[dict(r,instruction=' ')],
                     [dict(r,rgb=[r['rgb'][0]]*2)],[dict(r,rgb=[panel.returns.GRAY_PIN,r['rgb'][1]])]):
            self.assertRaises(ValueError,panel.register,dict(self.doc,returns=rows),unlabelled=True)

    def test_bytes_and_receipt_forgery(self):
        for delta in (dict(packet='3'*64),dict(question='4'*64),dict(answer='RETRY'),dict(wait_ns=True)):
            self.assertRaises(ValueError,panel.tally,self.doc,[dict(self.rows[0],**delta)]+self.rows[1:],
                              self.packets,unlabelled=True)
        self.assertRaises(ValueError,panel.tally,self.doc,self.rows[:-1],self.packets,unlabelled=True)
        self.assertRaises(ValueError,panel.tally,self.doc,[self.rows[1]]+self.rows[1:],self.packets,unlabelled=True)
        path = next(self.folder.glob('*.rgb'))
        path.write_bytes(b'\0'*example203.SIZE)
        self.assertRaises(ValueError,panel.prepare,self.folder,self.pin,unlabelled=True)

    def test_invalid_action_withholds_menu_not_others(self):
        _,_,cells = panel.register(self.doc,unlabelled=True)
        for row in self.rows:
            if row['question']==cells[0]['observed',1]:
                row['answer'] = 'INVALID'
        card = panel.tally(self.doc,self.rows,self.packets,unlabelled=True)
        self.assertEqual((card['stable'],card['unresolved'],card['invalid']),(0,1,1))
        path = self.folder/'result'
        panel.export_choices(card,path)
        self.assertEqual({f.name for f in path.glob('*.json')},{'hold_first.json','switch_first.json','actions.json'})

    def test_cli_round_trip(self):
        cmd = [sys.executable,'-B','-S',panel.__file__]
        inp = [str(self.folder),'--unlabelled']
        pin = subprocess.check_output(cmd+['freeze',*inp],text=True,timeout=20).strip()
        self.assertEqual(pin,self.pin)
        run = self.folder/'run'
        out = self.folder/'offline'
        subprocess.run(cmd+['run',*inp,'--pin',pin,'--out',str(run),'--worker',sys.executable,'-I','-S',
                            example203.__file__],check=True,timeout=25,stdout=subprocess.PIPE)
        subprocess.run(cmd+['score',*inp,'--pin',pin,'--out',str(out),'--answers',str(run/'session/answers.json')],
                       check=True,timeout=20,stdout=subprocess.PIPE)
        a = panel.returns.read(run/'result/actions.json')
        self.assertEqual(a,panel.returns.read(out/'result/actions.json'))
        self.assertEqual(a['by_menu']['same_first']['observed'],{'HOLD':1})
        self.assertEqual(a['stable'],1)
