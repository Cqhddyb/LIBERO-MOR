from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import read372 as a
import run372 as host


class Panel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = a.fit()
        cls.p = a.plan()

    def test_unissued(self):
        pilot,tail = (a.cells(self.p,phase) for phase in a.PHASES)
        self.assertEqual([len(pilot),len(tail)],[16,104])
        self.assertEqual(len({c['key'] for c in pilot+tail}),120)
        for batch in pilot,tail:
            for k in range(0,len(batch),4):
                four = batch[k:k+4]
                self.assertEqual(tuple(c['mode'] for c in four),a.MODES)
                self.assertEqual(len({(c['lane'],c['index'],c['role']) for c in four}),1)
        self.assertRaises(ValueError,a.recount,self.p,'pilot',[])
        self.assertRaises(ValueError,a.cells,self.p,'leftovers')

    def test_matched_dose(self):
        for x,b in [(-208465,0),(-298465,1)]:
            for slot in range(16):
                group = [a.route_record(mode,slot,x,self.result) for mode in a.MODES]
                self.assertEqual([r['branch'] for r in group],[b,2,b,2])
                self.assertEqual([r['observed_um'] for r in group],[x,None,x,None])
                self.assertEqual([r['changed'] for r in group],[[],[],*([list(range(90,190))]*2)])
                self.assertEqual(len({r['written'] for r in group}),4)
                self.assertEqual([r['proposal'] for r in group[:2]],[r['proposal'] for r in group[2:]])

    @staticmethod
    def sample():
        return [dict(x_um=1,route=dict(proposal=n%2),step=dict(prefix=n%2,states90=n%2,state91=n),
                     motion=dict(start=3,commands=n,signals=[n%2]*90+[n]*190)) for n in range(4)]

    def test_crossed_before_after(self):
        rows = self.sample()
        self.assertEqual(a.paired(rows),[True,True])
        rows[2]['step']['state91']=0
        self.assertEqual(a.paired(rows),[False,True])  # physical change is measured, never assumed
        for key,field in [('step','prefix'),('step','states90'),('route','proposal'),('motion','start')]:
            rows = self.sample()
            rows[2][key][field] = 66
            self.assertRaises(ValueError,a.paired,rows)
        rows = self.sample()
        rows[3]['motion']['signals'][89] = 9
        self.assertRaises(ValueError,a.paired,rows)
        self.assertRaises(ValueError,a.paired,rows[:3])

    def test_witness(self):
        original = lambda u: None
        bot = SimpleNamespace(step=original)
        m = SimpleNamespace(env=SimpleNamespace(env=bot),state=lambda:'ok')
        u = SimpleNamespace(tobytes=lambda:b'x'*28)
        with host.witness(m) as record:
            for _ in range(280):
                bot.step(u)
        self.assertIs(bot.step,original)
        self.assertEqual(record['prefix'],a.sha(b'x'*(90*28)))
        self.assertEqual(record['states90'],a.pin(['ok']*90))
        with self.assertRaisesRegex(ValueError,'incomplete'):
            with host.witness(m):
                bot.step(u)
        self.assertIs(bot.step,original)
        bot.step = lambda u:setattr(u,'tobytes',lambda:b'y'*28)
        with self.assertRaisesRegex(ValueError,'changed bytes'):
            with host.witness(m):
                bot.step(u)

    def test_fabricated_record(self):
        c = self.p['cells'][0]
        x = -208465
        route = a.route_record(c['mode'],c['slot'],x,self.result)
        motion = dict(a.source()[c['index']]['arms'][0]['motion'],key=c['key'],commands=route['written'])
        r = dict(key=c['key'],motion=motion,x_um=x,route=route,wall_ns=100,replay_ns=200,
                 step=dict(sent=motion['commands'],prefix='b'*64,states90='c'*64,state91='d'*64))
        r['replayed']=a.receipt(r)
        a.score(r,c,self.result)  # synthetic projection only; cannot certify physical provenance
        for k,bad in [('replayed','0'*64),('wall_ns',a.task.WALL_NS),('route',dict(route,observed_um=None)),
                      ('key',self.p['cells'][1]['key']),('step',dict(r['step'],sent='f'*64))]:
            self.assertRaises(ValueError,a.score,dict(r,**{k:bad}),c,self.result)


if __name__=='__main__':
    unittest.main()
