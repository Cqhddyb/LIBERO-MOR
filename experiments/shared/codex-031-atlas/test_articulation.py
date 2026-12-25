import tempfile
from pathlib import Path
import unittest

from articulation_gate import art,pilot


class ArticulationTests(unittest.TestCase):
    def setUp(self):
        self.start, self.program = next(pilot())
        self.base = [.002,.002,.002,-.003]
        self.held = [-.15,.002,.002,.7]

    def test_reversal(self):
        a,b = (self.start.compile(x) for x in (self.program,self.program[::-1]))
        for key in ('predicates','physical_sha256','seed','start_id','endpoint_id'):
            self.assertEqual(a[0][key],b[0][key])
        self.assertNotEqual(a[0]['instruction'],b[0]['instruction'])
        self.assertEqual(*(bddl.replace(m['instruction'],'') for m,bddl in (a,b)))
        self.assertEqual(len(list(art.starts())),480)
        self.assertEqual(len({m['request_id'] for m,_ in art.rows()}),2640)

    def test_no_vacuous_or_missing(self):
        with self.assertRaises(ValueError): self.start.compile(['close_top'])
        with self.assertRaises(ValueError): self.start.compile(['on','on'])
        with self.assertRaises(ValueError): art.score(self.start,self.program,self.held,[self.held]*10,horizon=10)
        with self.assertRaises(ValueError): art.score(self.start,self.program,self.base,[self.held]*10,horizon=20)
        with self.assertRaises(ValueError): art.joint_truth([0,0,float('nan'),0])
        self.assertFalse(any(art.joint_truth([0.,-.14,-.01,.499]).values()))
        self.assertTrue(art.joint_truth([0,0,0,.5])['on'])

    def test_strict_order_and_loss(self):
        def result(path,reverse=False):
            return art.score(self.start,self.program[::-1] if reverse else self.program,self.base,path,horizon=len(path))
        path = [[-.15,.002,.002,-.003]]*3+[self.held]*10
        self.assertTrue(result(path)['requested_sequence'])
        self.assertEqual(result(path,True)['order'],'reversed')
        self.assertTrue(result(path,True)['terminal'])
        self.assertFalse(result(path,True)['requested_sequence'])
        self.assertEqual(result([self.held]*10)['order'],'simultaneous')
        self.assertTrue(result(path+[self.base])['held_then_lost'])
        self.assertEqual(result([[.002,-.15,.002,.7]]*10)['order'],'missing')
        self.assertEqual(result([[.002,-.15,.002,.7]]+path)['disturbed'],['middle'])

    def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'export'
            m,_ = self.start.compile(self.program)
            self.assertEqual(m,art.export(m['request_id'],out))
            with self.assertRaises(FileExistsError): art.export(m['request_id'],out)
            with self.assertRaises(ValueError): art.export('../bad',out)
