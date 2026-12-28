import unittest
from copy import deepcopy

import card213 as card
from card213 import encode, job, sha, slide


def signal(g=0):
    j, sign = slide.GOALS[g]
    rows = []
    for t in range(1, 281):
        row = [0]*16
        row[4*j] = sign*max(0, min(100, t-100))*1000
        row[14] = 7
        if 100 <= t <= 200:
            row[12:14] = [1 << j, 1 << (2*j)]
        rows.append(row)
    return rows


class SlideTest(unittest.TestCase):
    def test_design(self):
        self.assertEqual(card.locked(), '10d6c754231367acca977356a7579baeb5323d11091ee357acd9cd6e09904abd')
        for i in range(24):
            group = [job(i, a) for a in card.ARMS]
            self.assertEqual(1, len({s.split('(:language')[0] for _,s in group}))
            self.assertEqual(4, len({d['bddl'] for d,s in group}))
            self.assertEqual(5, len({d['key'] for d,s in group}))
            for j,s in group:
                self.assertNotIn('libero_object', s)
                self.assertEqual(213000+i, j['seed'])
                self.assertEqual(sha(s.encode()), j['bddl'])
        for i,a in ((-1,0),(24,0),(True,0),(1,True),(1,-2),(1,4)):
            with self.assertRaises(ValueError):
                job(i,a)

    def test_directions(self):
        for g in range(4):
            r = signal(g)
            self.assertEqual([slide.score(r,i)['strict'] for i in range(4)], [i==g for i in range(4)])
            x = slide.score(r,g)
            self.assertEqual((x['first_zone'],x['first_window'],x['nominal20']), (170,220,False))
            self.assertTrue(x['contact_across_return'])

    def test_endpoint_alone(self):
        r = signal()
        for row in r:
            row[12:14] = [0,0]
            row[-1] = 1
        x = slide.score(r,0)
        self.assertTrue(x['terminal'] and x['nominal20'] and not x['tolerant'])
        r[220][12:14] = [1,2]
        self.assertFalse(slide.score(r,0)['pushed'])

    def test_brush(self):
        r = signal()
        r[50][12] = 4
        r[50][8] = 10000
        r[50][11] = 10000
        x = slide.score(r,0)
        self.assertTrue(x['tolerant'] and not x['strict'])
        r[50][9] = 1
        self.assertFalse(slide.score(r,0)['tolerant'])

    def test_limits(self):
        r = signal(2)
        for k,v in ((6,5000),(7,10000),(11,10000)):
            t = deepcopy(r)
            t[115][k] = v
            self.assertTrue(slide.score(t,2)['strict'])
            t[115][k] += 1
            self.assertFalse(slide.score(t,2)['tolerant'])
        for k,v in ((14,5),(13,12)):
            t = deepcopy(r)
            t[123][k] = t[124][k] = v
            self.assertTrue(slide.score(t,2)['strict'])
            t[125][k] = v
            self.assertFalse(slide.score(t,2)['tolerant'])

    def test_loss(self):
        for k,v in ((0,69999),(1,30001),(12,4),(14,6)):
            r = signal()
            r[-1][k] = v
            x = slide.score(r,0)
            self.assertTrue(x['window_lost'] and not x['terminal'])
            self.assertEqual(x['zone_lost'], k in (0,1))

    def test_reject(self):
        for k,v in ((12,0),(13,64),(14,True),(15,16),(1,0.1),(3,-1)):
            r = signal()
            r[149][k] = v
            with self.assertRaises(ValueError):
                slide.score(r,0)
        with self.assertRaises(ValueError):
            slide.score(signal()[:-1],0)

    def test_archived_pilot(self):
        doc = card.read(card.HERE/'pilot.json.gz', 'ef449dc6cb658995715b525b643202313a2fc90f3752d39ceea26dd91b5795f1')
        result = card.report([doc], True)
        self.assertEqual(sha(encode(result)), '84e7d9a10e3f6d47d4fb88ccc478f8537d28d101d106cd30061e50c8335957c1')
        self.assertFalse(result['pilot_passed'])
        self.assertEqual(result['counts']['contact_across_return'], 4)
        self.assertEqual(result['counts']['terminal'], 4)
        self.assertEqual(result['counts']['strict'], 0)
        with self.assertRaises(ValueError):
            card.report([doc], False)

    def test_receipt(self):
        start = dict(reset='f'*64, surface=True, shift_um=5000, angle_mdeg=5000, contact=False, initial_zone=False)
        m = dict(reset=start['reset'], states='c'*64, commands='b'*64, signals=signal(), sim_us=14000000)
        grant = dict(start=130, limit=150, end=150, remaining=130, reason='completed', returned=True, physical_can_act=True)
        d = dict(key=job(0,0)[0]['key'], motion=m, replayed=sha(encode(m)), direct_ns=10,
                 hybrid_ns=11, stale_rejected=True, grant=grant)
        self.assertTrue(card.screen(start) and card.check_arm(0,0,start,d)['strict'])
        self.assertFalse(card.screen(dict(start, surface=False)))
        for bad in (dict(d, stale_rejected=1), dict(d, grant=dict(grant, remaining=131)),
                    dict(d, replayed='c'*64), dict(d, direct_ns=slide.WALL_NS), dict(d, hybrid_ns=True)):
            with self.assertRaises(ValueError):
                card.check_arm(0,0,start,bad)
        with self.assertRaises(ValueError):
            card.check_arm(0,1,start,d)


if __name__ == '__main__':
    unittest.main()
