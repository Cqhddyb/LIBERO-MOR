from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import gate224 as gate
from gate224 import p, bins
from test_gate187 import branch as fixture


def cpu(i):
    data = fixture(0 if gate.scene(i).arena == 'coffee_table' else 2)
    return dict(ticket=gate.ticket(i,'cpu'),branches=[deepcopy(data),deepcopy(data)])


def egl(i):
    data = dict(trace='4'*64, end='9'*64, rgb=dict(agentview='a'*64,robot0_eye_in_hand='b'*64),
                pixels=[86]*4+[0],samples=0,passed=True)
    return dict(ticket=gate.ticket(i,'egl'),branches=[deepcopy(data),deepcopy(data)])


class TwoBins(unittest.TestCase):
    def test_admission_export_excludes_rejected_starts(self):
        import audit224 as audit
        self.assertEqual(audit.recount(audit.verify('egl'))['matching_entity_pairs'],15)
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'admitted'
            pin = audit.export(out)
            index = p.read(out/'index.json')
            self.assertEqual(pin,p.sha(p.encode(index)))
            self.assertEqual(len(index['packets']),60)
            self.assertFalse((out/gate.scene(2).id).exists())
            self.assertRaises(FileExistsError,audit.export,out)
            for entry in index['packets']:
                folder = out/entry['scene']
                rec = p.read(folder/'admission.json')
                self.assertEqual(entry['digest'],p.sha(p.encode(rec)))
                self.assertEqual(entry['slot'],rec['slot'])
                self.assertFalse(gate.g.admission.camera.gpu_check(rec['proof']['cpu'][0]['state'],rec['proof']['gpu']))
                for g,task in zip(p.GOALS,rec['tasks'],strict=True):
                    self.assertEqual(p.sha((folder/g/'episode.bddl').read_bytes()),task['bddl_sha256'])
                    self.assertEqual(p.read(folder/g/'request.json')['request_id'],task['request_id'])

    def test_archived_reset_pilot(self):
        d = p.read(gate.HERE/'cpu_pilot.json')
        self.assertEqual(p.sha(p.encode(d)),'f94657db7c143dbe18b519b3ce29511f23775878051735bb9b7327f7d0831b1c')
        self.assertEqual(gate.panel(d['rows'],True),d)
        self.assertEqual(d['passed'],[0,1,3])
        self.assertEqual(d['rejected'],{'2':['sightline']})
        self.assertEqual(d['rows'][2]['branches'][1]['hits'][:2],[11,4])
        self.assertEqual((d['requests'],d['semantic_sets'],d['both_surfaces']),(6,4,2))

    def test_fixed_composition_and_unique_graph(self):
        self.assertEqual(len(gate.roster()),90)
        self.assertEqual(gate.scene(0).objects,('akita_black_bowl','porcelain_mug','wooden_tray','basket','white_yellow_mug'))
        self.assertEqual([gate.scene(i).arena for i in range(4)],['coffee_table','floor']*2)
        self.assertEqual(gate.scene(1).a,gate.scene(0).a)
        self.assertRaises(ValueError,gate.scene,True)
        self.assertRaises(ValueError,gate.scene,90)
        self.assertRaises(ValueError,bins.SortingScene,'main','butter','milk')
        self.assertRaises(ValueError,bins.SortingScene,'floor','milk','butter')

    def test_predicate_binding_and_order(self):
        s = gate.scene(0)
        a,b = (s.compile(0,k) for k in bins.BRANCHES)
        self.assertNotIn('plate',a[1])
        self.assertEqual(a[0]['physical_sha256'],b[0]['physical_sha256'])
        self.assertEqual(a[0]['seed'],b[0]['seed'])
        self.assertNotEqual(a[0]['semantic_id'],b[0]['semantic_id'])
        self.assertEqual(a[0]['instruction'],'put the black bowl in the wooden tray and the porcelain mug in the basket')
        self.assertEqual(b[0]['predicates'][0],['in','akita_black_bowl_1','basket_1_contain_region'])
        self.assertRaises(ValueError,p.check,s,'ar-bp',a[0],b[1])
        self.assertRaises(ValueError,p.check,s,'ap-br',a[0],a[1].replace('wooden_tray_1_contain','basket_1_contain'))
        self.assertRaises(ValueError,s.compile,0,'ap')
        self.assertRaises(ValueError,s.compile,True,'ap-br')

    def test_fresh_paired_export(self):
        with TemporaryDirectory() as root:
            dest = Path(root)/'candidate'
            s = gate.scene(0)
            self.assertRaises(ValueError,bins.export,'../not-a-scene',dest)
            bins.export(s.id,dest)
            for g in p.GOALS:
                p.check(s,g,p.read(dest/g/'request.json'),(dest/g/'episode.bddl').read_text())
            self.assertRaises(FileExistsError,bins.export,s.id,dest)

    def test_support_for_entire_window_and_branch_identity(self):
        rows = [cpu(i) for i in range(4)]
        self.assertEqual(gate.panel(rows,True)['both_surfaces'],4)
        for b in rows[1]['branches']:
            b['support_ticks'][2] = 10
        rows[2]['branches'][0]['initial'] = '7'*64
        self.assertEqual(gate.panel(rows,True)['rejected'],{'1':['continuous_support'],'2':['branch_mismatch']})
        self.assertRaises(ValueError,gate.panel,rows[:3],True)
        rows[2]['ticket'] = gate.ticket(1,'cpu')
        self.assertRaises(ValueError,gate.panel,rows,True)

    def test_full_cpu_parent_before_rendering(self):
        rows = [cpu(i) for i in range(90)]
        for v in rows[0]['branches']:
            v['hits'][2] = 11
        parent = gate.panel(rows,False)
        self.assertEqual((parent['graphs'],parent['requests'],parent['semantic_sets'],parent['both_surfaces']),
                         (89,178,90,88))
        self.assertRaises(ValueError,gate.panel,[egl(1)],True,gate.panel(rows[:4],True),['x','y'])
        self.assertRaises(ValueError,gate.panel,[egl(0)],True,parent,['x','y'])
        self.assertEqual(gate.panel([egl(1)],True,parent,['x','y'])['passed'],[1])
        bad = egl(1)
        bad['branches'][0]['pixels'][2] = 85
        self.assertEqual(gate.panel([bad],True,parent,['x','y'])['rejected'],{'1':['image_mismatch','pixels']})
        parent['passed'].insert(0,0)
        self.assertRaises(ValueError,gate.panel,[egl(0)],True,parent,['x','y'])

    def test_stale_camera_and_forged_ticket(self):
        item = egl(0)
        item['branches'][1]['end'] = '1'*64
        self.assertEqual(gate.inspect(item,cpu(0)),['cpu_mismatch'])
        item['ticket'] = dict(item['ticket'],tasks=item['ticket']['tasks'][::-1])
        self.assertRaises(ValueError,gate.inspect,item,cpu(0))
        self.assertRaises(ValueError,gate.inspect,egl(0),cpu(1))
        self.assertRaises(ValueError,gate.inspect,egl(0))
