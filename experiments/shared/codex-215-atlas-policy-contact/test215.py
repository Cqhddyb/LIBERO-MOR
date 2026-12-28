import unittest

import card215 as card
from card215 import geometry as g

L = (1,[-.01,0.,0.],[1.,0.,0.])
R = (2,[.01,0.,0.],[-1.,0.,0.])
ALIGNED = (2,[-.01,.01,0.],[1.,0.,0.])
OTHER = (2,[-.01,.02,0.],[-1.,0.,0.])


def tick(*contacts,dz=0.):
    return g.sample(contacts,centre=[0.,0.,0.],dz=dz)


def evaluate(seq):
    return card.events(seq+[tick()]*(280-len(seq)))


class TestPolicyContact(unittest.TestCase):
    def test_plan(self):
        self.assertEqual(card.locked(),'c014d95eb4f7930ecbac3d6c3d8754f621d30a365bfd6749a93cb13ed880b156')
        rows = card.schedule()['jobs']
        self.assertEqual(len({r['request'] for r in rows}),160)
        for a,b in zip(rows[::2],rows[1::2],strict=True):
            for k in ('request','start','task','target'):
                self.assertEqual(a[k],b[k])
            self.assertNotEqual(a['key'],b['key'])
            self.assertEqual((a['policy'],b['policy']),tuple(card.SOURCES))

    def test_ladder(self):
        cases = [tick(L),tick(L,ALIGNED),tick(L,OTHER),tick(L,R),tick(L,R,dz=.03)]
        for x,name in zip(cases,card.TRACKS,strict=True):
            self.assertEqual(evaluate([x]*3)['stage'],name)
            self.assertEqual(evaluate([x]*2)['stage'],'no_B')

    def test_mixed(self):
        x = evaluate([tick(L,ALIGNED,R,dz=.04)]*3)
        self.assertTrue(x['mixed'] and x['raised_without_facing_lift'])
        self.assertFalse(x['facing'])
        x = evaluate([tick(L,ALIGNED,dz=.04)]*3+[tick(L,R)]*3)
        self.assertTrue(x['facing'] and x['raised_without_facing_lift'] and not x['facing_lift'])

    def test_separated(self):
        x = tick(L,R,dz=.04)
        self.assertEqual(evaluate([x]*3+[tick()]*2+[x]*4)['grips'],[3])
        self.assertEqual(evaluate([x]*3+[tick()]*3+[x]*4)['grips'],[3,9])
        self.assertIsNone(evaluate([])['touch'])
        self.assertEqual(evaluate([tick(),tick(L)])['touch'],2)

    def test_pairs(self):
        a,b = card.SOURCES
        r = dict(request='one',start=1,target='cup',**dict.fromkeys(card.LABELS,False))
        left = dict(r,policy=a,**evaluate([tick(L,R)]*5))
        right = dict(r,policy=b,**evaluate([tick(L)]*5))
        self.assertEqual(card.paired([left,right])['bilateral']['Molmo_only'],1)
        for rows in ([left,right]*2,[right,left],[left,dict(right,start=2)],[left], [left,dict(right,request='other')]):
            with self.assertRaises(ValueError):
                card.paired(rows)

    def test_archived_pilot(self):
        docs = card.read(card.HERE/'pilot.json.gz','1da2f007d20302c9da40740fb1e19833ae4334fbe8986d020274914044e43390')
        result = card.report(docs,True)
        self.assertEqual(card.sha(card.encode(result)),'16c318fe9b6d010b879d5b713b04b28b33f218f741d208fdc8337f2ab390e85c')
        self.assertTrue(any(r['strict'] and r['raised_without_facing_lift'] for r in result['rows']))
        with self.assertRaises(ValueError):
            card.report(docs[::-1],True)
        with self.assertRaises(ValueError):
            card.report(docs,False)
        docs[0]['samples'][0][1] = 1
        with self.assertRaises(ValueError):
            card.report(docs,True)

    def test_full_recount(self):
        panel = card.checked_panel()
        self.assertEqual(panel['receipts'],'20a380581b5eef8ce917a538a74d81b91e49963ea8555bb7a17fdc9c3fc22c2e')
        self.assertEqual(panel['paired']['strict'],dict(neither=129,TBD_only=12,Molmo_only=16,both=3))
        self.assertEqual(card.mismatch(panel['rows']),dict(
            strict_without_L=dict(tapes=20,requests=18,starts=12),
            L_without_strict=dict(tapes=43,requests=40,starts=23)))
        self.assertEqual({r['target'] for r in panel['rows'] if r['strict'] and not r['facing_lift']},
                         {'akita_black_bowl','porcelain_mug','red_coffee_mug'})
        for model,values in panel['policies'].items():
            self.assertEqual(sum(x['n'] for x in values['target'].values()),160)
            self.assertEqual([x['n'] for x in values['room'].values()],[80,80])
            self.assertEqual(values['all']['stages']['L']['strict'],7)
        self.assertEqual(sum(r['strict'] != r['tolerant'] for r in panel['rows']),2)

    def test_seal(self):
        docs = card.evidence()
        docs[8]['observation'] = docs[0]['observation']
        with self.assertRaises(ValueError):
            card.report(docs,False)
        with self.assertRaises(ValueError):
            card.read(card.HERE/'rest.json.gz',card.PILOT)

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            card.report([],False)
        with self.assertRaises(ValueError):
            card.events([tick()]*279)
        with self.assertRaises(ValueError):
            card.events([g.sample([L,R],centre=[0.,0.,0.],dz=0.,direction=1)]*280)


if __name__ == '__main__':
    unittest.main()
