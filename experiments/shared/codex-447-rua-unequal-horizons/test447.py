"""Artificial mixed-horizon wiring only. No simulator or original worker claims."""
import copy
from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_native_window as check


class Mixed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sizes = check.horizons(10,12)
        cls.sink = check.fixture.Sink()
        cls.trace = check.exercise(cls.sink,cls.sizes,lambda *_:(None,1),lambda *_:(np.zeros((12,7),'f'),1))

    def test_equal_control_stream(self):
        d = check.demo()
        self.assertEqual({v['applied'] for v in d.values()},
                         {'4438de408e780de731b2dbb554f7982db0ed6d34b3c87a4842f0b26ee9029b56'})
        for name, expected in [('direct',(280,0,0,0,0)),('delegate',(0,280,24,0,1)),
                               ('direct_first',(130,150,13,12,1)),('skill_first',(124,156,13,13,0))]:
            r = d[name]
            counts = r['counts']
            self.assertEqual((counts['direct']['delivered'], counts['skill']['delivered'],r['returns'],
                              r['next_direct'],r['terminal_returns']),expected)
            self.assertEqual(r['returns'],r['next_direct']+r['delegated_again']+r['terminal_returns'])
            self.assertEqual(r['camera']['captures'],2*r['decisions'])
            self.assertEqual(r['camera']['hits'],2*r['returns'])
            self.assertEqual(sum(c['proposed']-c['discarded'] for c in counts.values()),280)
        self.assertEqual(d['direct_first']['last'],dict(writer='skill',used=6))
        self.assertEqual(d['skill_first']['last'],dict(writer='direct',used=4))
        self.assertEqual(d['delegate']['counts']['skill']['discarded'],8)

    def test_no_implicit_hybrid(self):
        root = check.EXAMPLES
        with self.assertRaisesRegex(ValueError,'no skill followed'):
            check.run(root/'delegate.py',10,root/'motor.py',12,require_hybrid=True)

    def test_unexecuted_tail_invalid(self):
        sink = check.fixture.Sink()
        def motor(*_):
            out = np.zeros((12,7),'f')
            if len(sink.samples)==276:
                out[11,6] = 1.1
            return out,1
        with self.assertRaisesRegex(ValueError,'invalid full'):
            check.exercise(sink,self.sizes,lambda *_:(None,1),motor)
        self.assertEqual(len(sink.samples),276)

    def test_width_or_recursive_delegation(self):
        for h in [0,21,True,12.0]:
            with self.assertRaises(ValueError): check.horizons(h,12)
        for bad in [None, np.zeros((10,7),'f'), np.zeros((12,7),'d')]:
            with self.assertRaises(ValueError):
                check.exercise(check.fixture.Sink(),self.sizes,lambda *_:(None,1),lambda *_:(bad,1))

    def test_corrupt_block(self):
        for field,value in [('used',12),('writer','direct'),('t',275),('upper_ns',0),('skill_ns',0),
                            ('skill_packet','bad'),('packet','bad'),('proposal',bytes(7*4*4))]:
            d = copy.deepcopy(self.trace)
            d['blocks'][-1][field] = value
            with self.assertRaises(ValueError): check.audit(self.sink,self.sizes,d)

    def test_false_return_or_sensor(self):
        for f in ('terminal','duplicate','camera','wait','extra'):
            d = copy.deepcopy(self.trace)
            if f=='terminal': d['grants'][-1]['physical_can_act'] = True
            if f=='duplicate': d['grants'] += d['grants'][-1:]
            if f=='camera': d['camera']['captures'] += 2
            if f=='wait': d['wall'] = d['camera']['ns']
            if f=='extra': d['blocks'] += d['blocks'][-1:]
            with self.assertRaises(ValueError): check.audit(self.sink,self.sizes,d)

    def test_corrupt_control(self):
        for kind in ('changed','omitted','duplicate'):
            sink = copy.deepcopy(self.sink)
            if kind=='changed': sink.samples[-1] = bytes(24)+np.float32(.25).tobytes()
            if kind=='omitted': sink.samples.pop()
            if kind=='duplicate': sink.captured.append(sink.captured[-1])
            with self.assertRaises(ValueError): check.audit(sink,self.sizes,self.trace)

if __name__ == '__main__': unittest.main()
