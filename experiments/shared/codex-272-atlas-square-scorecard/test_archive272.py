"""Check the selected population without generating any camera evidence."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from controls272 import HERE, audit, compiler, digest, proof, read


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = read(HERE/'archive.json')
        cls.full = proof.recount(True)
        cls.parent = read(proof.HERE/'card.json')

    def test_all_controls_before_selection(self):
        c = self.archive['controls']
        self.assertEqual(c['parent'],digest(self.parent))
        self.assertEqual(c['starts']*4,c['existing_controls'])
        self.assertEqual(c['export_starts'],len(self.full['square_slots']))
        self.assertEqual(c['export_requests'],self.parent['complete_requests'])
        for axis,edge in c['axes'].items():
            self.assertEqual(sum(edge[k] for k in audit.TYPES),edge['edges'])
            self.assertEqual(edge['follows'],self.full['edges'][axis]['changed'])
            self.assertEqual(edge['fixed_correct'],self.full['edges'][axis]['fixed'])
            self.assertEqual(edge['strict_both'],self.full['edges'][axis]['strict'])
        self.assertEqual((c['model_calls'],c['camera_admitted'],c['policy_score']),(0,None,None))

    def test_reconstruct_manifest_independently(self):
        jobs,rows,old,prior = proof.inputs(True)
        available = {(j['slot'],j['goal']):(j,r) for j,r in zip(jobs+old,rows+prior,strict=True)}
        expected = []
        for slot in self.full['square_slots']:
            for goal in audit.GOALS:
                job,record = available[slot,goal]
                meta,_ = compiler.SCENES[job['scene']].compile(0,goal)
                expected.append(dict(slot=slot,goal=goal,start=job['start'],path=f'slot-{slot:03}/{goal}',
                                     request=job['request'],semantic=job['semantic'],bddl=job['bddl'],reset=job['reset'],
                                     witness=record['replay'],metadata=digest(meta)))
        doc = dict(schema=audit.SCHEMA,card=digest(self.parent),entries=expected,camera_admitted=None,policy_calls=0)
        pin = self.archive['manifest']
        self.assertEqual(pin,'3d8068232d615e36648b14184a6123173b0fe4217d7232229b933d290410a281')
        self.assertEqual(len(audit.index(doc,pin)),604)
        self.assertEqual(len({e['semantic'] for e in expected}),172)
        with self.assertRaises(ValueError):
            audit.index(dict(doc,entries=expected[:-4]),pin)
        with self.assertRaises(ValueError):
            audit.index(dict(doc,camera_admitted=True),pin)
