"""The new roster never authorizes an attempt, including on camera-admitted old starts."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan245 as p


class Admission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot = p.schedule('pilot')
        cls.rows = cls.pilot['rows']
        cls.layers,cls.seen,cls.profiles,cls.forbidden,_,_ = p.inputs()

    def test_different_receiver_meaning(self):
        self.assertEqual(self.pilot,p.read(p.HERE/'pilot.json'))
        self.assertFalse(self.pilot['physical_authorized'])
        self.assertEqual(len(self.pilot['excluded']),6)
        self.assertEqual([r['receivers'][0] for r in self.rows],['plate']*2+['wooden_tray']*2)
        self.assertEqual([r['previous_start'] for r in self.rows],[True,True,False,False])
        for layer,op in [('low','on'),('sorting','in')]:
            entry,text = self.layers[layer][0]
            self.assertEqual(entry['task']['predicates'][0][0],op)
            entry = deepcopy(entry)
            entry['task']['predicates'][0][0] = {'in':'on','on':'in'}[op]
            ref = next(r for r in p.CAT.sources()[layer] if r['request']==entry['task']['request_id'])
            self.assertRaises(ValueError,p.branch,entry,text,ref,self.profiles,self.seen)

    def test_mismatch_and_reuse(self):
        for k in ('trace','end','rgb','seed'):
            bad = deepcopy(self.rows)
            bad[1]['expected'][k] = bad[2]['expected'][k]
            self.assertRaises(ValueError,p.validate,bad,self.forbidden)
        bad = deepcopy(self.rows)
        bad[0]['keys']['molmo'] = next(iter(self.forbidden))
        self.assertRaises(ValueError,p.validate,bad,self.forbidden)
        self.assertRaises(ValueError,p.validate,self.rows[:-1],self.forbidden)
        self.assertRaises(ValueError,p.validate,self.rows+self.rows,self.forbidden)

    def test_camera_branches_cannot_be_swapped_or_missing(self):
        for layer in p.GATES:
            _,cpu,egl = p.archive(layer)
            entry = self.layers[layer][0][0]
            k = entry['task']['start_id']
            broken = deepcopy(egl[k])
            broken['branches'][1]['rgb']['agentview'] = 'f'*64
            self.assertRaises(ValueError,p.check_views,entry,cpu[k],broken)
            broken = deepcopy(cpu[k])
            broken['branches'].pop()
            self.assertRaises(ValueError,p.check_views,entry,broken,egl[k])

    @unittest.skipUnless((p.HERE/'plan.json').is_file(),'full input check not released')
    def test_full(self):
        panel = p.schedule('full')
        self.assertEqual(panel,p.read(p.HERE/'plan.json'))
        self.assertEqual(len(panel['rows']),190)
        self.assertEqual([r for r in panel['rows'] if r['request'] in {x['request'] for x in self.rows}],self.rows)
        self.assertFalse(panel['physical_authorized'])
        self.assertIsNone(panel['results'])
