from copy import deepcopy
import unittest

import card196 as c


class PairedEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot = c.read(c.HERE/'pilot.json')
        cls.events = [c.p.check(i,row) for i,row in enumerate(cls.pilot)]

    def test_require_all_controls(self):
        doc = c.collect({-1:self.pilot})
        self.assertEqual(doc['pending'],list(range(2,22)))
        self.assertIsNone(doc['scores'])
        self.assertRaises(ValueError,c.collect,{-1:self.pilot,0:self.pilot})
        self.assertRaises(ValueError,c.collect,{-1:self.pilot[::-1]})

    def test_placement_is_not_a_joint_success(self):
        x = c.summary(self.events)
        self.assertEqual(x['retained'],dict(both=0,only_active=0,only_hold=2,neither=0))
        self.assertEqual(x['active']['lost_without_contact'],1)
        self.assertEqual(x['hold']['counts']['uninterrupted'],2)
        self.assertEqual(x['hold']['counts']['strict'],0)

    def test_eligibility_and_recovery(self):
        values = deepcopy(self.events)
        values[0]['active'].update(first_final=True,uninterrupted=False)
        values[1]['hold']['first_local'] = False
        self.assertRaises(ValueError,c.summary,values)
        values[1]['active']['first_local'] = False
        x = c.summary(values)
        self.assertEqual((x['eligible'],x['n'],x['active']['lost']),(1,2,0))
        self.assertEqual((x['retained']['both'],x['continuous']['both']),(1,0))

    def test_matched_at_each_tick(self):
        for loc in ('state','grip','contact','grant','wall','wrong_arm'):
            row = deepcopy(self.pilot[0])
            if loc=='state': row['prefix']['end'] = 'b'*64
            if loc=='grip': row['wire']['held_grip'] = 'c'*64
            if loc=='contact':
                for a in ('ap','ar'):
                    trace = row['physical']['dual']['atoms'][a]
                    row['physical']['dual']['atoms'][a] = str(int(trace[0])^4)+trace[1:]
                row['replay'] = c.sha(c.encode(row['physical']))
            if loc=='grant': row['wire']['direct_blocks'] = 27
            if loc=='wall': row['wire']['elapsed_ns'] = c.p.host.WALL_NS
            if loc=='wrong_arm': row['ticket'] = self.pilot[1]['ticket']
            with self.subTest(loc=loc),self.assertRaises(ValueError):
                c.p.check(0,row)
