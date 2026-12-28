from copy import deepcopy
import unittest

import gate187 as g


def branch(i):
    geom,z,offset,base,cam = g.WORLD[g.scene(i).arena]
    return dict(state=dict(mm=5.,degrees=5.,moving=[],off_surface=[],contact=[],true_predicates=[],
                         trace='4'*64,end='9'*64),initial='a'*64,
                frame=dict(surface=geom,top=z,offset=[0.,0.,offset],base=base.copy(),camera=cam.copy(),
                           rotation=[1.,0.,0.,0.,1.,0.,0.,0.,1.]),support_ticks=[11]*5,final_support=list(range(5)),
                robot_contacts=[],hits=[12,12,12,12,0],drift_mm=[25.]*5,tilt_deg=[20.]*5,slot_mm=[35.]*5,
                not_nearest=[])


def row(i):
    return dict(start=g.roster()[i]['start_id'],slot=i,branches=[branch(i),branch(i)])


class Gate(unittest.TestCase):
    def test_specific_support_and_robot(self):
        self.assertEqual(g.contact_sets([(0,2),(2,1),(3,1),(0,4),(4,1),(0,2)],[0,4,-1,-1,5],2),
                         ({0,4},{0,4}))
        self.assertEqual(g.contact_sets([(0,3),(1,0)],[0,4,-1,-1,5],2),(set(),set()))

    def test_thresholds_and_binding(self):
        self.assertEqual(g.inspect(0,row(0)),[])
        for edit,flag in [(dict(drift_mm=[25.001]*5),'drift_mm'),(dict(hits=[12,12,11,20,60]),'sightline'),
                          (dict(tilt_deg=[20.1]*5),'tilt_deg'),(dict(slot_mm=[36.]*5),'slot_mm'),
                          (dict(robot_contacts=[1]),'robot_contacts'),(dict(not_nearest=[2]),'not_nearest'),
                          (dict(final_support=[0,1,2,3],support_ticks=[11]*4+[10]),'support'),
                          (dict(frame=branch(2)['frame']),'workspace')]:
            self.assertIn(flag,g.check(g.scene(0),dict(branch(0),**edit)))
        for key,values in [('true_predicates',[3]),('off_surface',[0]),('contact',[[0,1]])]:
            item = branch(2)
            item['state'][key] = values
            self.assertEqual(g.check(g.scene(2),item),[key])
        item = row(1)
        item['branches'][1]['initial'] = 'f'*64
        self.assertEqual(g.inspect(1,item),['branch_mismatch'])
        with self.assertRaises(ValueError):
            g.inspect(2,item)
        with self.assertRaises(ValueError):
            g.check(g.scene(0),dict(branch(0),hits=[True]*5))
        with self.assertRaises(ValueError):
            g.check(g.scene(0),dict(branch(0),final_support=[0]))

    def test_only_accepted_cpu_reaches_render(self):
        rows = list(map(row,range(4)))
        for b in rows[1]['branches']:
            b['hits'][0] = 11
        cpu = g.panel(rows)
        self.assertEqual(cpu['passed'],[0,2,3])
        self.assertEqual(cpu['rejected'],{'1':['sightline']})
        image = dict(trace='4'*64,end='9'*64,rgb=dict(agentview='a'*64,robot0_eye_in_hand='b'*64),
                     pixels=[86]*4+[0],samples=0,passed=True)
        egl = [dict(r,branches=[deepcopy(image),deepcopy(image)]) for r in rows]
        with self.assertRaises(ValueError):
            g.panel(egl,parent=cpu)
        del egl[1]
        self.assertEqual(g.panel(egl,parent=cpu)['passed'],[0,2,3])
        egl[0]['branches'][1]['pixels'][2] = 85
        egl[1]['branches'][0]['trace'] = 'c'*64
        self.assertEqual(g.panel(egl,parent=cpu)['rejected'],{'0':['image_mismatch','pixels'],'2':['cpu_mismatch']})
        cpu['passed'].append(1)
        with self.assertRaises(ValueError):
            g.panel(egl,parent=cpu)

    def test_whole_roster_once(self):
        self.assertEqual(sorted(i for s in range(-1,8) for i in g.slots(s)),list(range(180)))
        for k in (8,-2,False):
            with self.assertRaises(ValueError):
                g.slots(k)
        with self.assertRaises(ValueError):
            g.panel(list(map(row,range(3))))
        with self.assertRaises(ValueError):
            g.panel(list(map(row,[0,1,2,2])))
