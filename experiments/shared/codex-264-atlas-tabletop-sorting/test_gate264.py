"""Negative controls and static XML checks for the paired table gate."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

import numpy as np

import gate264 as gate
from gate264 import p


def fake(i):
    s = gate.scene(i)
    body,z,offset,base,cam = gate.WORLD[s.arena]
    frame = dict(body=body,tops=[z]*(5 if i==2 else 1),offset=offset.copy(),base=base+[0.],
                 camera=cam.copy(),rotation=np.eye(3).ravel().tolist())
    state = dict(mm=5.,degrees=5.,moving=[],off_surface=[],contact=[],true_predicates=[],trace='4'*64,end='9'*64)
    x = dict(state=state,initial='1'*64,frame=frame,support=[list(range(5)) for _ in range(11)],robot_contacts=[],
             hits=[12]*4+[0],slot_mm=[35.]*5,drift_mm=[25.]*5,tilt_deg=[20.]*5,not_nearest=[])
    return dict(ticket=deepcopy(gate.ticket(i)),branches=[x,deepcopy(x)])


class Gate(unittest.TestCase):
    def test_axis_rotations_in_native_assets(self):
        # Read the two static meshes' collision boxes only, without initializing MuJoCo.
        for name,body,top,n in [('living_room_tabletop','living_room_table_col',.43676,5),
                                ('study','study_table',.88513,1)]:
            path = p.old.ROOT/f'libero/libero/assets/scenes/libero_{name}_base_style.xml'
            tree = ET.parse(path)
            b = tree.find(f".//body[@name='{body}']")
            count = 0
            for geom in b.findall('geom'):
                if geom.get('type')!='box' or geom.get('group')!='0':
                    continue
                q = np.fromstring(geom.get('quat'),sep=' ')
                w,x,y,z = q/np.linalg.norm(q)
                r = [[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
                     [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
                     [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]]
                height = gate.flat_top(np.fromstring(geom.get('pos'),sep=' '),r,np.fromstring(geom.get('size'),sep=' '))
                count += int(height is not None and abs(height-top)<1e-6)
            self.assertEqual(count,n)
        a = 1/np.sqrt(2)
        self.assertIsNone(gate.flat_top([0.,0.,0.],[[1,0,0],[0,a,-a],[0,a,a]],[1.,1.,1.]))

    def test_only_named_body_top_contacts(self):
        def c(a,b,n,z=.9):
            return SimpleNamespace(geom=(a,b),pos=(0.,0.,z),frame=(0.,0.,n))
        contacts = [c(6,0,1),c(1,6,-1),c(6,2,0),c(6,3,-1),c(6,4,1,.86),c(7,3,1),c(5,4,-1)]
        self.assertEqual(gate.contacts(contacts,[0,1,2,3,4,5,-1,-1],{6:.9}),([0,1],{4}))

    def test_windows_and_reversal(self):
        for i in range(4):
            self.assertEqual(gate.inspect(fake(i)),[])
        r = fake(2)
        r['branches'][0]['support'][0].pop()
        self.assertEqual(gate.inspect(r),['branch_mismatch','continuous_support'])
        x = fake(3)
        x['branches'][1]['state']['trace']='9'*64
        self.assertEqual(gate.inspect(x),['branch_mismatch'])
        x['branches'][1]['frame']['offset'][0] = 0.
        self.assertRaises(ValueError,gate.inspect,x)

    def test_margins(self):
        for k,v in [('tilt_deg',20.01),('drift_mm',25.01),('slot_mm',35.01),('hits',11)]:
            r = fake(0)
            for b in r['branches']:
                b[k][3] = v
            self.assertEqual(gate.inspect(r),[k if k!='hits' else 'sightline'])
        r = fake(1)
        for b in r['branches']:
            b.update(robot_contacts=[0],not_nearest=[1])
            b['state'].update(contact=[[0,2]],true_predicates=[2],moving=[3],mm=5.01,off_surface=[0])
        self.assertEqual(gate.inspect(r),['contact','moving','not_nearest','off_surface','robot_contacts','true_predicates'])

    def test_strict_receipt_order_and_task_binding(self):
        rows = [fake(i) for i in range(4)]
        self.assertRaises(ValueError,gate.panel,rows[::-1],True)
        self.assertRaises(ValueError,gate.panel,rows,False)
        self.assertRaises(ValueError,gate.ticket,False)
        self.assertRaises(ValueError,gate.scene,180)
        self.assertRaises(ValueError,gate.inspect,dict(rows[1],branches=[{'exception':'err'}]*2))
        rows[0]['ticket']['tasks'].reverse()
        self.assertRaises(ValueError,gate.inspect,rows[0])

    def test_demo_counts_are_not_scores(self):
        doc = gate.panel([fake(i) for i in range(4)],True)
        self.assertEqual((doc['graphs'],doc['requests'],doc['semantic_sets']),(4,8,2))
        self.assertEqual(gate.coverage(range(180))['by_previous_surfaces'],
                         {'0':[0,0,0,0,8],'1':[0,0,0,0,58],'2':[0,0,0,0,24]})
        self.assertEqual((doc['policy_calls'],doc['robot_witnesses']),(0,0))


if __name__=='__main__':
    unittest.main()
