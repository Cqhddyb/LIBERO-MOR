import unittest

import card214 as card
from card214 import geometry as g

X = [1.,0.,0.]
NEG = [-1.,0.,0.]
LEFT = (1,[-.01,0,0],X)
RIGHT = (2,[.02,0,0],NEG)
SECOND = (2,[-.01,.01,0],X)


def sample(*contacts, direction=None, dz=0.):
    return g.sample(contacts,centre=[0,0,0],dz=dz,direction=direction)


class TestContact(unittest.TestCase):
    def test_roster(self):
        self.assertEqual(card.locked(),'e02f885c5ede19d56ca318f1513cb5de6de578e7a281abf7a33cfa80782a31f0')
        jobs = card.schedule()['jobs']
        self.assertEqual([j['index'] for j in jobs[:3]],[-1,0,64])
        self.assertEqual(len({j['observation'] for j in jobs}),45)
        self.assertEqual(sum(j['direction'] is not None for j in jobs),4)
        with self.assertRaises(ValueError):
            card.report([],True)

    def test_archived_pilot(self):
        docs = card.read(card.HERE/'pilot.json.gz','a52147edaa8b0ce4001c46988a0039378401e6fe30aaea2e1c558ceb9b675ad8')
        v = card.report(docs,True)
        self.assertEqual(card.sha(card.encode(v)),'f3aa4313eaf2da1f476ec8f32d438535f35e9353f6505bda8ecbbe06e37bb514')
        with self.assertRaises(ValueError):
            card.report(docs,False)
        with self.assertRaises(ValueError):
            card.report(docs[::-1],True)
        docs[1]['samples'][10][0] += 1
        with self.assertRaises(ValueError):
            card.report(docs,True)

    def test_archived_panel(self):
        full = card.checked_panel()
        self.assertEqual(full['decisions'],0)
        self.assertEqual(full['pushes']['both_same_side'],4)
        self.assertEqual(full['pushes']['ticks']['facing'],0)
        self.assertEqual(full['carry']['ticks']['facing'],5560)
        self.assertEqual(full['carry']['three']['facing_lift'],40)
        self.assertNotIn('same_side',full['carry']['ticks'])
        self.assertEqual(full['idle']['ticks']['none'],280)

    def test_same(self):
        push = sample(LEFT,SECOND,direction=1)
        self.assertEqual(g.classify(push,directed=True), ('aligned',False,True))
        self.assertEqual(sample(SECOND,LEFT,direction=1),push)
        wrong = sample(LEFT,SECOND,direction=-1)
        self.assertEqual(g.classify(wrong,directed=True),('aligned',False,False))
        self.assertEqual(g.classify(sample(LEFT,SECOND),directed=False),('aligned',False,None))

    def test_facing(self):
        self.assertEqual(g.classify(sample(LEFT,RIGHT),directed=False),('opposed',True,None))
        outward = sample((1,LEFT[1],NEG),(2,RIGHT[1],X))
        self.assertEqual(g.classify(outward,directed=False),('opposed',False,None))
        short = sample(LEFT,(2,[-.009001,0.,0.],NEG))
        self.assertFalse(g.classify(short,directed=False)[1])
        self.assertFalse(g.classify(sample(LEFT,(2,LEFT[1],NEG)),directed=False)[1])

    def test_every_point(self):
        mixed = sample(LEFT,SECOND,RIGHT,direction=1)
        self.assertEqual(g.classify(mixed,directed=True),('mixed',False,False))
        self.assertEqual(mixed[3:5],[-1000000,1000000])
        off = sample(LEFT,SECOND,(1,[0.,0.,0.],X),direction=1)
        self.assertEqual(g.classify(off,directed=True),('aligned',False,False))

    def test_boundaries(self):
        pair = sample(LEFT,RIGHT,dz=.03)
        pair[4],pair[5],pair[6] = -500000,1000,500000
        self.assertTrue(g.classify(pair,directed=False)[1])
        pair[4] += 1
        self.assertEqual(g.classify(pair,directed=False)[0],'mixed')
        pair[3:5] = [500000,500000]
        pair[-2:] = [1000,500000]
        self.assertTrue(g.classify(pair,directed=True)[2])

    def test_streak(self):
        high = sample(LEFT,RIGHT,dz=.03)
        low = sample(LEFT,RIGHT,dz=.029999)
        rows = [sample(),high,high,sample(LEFT),high,low,high,high,high]
        v = g.summarize(rows,directed=False,cut=3)
        self.assertEqual(v['first3']['facing'],7)
        self.assertEqual(v['first3']['facing_lift'],9)
        self.assertEqual(v['boundary'],[['opposed',True,None],['left',False,None]])
        self.assertNotIn('same_side',v['ticks'])

    def test_bad(self):
        for p in [(3,NEG,X),(True,NEG,X),(1,NEG,[0.,0.,0.]),(1,[float('nan'),1,1],X)]:
            with self.assertRaises(ValueError):
                sample(p)
        for row in [[0,0,0],sample(LEFT,RIGHT,direction=1),[0,0,1,1,2,3,None,None,None],
                    [0,1,1,1,0,1,2,None,None]]:
            with self.assertRaises(ValueError):
                g.classify(row,directed=False)
        with self.assertRaises(ValueError):
            sample(LEFT,RIGHT,direction=True)

    def test_event_card(self):
        d = g.example()
        result = g.event_card(d)
        self.assertEqual(result['first3']['bilateral'],4)
        self.assertEqual(result['first3']['same_side'],4)
        self.assertIsNone(result['first3']['opposed'])
        self.assertNotIn('success',result)
        for bad in (dict(d,direction=None),dict(d,horizon=5),dict(d,handover=6),dict(d,success=True),
                    dict(d,samples=d['samples'][1:]+[d['samples'][1]])):
            with self.assertRaises(ValueError):
                g.event_card(bad)

    def test_contact_reader(self):
        from types import SimpleNamespace as NS
        def hit(a,b,pos,n):
            return NS(geom=[a,b],pos=pos,frame=n+[0.]*6)
        contact = [hit(4,5,LEFT[1],X),hit(5,6,RIGHT[1],X),hit(6,10,RIGHT[1],X),hit(4,5,LEFT[1],NEG)]
        data = NS(ncon=3,contact=contact)
        args = dict(centre=[0.,0.,0.],dz=0.,target_geoms=[5],left_geoms=[4],right_geoms=[6])
        self.assertEqual(g.from_mujoco(data,**args),sample(LEFT,RIGHT))
        for ids in ([],[4,5],[4,6],[4,4],[True]):
            with self.assertRaises(ValueError):
                g.from_mujoco(data,**dict(args,left_geoms=ids))

    def test_real_event_interface(self):
        for k,doc in enumerate(card.read(card.HERE/'pilot.json.gz')):
            record = card.check(k,doc)
            packet = dict(schema=g.VERSION,direction=card.parents()[k][0]['direction'],horizon=280,
                          handover=150,samples=[[i,r] for i,r in enumerate(doc['samples'],1)])
            out = g.event_card(packet)
            for key in ('boundary','first3','ticks','peak_um'):
                self.assertEqual(record[key],out[key])


    def test_signed_order(self):
        import run214
        a = [[0.,0.,0.],0.,[[1,1,LEFT[1],X],[2,-1,RIGHT[1],X]]]
        self.assertEqual(run214.reduce_points(a,None),sample(LEFT,RIGHT))
        a[-1][0][1] = 0
        with self.assertRaises(ValueError):
            run214.reduce_points(a,None)


if __name__ == '__main__':
    unittest.main()
