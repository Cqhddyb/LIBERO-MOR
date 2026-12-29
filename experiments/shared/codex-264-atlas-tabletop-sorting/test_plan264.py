"""Offline checks for the four-table extension; no simulator or model required."""
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
import unittest

import plan264 as p


class Roster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.pin = p.locked()
        cls.jobs = cls.plan['jobs']
        cls.first = p.tables.SCENES[cls.jobs[0]['scene']]

    def test_complete_grid_and_pilot(self):
        self.assertEqual(self.pin,'2ffc5e122053b7ecbdd0842469f885de10cfbad9a45663f90fc13702922103ae')
        rooms = ['main','kitchen','living','study']
        self.assertEqual([j['scene'] for j in self.jobs[:4]],
                         ['two-bins--'+room+'--akita_black_bowl--porcelain_mug' for room in rooms])
        self.assertEqual(self.jobs[4:],sorted(self.jobs[4:],key=lambda j:j['scene']))
        self.assertEqual(Counter(j['scene'].split('--')[1] for j in self.jobs),{k:45 for k in rooms})
        by_goal = defaultdict(set)
        for j in self.jobs:
            self.assertEqual(len(j['tasks']),2)
            for t in j['tasks']:
                by_goal[t['semantic_id']].add(j['scene'].split('--')[1])
        self.assertEqual(len(by_goal),90)
        self.assertTrue(all(x==set(rooms) for x in by_goal.values()))

    def test_reuse_meanings_not_trials(self):
        old, exposure = p.reference()
        self.assertEqual(exposure,self.plan['prior_surfaces'])
        self.assertEqual(Counter(exposure.values()),{0:8,1:58,2:24})
        for k in ('start_id','seed','graph','physical_sha256','request_id','bddl_sha256'):
            rows = self.jobs if k in self.jobs[0] else [t for j in self.jobs for t in j['tasks']]
            values = {r[k] for r in rows}
            self.assertEqual(len(values),len(rows))
            self.assertTrue(values.isdisjoint(old[k]))
        self.assertEqual(set(exposure),{t['semantic_id'] for j in p.previous.locked()[0]['jobs'] for t in j['tasks']})

    def test_sampling_rectangle_and_identity(self):
        for j in self.jobs[:4]:
            s = p.tables.SCENES[j['scene']]
            a,text = s.compile(0,'ap-br')
            self.assertEqual(a['seed'],900000000+int(sha256(a['start_id'].encode()).hexdigest()[:7],16))
            self.assertEqual(a['destinations'],{'p':'wooden_tray','r':'basket'})
            self.assertNotIn('plate',text)
            self.assertIn('((-0.222 -0.118 -0.160 -0.056))' if s.arena=='main' else
                          '((-0.193 -0.089 -0.189 -0.085))',text)
            self.assertEqual(a['slots_mm']['basket'],[31,205])
            self.assertEqual(a['slots_mm']['wooden_tray'],[31,-205])

    def test_joint_reversal(self):
        a,b = (self.first.compile(0,k)[0] for k in ('ap-br','ar-bp'))
        for key in ('physical_sha256','start_id','slots_mm','seed'):
            self.assertEqual(a[key],b[key])
        self.assertNotEqual(a['bddl_sha256'],b['bddl_sha256'])
        self.assertEqual(a['instruction'],'put the black bowl in the wooden tray and the porcelain mug in the basket')
        self.assertEqual(b['predicates'],[['in','akita_black_bowl_1','basket_1_contain_region'],
                                         ['in','porcelain_mug_1','wooden_tray_1_contain_region']])

    def test_unregistered_or_corrupted(self):
        for room in ('floor','coffee_table','unknown'):
            self.assertRaises(ValueError,p.tables.TableSorting,room,self.first.a,self.first.b)
        for init,branch in [(1,'ap-br'),(False,'ar-bp'),(0,'ap'),(0,'ap-bp')]:
            self.assertRaises(ValueError,self.first.compile,init,branch)
        m,text = self.first.compile(0,'ap-br')
        for key,value in [('seed',m['seed']+1),('physical_sha256','0'*64),('goal','ar-bp'),('init',False)]:
            self.assertRaises(ValueError,p.check,self.first,'ap-br',dict(m,**{key:value}),text)
        other = deepcopy(m)
        other['slots_mm']['basket'][0] += 1
        self.assertRaises(ValueError,p.check,self.first,'ap-br',other,text)
        for before,after in [('wooden_tray_1_contain_region','basket_1_contain_region'),('-0.222','-0.221')]:
            changed = text.replace(before,after)
            mod = dict(m,bddl_sha256=p.sha(changed.encode()),physical_sha256=p.sha(changed.split('  (:language')[0].encode()))
            self.assertRaises(ValueError,p.check,self.first,'ap-br',mod,changed)

    def test_parser_attestation_is_not_physics(self):
        self.assertEqual(p.read(p.HERE/'native.json'),dict(plan=self.pin,parser=p.sha(p.PARSER.read_bytes().replace(b'\r\n',b'\n')),
            bddl='1.0.1',parsed=360,physical_trials=0,policy_calls=0))


if __name__ == '__main__':
    unittest.main()
