"""Synthetic receipt and adapter checks only. Never issues a controller or physics request."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import study436 as study
from study436 import gate, contact, runtime, digest, read, sha, source
from test410 import trace


class ContactClock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = contact.catalog()
        cls.plan = gate.register(cls.cat,study.TEST,'1'*64,'2'*64,'3'*64,20)
        cls.start = gate.locked(cls.cat,cls.plan,digest(cls.plan))
        fixture = read(HERE.parent/'codex-435-rua-parallel-clock'/'parallel.json')['instances'][0]
        cls.doc = dict(plan=digest(cls.plan),units=[])
        for job in cls.plan['native']['jobs']:
            role = job['role']
            t = deepcopy(fixture['trace'])
            t['screen'] = job['screen']
            rgb = cls.start['screen']['rgb']
            t['rows'][0].update(front=rgb['agentview'],wrist=rgb['robot0_eye_in_hand'])
            m = dict(key=job['key'],start=digest(cls.start['screen']['start']),sim_us=14000000,
                     commands=t['commands'],states='a'*64,raw='b'*64,delivered=['5'*64]*14,
                     signals=trace(role//2,[80,160] if role%2 else [80]))
            cls.doc['units'].append(dict(motion=m,key=job['key'],trace=t,setup_ns=1,replayed=digest(m),
                                         received=deepcopy(fixture['received']),replay_ns=100))

    def setUp(self):
        self.data = deepcopy(self.doc)
        self.first = self.data['units'][0]

    def verified(self):
        return gate.verify(self.cat,self.plan,digest(self.plan),self.data,digest(self.data))

    def test_quartet(self):
        c = self.verified()
        self.assertEqual((c['card']['strict'],c['card']['all_four']),(4,1))
        self.assertEqual(c['rows'][0]['clock']['holds'],4)

    def test_identity(self):
        self.assertEqual(self.plan['native'],contact.freeze(self.cat,[study.TEST],'1'*64,'2'*64,'3'*64,20))
        a = gate.register(self.cat,study.TEST,'1'*64,'2'*64,'3'*64,20,True)
        self.assertEqual(a['native']['jobs'],self.plan['native']['jobs'])
        with self.assertRaises(ValueError):
            gate.register(self.cat,'410-11','1'*64,None,'3'*64,20)

    def test_passive(self):
        m = self.first['motion']
        m['signals'] = trace()
        self.first['replayed'] = digest(m)
        c = self.verified()['card']
        self.assertEqual((c['strict'],c['nominal_only'],c['all_four']),(3,1,0))

    def test_wrong_count(self):
        m = self.first['motion']
        m['signals'] = trace(0,[80,160])
        self.first['replayed'] = digest(m)
        self.assertEqual(self.verified()['card']['wrong_instruction'],{'count':1})

    def test_replay(self):
        self.first['motion']['signals'][4][0] += 1
        with self.assertRaises(ValueError): self.verified()

    def test_wrong_input(self):
        self.first['received']['skill'].pop()
        with self.assertRaises(ValueError): self.verified()

    def test_terminal_overrun(self):
        self.first['trace']['confirmed_ns'][-1] = 14_050_000_000
        with self.assertRaises(ValueError): self.verified()

    def test_changed_view(self):
        self.first['trace']['rows'][0]['wrist'] = '4'*64
        with self.assertRaises(ValueError): self.verified()

    def test_missing_return(self):
        self.first['trace']['grants'].pop()
        with self.assertRaises(ValueError): self.verified()

    def test_incomplete(self):
        self.data['units'].pop()
        with self.assertRaises(ValueError): self.verified()

    def test_swapped(self):
        self.data['units'].reverse()
        with self.assertRaises(ValueError): self.verified()

    def test_spent(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            asset = base/'x'
            asset.write_bytes(b'hello')
            up = HERE/'upper.py'
            plan = gate.register(self.cat,study.TEST,source(up),None,sha(b'hello'),20,True)
            args = base,plan,digest(plan),(up,None,asset)
            runtime.preflight(*args)
            (base/plan['native']['jobs'][1]['key']).mkdir()
            with self.assertRaises(ValueError): runtime.preflight(*args)
            asset.write_bytes(b'wrong')
            with self.assertRaises(ValueError): runtime.files_ok(plan,up,None,asset)


if __name__=='__main__':
    unittest.main()
