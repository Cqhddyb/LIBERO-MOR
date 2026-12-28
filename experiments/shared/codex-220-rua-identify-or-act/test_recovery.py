"""Check both sides of the inference boundary, not only the JSON decoder."""
import copy
import inspect
import unittest
import card220 as c


class Recovery(unittest.TestCase):
    def test_stage_change_only(self):
        old = inspect.getsource(c.worker.big.serve)
        guard = 'need(stage==2 and key not in seen,'
        self.assertEqual(old.count(guard),1)
        self.assertEqual(inspect.getsource(c.fixed.serve),old.replace(guard,'need(stage in (2,3) and key not in seen,'))
        original = c.worker.profile('8b')
        fixed = c.fixed.profile()
        self.assertEqual(fixed['sources'].pop('serve8_220.py'),c.sha(c.HERE.joinpath('serve8_220.py').read_bytes().replace(b'\r\n',b'\n')))
        self.assertEqual(original,fixed)
        self.assertEqual(c.fixed.LIMITS,(12,)*4)
        self.assertEqual(c.fixed.WORDS[2:],(c.worker.NAMES,c.worker.ACTS))
        self.assertIs(c.fixed.unpack,c.worker.unpack)

    def test_no_resubmission(self):
        doc = c.checked_continuation()
        self.assertEqual(c.pin(doc),'95fb8880ca7855c3984a6ae6240cce439dc276cd7f8875f298274f522961e8f5')
        k = c.interruption()['stopped8']['reservation']['question']
        self.assertEqual([k]+doc['remaining8'],c.frozen()[0]['plan']['pilot']['8b'])
        self.assertEqual(len(doc['remaining8']),23)
        self.assertNotIn(k,doc['remaining8']+doc['rest']['8b'])
        self.assertEqual(len(set(doc['remaining8']+doc['rest']['8b'])),191)
        with self.assertRaisesRegex(ValueError,'already sealed'):
            c.dispatch('2b','pilot',None,None,None)

    def test_real_interrupted_gate(self):
        info = c.interruption()
        profile = c.worker.profile('8b')
        c.verify_gate(info['stopped8']['gate'],profile)
        c.verify('2b','pilot',info['sealed2'])
        for field in ('question','packet','answer','wait_ns'):
            doc = copy.deepcopy(info['sealed2'])
            doc['rows'][0][field] = None
            with self.assertRaises(ValueError):
                c.verify('2b','pilot',doc)
        with self.assertRaises(ValueError):
            c.verify_gate(info['stopped8']['gate'],c.fixed.profile())

    def test_accepted_pilot(self):
        data = c.read(c.HERE/'pilot.json',c.PILOT)
        codes = c.pilot(data)
        self.assertEqual(codes['2b'],codes['8b'])
        self.assertEqual(len(data['8b']['calls']),23)
        self.assertEqual({r['stage'] for r in data['8b']['calls']},{2,3})
        for field in ('calls','rows'):
            more = copy.deepcopy(data)
            more['8b'][field].insert(0,more['8b'][field][0])
            with self.assertRaises(ValueError):
                c.pilot(more)
        data['8b']['calls'][0]['stage'] = 3
        with self.assertRaises(ValueError):
            c.pilot(data)


if __name__=='__main__':
    unittest.main()
