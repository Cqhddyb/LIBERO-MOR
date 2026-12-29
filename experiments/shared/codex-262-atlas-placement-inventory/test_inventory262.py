"""Unit, overlap and refusal controls. No native evidence or GPU required."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import inventory262 as inv
from vla_diag_atlas_inventory import Inventory, coverage, subset, units


class Tests(unittest.TestCase):
    def setUp(self):
        self.x = Inventory()
        self.scene = inv.CAT.base.SCENES['main--alphabet_soup--butter']
        self.a = self.scene.compile(0,'ap')[0]
        self.b = self.scene.compile(1,'ap')[0]
        self.i = dict(policy='a'*40,adapter='b'*64,reset_seed=1)
        self.id = self.x.add(self.a,self.scene.objects,'one')

    def test_pilot(self):
        self.assertEqual(inv.small_inputs(),dict(workspaces=3,graphs=4,starts=5,scene_tasks=6,
                         semantics=5,requests=7,goals_by_number_of_workspaces={'1':4,'2':1}))

    def test_overlap(self):
        self.x.add(self.a,self.scene.objects,'second frame')
        self.assertEqual(len(self.x.tasks),1)
        with self.assertRaises(ValueError):
            self.x.add(self.a,self.scene.objects,'one')

    def test_aliased_input(self):
        for key in ('request_id','scene_id','start_id','scene_task_id','instruction','physical_sha256'):
            with self.subTest(key=key),self.assertRaises(ValueError):
                self.x.add(dict(self.a,**{key:'different'}),self.scene.objects,'two')

    def test_grounding(self):
        with self.assertRaises(ValueError):
            self.x.add(dict(self.b,predicates=[['in','butter_1','basket_1_contain_region']]),self.scene.objects,'two')
        with self.assertRaises(ValueError):
            self.x.add(dict(self.b,seed=True),self.scene.objects,'two')

    def test_same_semantic_not_same_request(self):
        other = self.x.add(self.b,self.scene.objects,'one')
        self.x.record(self.id,'m',self.i,'a')
        self.x.record(other,'n',dict(self.i,policy='e'*40),'b')
        d = coverage(self.x.rows(),self.x.profiles)
        self.assertEqual(d['union']['semantics'],1)
        self.assertEqual(d['union']['requests'],2)
        self.assertEqual(d['same_request']['m+n']['semantics'],0)

    def test_partial_never_promoted(self):
        self.x.record(self.id,'m',self.i,'one',partial=True)
        self.assertEqual(coverage(self.x.rows(),self.x.profiles)['model_requests'],0)
        self.assertEqual(coverage(self.x.rows(),self.x.profiles,include_partial=True)['model_requests'],1)
        with self.assertRaises(ValueError):
            self.x.record(self.id,'m',self.i,'two')
        with self.assertRaises(ValueError):
            self.x.exclude(self.id)

    def test_profile_drift(self):
        other = self.x.add(self.b,self.scene.objects,'one')
        self.x.record(self.id,'m',self.i,'one')
        with self.assertRaises(ValueError):
            self.x.record(other,'m',dict(self.i,reset_seed=2),'two')
        with self.assertRaises(ValueError):
            self.x.record(other,'alias',self.i,'two')

    def test_subset(self):
        for req in ([],[self.id]*2,['unknown'],self.id,[False]):
            with self.assertRaises(ValueError):
                subset(self.x.rows(),req)
        self.assertEqual(subset(self.x.rows(),[self.id]),units(self.x.rows()))
        self.x.exclude(self.id)
        with self.assertRaises(ValueError):
            subset(self.x.rows(),[self.id])
        with self.assertRaises(ValueError):
            self.x.record(self.id,'m',self.i,'one')


if __name__ == '__main__':
    unittest.main()
