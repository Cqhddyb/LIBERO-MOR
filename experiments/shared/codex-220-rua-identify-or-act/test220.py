import unittest
import card220 as c


class Cross(unittest.TestCase):
    def test_no_repeat(self):
        record,qs=c.frozen()
        plan=record['plan']
        self.assertEqual(set(c.archived()),{k for k,q in qs.items() if q['kind']!=-1})
        self.assertTrue(set(c.archived()).isdisjoint(plan['pilot']['2b']+plan['rest']['2b']))
        self.assertEqual(set(plan['pilot']['8b']+plan['rest']['8b']),set(qs))
        self.assertEqual(len(set(record['packets'].values())),192)

    def test_pinned(self):
        self.assertEqual(c.pin(c.frozen()[0]),'9c56563d21894325eceda42066f172c7134dc40f72bc4e78c5c9a554785f54f2')
        self.assertEqual(c.worker.profile('2b')['model'],c.source.locked()['worker']['model'])

    def test_packet(self):
        rgb=b'x'*c.bank.SIZE+b'y'*c.bank.SIZE
        for stage,text in [(2,c.worker.ASK),(3,c.bank.panel.question(0))]:
            s,k,t,views=c.worker.unpack(c.wire.payload(text,rgb)[:-1])
            self.assertEqual((stage,text),(s,t))
            self.assertEqual(k,c.api.identity(text,[c.sha(v) for v in c.bank.pair(rgb)]))
            self.assertEqual(views.tobytes(),rgb)
        with self.assertRaises(ValueError):
            c.worker.unpack(c.wire.payload('hidden skill',rgb)[:-1])

    def test_joint(self):
        groups=[[dict(all=True,identify=i,match=a,contact=i,opportunity=a)] for i in (True,False) for a in (True,False)]
        self.assertEqual(c.joint(groups)['all'],dict(n=4,both=1,report_only=1,actions_only=1,neither=1))
        self.assertEqual(c.joint(groups)['contact']['n'],2)

    def test_ideal_and_constant(self):
        values={}
        for key,q in c.schedule()[1].items():
            g=q['pair']%4
            values[key]=c.worker.NAMES[g//2] if q['kind']<0 else c.bank.panel.intent(g,q['kind'])
        good=c.summarize(values)
        self.assertEqual(good['paired']['all']['both'],32)
        self.assertEqual(good['paired']['opportunity']['both'],20)
        self.assertEqual(good['mirrored']['all']['both'],16)
        values.update(c.archived())
        self.assertEqual(c.summarize(values)['paired']['all']['report_only'],32)
        values.pop(next(iter(values)))
        with self.assertRaises(ValueError):
            c.summarize(values)

    def test_reject(self):
        with self.assertRaises(ValueError):
            c.pilot({})
        with self.assertRaises(ValueError):
            c.summarize(dict.fromkeys(c.schedule()[1],'CAN'))


if __name__=='__main__':
    unittest.main()
