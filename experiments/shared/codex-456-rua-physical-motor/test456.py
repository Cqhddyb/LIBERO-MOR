"""Synthetic controls and negative tests only. No trial, simulation, or original private packet."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import physical456 as p
from physical456 import wire as r, sha


class Recorded(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.text = 'Test only: recorded sensor 场景'
        self.queries = []
        plan,replies = r.fixed.demo(12)
        _,self.tape = r.fixed.verify(plan,replies)
        for b in replies['blocks']:
            t = b['t']
            head,images = r.fixed.packet(t)[0].split(b'\n',1)
            header = json.loads(head)
            header['state']['instruction'] = self.text
            raw = json.dumps(header,allow_nan=False).encode()+b'\n'+images
            reply = json.dumps(dict(chunk=b['chunk'],ms=1.25)).encode()+b'\n'
            (self.root/f'q{t:03}.spent').write_bytes(raw)
            (self.root/f'q{t:03}.reply').write_bytes(reply)
            self.queries.append(dict(t=t,used=min(280-t,12),packet=sha(raw),model_ns=1250000,
                                     native=sha(self.tape[t*28:(t+12)*28])))
            if not t:
                _,views = r.unpack(raw,self.text)
                self.screen = dict(rgb={k:sha(views[k+'_image'].tobytes()) for k in r.w.VIEWS})
        self.stats = dict(queries=self.queries,commands=sha(self.tape[:7840]),proposed=sha(self.tape),discarded=8)
        self.args = (self.root,self.text,self.screen,12,self.stats,self.tape[:7840])

    def test_transport(self):
        tx,actual = r.replay(*self.args)
        self.assertEqual(actual,self.tape[:7840])
        self.assertEqual(tx['routes']['alternate']['next_direct'],12)
        self.assertEqual(tx['routes']['delegate']['last']['used'],4)
        self.assertEqual(tx['routes']['direct']['proposed'],sha(self.tape))

    def test_camera(self):
        self.screen['rgb']['agentview'] = self.screen['rgb']['robot0_eye_in_hand']
        self.assertRaises(ValueError,r.inputs,*self.args)

    def test_unused_tail(self):
        end = self.root/'q276.reply'
        changed = json.loads(end.read_bytes())
        changed['chunk'][-1][-1] = .75
        end.write_bytes(json.dumps(changed).encode()+b'\n')
        self.assertRaises(ValueError,r.inputs,*self.args)

    def test_duplicated_typed_lookup(self):
        raw = (self.root/'q000.spent').read_bytes()
        (self.root/'q012.spent').write_bytes(raw)
        self.queries[1]['packet'] = sha(raw)
        self.assertRaisesRegex(ValueError,r'duplicate input',r.inputs,*self.args)

    def test_order_and_application(self):
        self.queries.reverse()
        self.assertRaises(ValueError,r.inputs,*self.args)
        self.queries.reverse()
        self.assertRaises(ValueError,r.inputs,*self.args[:-1],self.tape[:7839]+b'x')

    def test_changed_response(self):
        first = self.root/'q000.reply'
        first.write_bytes((self.root/'q012.reply').read_bytes())
        self.assertRaises(ValueError,r.inputs,*self.args)

    def test_spent_key(self):
        _,plan = p.design()
        p.fresh(self.root,plan)
        (self.root/plan['jobs'][-1]['key']).mkdir()
        self.assertRaises(ValueError,p.fresh,self.root,plan)


class Witness(unittest.TestCase):
    def test_refuse_inconsistent_claims(self):
        _,rows = p.frozen()
        data = p.read(p.HERE/'recorded.json')
        self.assertEqual(p.digest(data),p.PRIOR)
        summary = p.recount(rows,data)
        self.assertEqual(summary['tbd']['discarded'],32)
        self.assertEqual(summary['molmo']['takeovers'],14)
        for key,value in [('applied','1'*64),('proposed','f'*64),('returns',1),('next_direct',0)]:
            alternate = deepcopy(data)
            alternate[0]['transport']['routes']['alternate'][key] = value
            self.assertRaises(ValueError,p.recount,rows,alternate)
        self.assertRaises(ValueError,p.recount,rows,data[:-1])
        self.assertRaises(ValueError,p.recount,rows,list(reversed(data)))


if __name__=='__main__':
    unittest.main()
