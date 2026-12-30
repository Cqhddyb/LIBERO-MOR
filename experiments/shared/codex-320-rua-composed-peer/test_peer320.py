"""Synthetic exchanges only. No image from a task or request to any model."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-316-rua-composed-live')]
import peer320 as p
from peer320 import bridge as b, pin, sha
import selftest316 as sample


def fake():
    cfg = b.manifest('composed','direct',pin(p.identity()),pin('fake-executable'))
    events,calls,rows = [],[],[]
    for i,g in enumerate(('ap-br','ar-bp')):
        user = b.host.h.instruction(['soap','milk'],g)
        packets = [sample.sample(j,user=user) for j in range(2)]
        replies = []
        def ask(line):
            text,_,rgb = b.packet.unpack(line)
            key = b.packet.key(text,rgb)
            # Always say location=basket; then intent=tray; then send B to the tray, even if wrong.
            value = ('true','false','false')[len(calls)%3]
            calls.append(dict(question=key,prompt=sha(text.encode()),packet=sha(line[:-1]),answer=value,
                              input_tokens=15,token_digest=pin(text),local_ns=1,
                              logits=[1.,2.] if value=='true' else [3.,1.]))
            return b.reply(key,value)
        for packet in packets:
            reply,event = b.bridge(packet,ask,'composed','direct')
            replies.append(reply)
            events.append(event)
        row, = sample.host_rows(packets,replies,events[-2:])
        row['registration'].update(session=pin(i),goal=g)
        rows.append(row)
    return rows,events,cfg,calls


class TestPeer(unittest.TestCase):
    def test_bundle_and_fields(self):
        with TemporaryDirectory() as tmp:
            files = p.files()
            self.assertEqual(set(files),{'worker320.py','infer283.py','snapshot.json'})
            for name,source in files.items():
                (Path(tmp)/name).write_bytes(source)
            spec = importlib.util.spec_from_file_location('isolated',Path(tmp)/'worker320.py')
            peer = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(peer)
            msg = sample.sample(0)
            _,rgb,_ = b.packet.unpack(msg)
            with self.assertRaises(ValueError):
                peer.unpack(msg[:-1])
            for rule in b.FIRST:
                for code in b.probe.CODES:
                    for j in (0,1):
                        text,_,_ = b.packet.unpack(sample.sample(j))
                        for _,q in b.describe(text,rule,code)[1]:
                            self.assertEqual(peer.unpack(b.wire.payload(q,rgb)[:-1])[1],q)
            self.assertEqual(peer.choose([1.,1.]),'INVALID')
            self.assertNotIn('torch',sys.modules)

    def test_gate_is_not_old_pass(self):
        old = json.loads((p.OLD/'gate.json').read_bytes())
        with self.assertRaises(ValueError):
            p.gate(old)
        # Derive a synthetic threshold fixture, never write a measured gate.
        old['profile']['runner'] = sha(p.files()['worker320.py'])
        old['anchor'] = p.expected()
        p.gate(old)
        old['checks'][0]['logits'][0] += 1.
        with self.assertRaises(ValueError):
            p.gate(old)

    def test_all_calls_billed(self):
        rows,events,config,calls = fake()
        m = p.reconcile(rows,events,config,calls)
        self.assertEqual([m[k] for k in ('outer_questions','peer_calls','repeated_calls')],[4,6,1])
        self.assertEqual(m['model_service_within_exchange_ns'],6)
        self.assertIsNone(m['model_compute_ns'])
        self.assertEqual([d['value'] for d in rows[0]['receipt']['decisions']],['true','false'])

    def test_call_drift(self):
        rows,events,cfg,calls = fake()
        for changed in (calls[::-1],calls[:-1],calls+calls[:1]):
            with self.assertRaises(ValueError):
                p.reconcile(rows,events,cfg,changed)
        for k,v in [('token_digest',pin('other')),('prompt',pin('hidden')),('packet',pin('other')),
                    ('local_ns',10**15),('logits',[1.,3.]),('answer','false')]:
            alt = deepcopy(calls)
            alt[3][k] = v
            with self.assertRaises(ValueError):
                p.reconcile(rows,events,cfg,alt)
        with self.assertRaises(ValueError):
            p.reconcile(rows,events,dict(cfg,participant=pin('fake')),calls)

    def test_log(self):
        calls = fake()[-1]
        with TemporaryDirectory() as folder:
            path = Path(folder)/'calls.jsonl'
            raw = b''.join(p.encode(x)+b'\n' for x in calls)
            path.write_bytes(raw)
            self.assertEqual(p.read_calls(path,sha(raw)),calls)
            path.write_bytes(raw[:-1])
            for s in (sha(raw),sha(raw[:-1])):
                with self.assertRaises(ValueError):
                    p.read_calls(path,s)


if __name__=='__main__':
    unittest.main()
