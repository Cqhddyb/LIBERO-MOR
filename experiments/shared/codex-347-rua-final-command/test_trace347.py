from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import trace347 as trace


class LastWindow(unittest.TestCase):
    def test_new_solution_is_not_failure(self):
        r = trace.delta('1001','1101')
        self.assertTrue(r['exited'])
        self.assertEqual(r['paths_gained'],['ready_retry'])
        self.assertFalse(r['paths_lost'])

    def test_lost_solution_also_exits(self):
        r = trace.delta('1001','1000')
        self.assertTrue(r['exited'])
        self.assertFalse(r['paths_gained'])
        self.assertEqual(r['paths_lost'],['wrong_retry'])
        self.assertRaises(ValueError,trace.delta,'1001','101')

    def test_objects_and_contact_are_separate(self):
        streams = dict(fingers={i:'0'*840 for i in range(5)},atoms={k:'1'*840 for k in ('ap','ar','bp','br')})
        def call():
            return trace.last_window(dict(streams=streams),'ap-br')
        self.assertTrue(call()['strict'])
        streams['fingers'][2] = '0'*839+'1'
        self.assertEqual(call(),dict(A=10,B=10,free=9,strict=False))
        streams['atoms']['br'] = '0'*840
        self.assertEqual(call(),dict(A=10,B=0,free=9,strict=False))
        streams['atoms']['br'] = '0'*839
        self.assertRaises(ValueError,call)
