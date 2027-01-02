"""No simulator. Artificial receipts, bytes and public parent-only controls."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import physical499 as host
from bank499 import original, design, jobs, keys, wire, CUT, STOP, digest, sha, classify, canonical


def synthetic(mode, lag):
    tape = [k.to_bytes(4,'little')*7 for k in range(280)]
    result = tape[:CUT]
    stream = []
    for i in range(280-CUT):
        if i>=lag:
            origin, epoch, value = 'direct',1,b'x'*28
        elif mode == 'hold':
            origin, epoch, value = 'hold',None,b'\0'*24+tape[CUT-1][-4:]
        else:
            origin, epoch, value = 'skill',0,tape[i+CUT]
        result.append(value)
        if i < STOP-CUT:
            stream.append([i+CUT+1,origin,epoch,sha(value)])
    return b''.join(tape), b''.join(result), dict(version=wire.VERSION,after=CUT,ack_after=CUT,stop=STOP,
           old_epoch=0,pending=[sha(v) for v in tape[CUT:STOP-1]],received=stream)


class Revocation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = original()

    def test_plan(self):
        p = design(self.g)
        self.assertEqual(len(set(keys(p['jobs']))),180)
        self.assertEqual([len(jobs(p,k)) for k in ('pilot','rest')],[10,50])
        for i in range(0,60,5):
            self.assertEqual(len({j['rx']['source'] for j in p['jobs'][i:i+5]}),1)

    def test_origin(self):
        a = wire.audit(synthetic('stale',10)[2])
        b = wire.audit(synthetic('hold',10)[2])
        self.assertEqual(a['gap_ticks'],b['gap_ticks'])
        self.assertTrue(a['ack_on_time'] and b['ack_on_time'] and b['observed_clean_handoff'])
        self.assertEqual(a['stale_ticks'],b['hold_ticks'])
        self.assertEqual((a['first_direct'],b['first_direct'],a['stale_after_ack']),(138,138,10))

    def test_ack(self):
        x = synthetic('stale',20)[2]
        x['ack_after'] += 15
        a = wire.audit(x)
        self.assertFalse(a['ack_on_time'] or a['queue_clean'])
        self.assertEqual(a['stale_after_ack'],5)

    def test_return_after_direct(self):
        w = synthetic('direct',0)[2]
        w['received'][5] = synthetic('stale',10)[2]['received'][5]
        r = wire.audit(w)
        self.assertEqual((r['first_direct'],r['stale_after_first_direct']),(128,1))
        self.assertFalse(r['observed_clean_handoff'])

    def test_incomplete(self):
        w = synthetic('hold',20)[2]
        w['received'][-1] = [148,'hold',None,'0'*64]
        r = wire.audit(w)
        self.assertIsNone(r['gap_ticks'])
        self.assertFalse(r['observed_clean_handoff'])
        w['received'].pop()
        with self.assertRaises(ValueError):
            wire.audit(w)

    def test_reject(self):
        w = synthetic('stale',10)[2]
        for t, field, value in [(0,0,129),(0,1,'new'),(0,2,True),(0,2,1),(0,3,'0'*64),
                                (18,2,0),(20,1,'skill'),(7,1,'hold'),(19,3,'x')]:
            x = deepcopy(w)
            x['received'][t][field] = value
            with self.subTest(t=t,field=field),self.assertRaises(ValueError):
                wire.audit(x)

    def test_unchanged_bytes_new_owner(self):
        w = synthetic('direct',0)[2]
        w['received'][0][3] = w['pending'][0]
        self.assertEqual(wire.audit(w)['stale_ticks'],[])

    def test_receiver_bytes(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            for mode,lag in host.bank.ARMS:
                raw, applied, w = synthetic(mode,lag)
                j = dict(rx=dict(mode=mode,lag=lag,source=sha(raw)))
                (root/'applied.bin').write_bytes(applied)
                self.assertEqual(host.match(raw,j,root,w),sha(applied))
                broken = bytearray(applied)
                broken[CUT*28+25] ^= 1
                (root/'applied.bin').write_bytes(broken)
                with self.assertRaises(ValueError):
                    host.match(raw,j,root,w)

    def test_original_relabel(self):
        for group in self.g.values():
            for j,unit in enumerate(group[:2]):
                result = classify(unit['screen']['start']['q_um'],1-j,unit['motion']['signals'],dict(first_direct=128))
                self.assertTrue(result['old']['strict'])
                self.assertFalse(result['updated']['low_impact'])

    def test_prefix_boundary(self):
        u = self.g[0][1]
        start, signals = u['screen']['start']['q_um'], deepcopy(u['motion']['signals'])
        signals[0][0] = start[0]+52000
        signals[1][0] = start[0]+52001
        a, b = [classify(start,0,signals,dict(first_direct=t)) for t in (2,3)]
        self.assertFalse(a['peak_already_lost'])
        self.assertTrue(b['peak_already_lost'])

    def test_read(self):
        with TemporaryDirectory() as d:
            f = Path(d)/'window.json'
            w = synthetic('direct',0)[2]
            raw = canonical(w).encode()
            f.write_bytes(raw)
            self.assertEqual(wire.read_window(f,sha(raw)),wire.audit(w))
            f.write_bytes(raw+b' ')
            with self.assertRaises(ValueError):
                wire.read_window(f,sha(raw))
            f.write_bytes(b'{"after":0,' + raw[1:])
            with self.assertRaises(ValueError):
                wire.read_window(f,sha(f.read_bytes()))


if __name__ == '__main__':
    unittest.main()
