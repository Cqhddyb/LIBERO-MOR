"""Metamorphic checks for the public six-request scorer and the registered join."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import card172 as card
from inputs172 import EXAMPLE, example, components as c
from plan172 import HERE, RESPONSE, base, read


class ComponentScorer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec,cls.data = example()

    def test_one_start_two_assignments_no_artificial_opportunity(self):
        a = c.score(self.spec,EXAMPLE,self.data)
        self.assertEqual(a['measured'],6)
        scores = a['scores']['by_layer']['matched']
        self.assertEqual((scores['starts'],scores['sentences']),(1,2))
        self.assertEqual(scores['local'],dict(both=0,only_single=0,only_joint=0,neither=4))
        self.assertIsNone(scores['strata']['strict'][2]['joint_pass']['rate'])
        shuffled = deepcopy(self.data)
        shuffled['rows'].reverse()
        self.assertEqual(c.score(self.spec,EXAMPLE,shuffled),a)
        omitted = shuffled['rows'].pop()['result']['key']
        missing = c.score(self.spec,EXAMPLE,shuffled)
        self.assertEqual(missing['missing'],[omitted])
        self.assertIsNone(missing['scores'])

    def test_physics_identity_reset_and_cadence(self):
        for k in ('camera','handover','trace','profile','duplicate','mixed','time','cadence','replay','target','endpoint'):
            d = deepcopy(self.data)
            row = d['rows'][0]
            r = row['result']
            if k=='camera': row['proof']['rgb']['robot0_eye_in_hand']='a'*64
            if k in ('handover','trace','profile'): row['proof'][k]=None
            if k=='duplicate': d['rows'].append(d['rows'][1])
            if k=='mixed': r['key']='b'*64
            if k=='time': r['online']['clock']['full']['wall_s']=0
            if k=='cadence': r['online']['query_ticks'].pop()
            if k=='replay': r['replay']='f'*64
            if k=='target':
                r['physical']['process']['stable_grips']={'other':[]}
                r['replay']=c.digest(r['physical'])
            if k=='endpoint':
                r['physical']['endpoint']['window'][0]='3'*10
                r['replay']=c.digest(r['physical'])
            with self.assertRaises(ValueError,msg=k):
                c.score(self.spec,EXAMPLE,d)
        changed = deepcopy(self.spec)
        changed['identity']['reset_seed'] += 1
        with self.assertRaises(ValueError): c.score(changed,EXAMPLE,self.data)
        changed['starts'] *= 2
        with self.assertRaises(ValueError): c.index(changed,c.digest(changed))

    def test_profile_exclusions_do_not_change_joint_assignment(self):
        plan,data = deepcopy((self.spec,self.data))
        profiles = plan['starts'][0]['profiles']
        profiles['ap'],profiles['ar'] = None,'a'*64
        for r in data['rows']:
            r['proof']['profile']=profiles[r['result']['goal']]
        data['plan_sha256']=pin=c.digest(plan)
        by_layer = c.score(plan,pin,data)['scores']['by_layer']
        self.assertEqual([by_layer[k]['sentences'] for k in c.LAYERS],[0,1,1])
        self.assertIsNone(by_layer['matched']['strata']['strict'][0]['joint_pass']['rate'])
        self.assertEqual(c.layer([None,RESPONSE,'a'*64]),'unknown')

    def test_reversed_sentence_and_conflicting_per_item_readouts(self):
        # Synthetic arithmetic only. A and B are swapped by destination, not by index in a file.
        vals = {g:dict.fromkeys(c.MEASURES,g in ('ar','bp')) for g in c.ATOMS}
        for goal in c.GOALS:
            vals[goal] = dict.fromkeys(c.MEASURES,False)
            vals[goal]['progress'] = dict(terminal={g:g in ('ap','ar') for g in c.ATOMS},
                                          separate_only=goal=='ar-bp',joint_local=False)
        scene = self.spec['starts'][0]['scene']
        rows = [c.compare(scene,0,g,vals,dict.fromkeys(vals,RESPONSE)) for g in c.GOALS]
        test = c.summarize(rows)
        self.assertEqual(test['local'],dict(both=1,only_single=1,only_joint=1,neither=1))
        self.assertEqual(test['strata']['strict'][2]['retained_local'],[0,1,0])
        self.assertEqual(test['strata']['strict'][2]['joint_pass'],dict(n=0,d=1,rate=0.0))
        self.assertIsNone(test['strata']['strict'][1]['joint_pass']['rate'])
        self.assertEqual(test['ever_separate_only']['n'],1)

    def test_export_never_overwrites(self):
        with TemporaryDirectory() as root:
            out = Path(root)/'first'
            card.export(out,self.spec,self.data)
            p,d = read(out/'plan.json'),read(out/'results.json')
            self.assertTrue(c.score(p,EXAMPLE,d)['complete'])
            with self.assertRaises(FileExistsError): card.export(out,p,d)

    def test_historical_join_and_full_publication(self):
        result = card.recount()
        self.assertEqual(result['component_requests'],218+result['measured'])
        if result['complete']:
            self.assertEqual(result['scores']['coverage']['either']['requests'],590)
            self.assertEqual(result['scores']['comparison']['by_layer']['matched']['sentences'],162)
            self.assertEqual(result['scores']['new_singles']['all']['steps'],316*base.TICKS)
            self.assertEqual(result,read(HERE/'card.json'))
        else:
            self.assertIsNone(result['scores'])
            self.assertFalse((HERE/'card.json').exists())
