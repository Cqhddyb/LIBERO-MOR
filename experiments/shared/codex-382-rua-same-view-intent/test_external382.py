"""Synthetic byte-level test only; no real question images, devices, policies or servers."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_intent_host as host
import vla_diag_rua_intent_report as report
from vla_diag_rua_intent_host import panel, pin, read, sha, wire


def fake_images():
    entries,frames = [],{}
    for x in host.roster():
        a,i,h,e,j = x['case']
        k = x['source']
        if k not in frames:
            n = len(frames)
            frames[k] = (bytes([2*i+h])*wire.SIZE,bytes([n+50])*wire.SIZE)
        sample = dict(index=i,role=h,event=e,key=k,images=list(map(sha,frames[k])))
        entries.append(panel.ticket(sample,a,j))
    return entries,frames


def mock_worker(packet,limit):
    raw,text,frames = wire.receive(BytesIO(packet))
    assert limit==120 and raw==packet
    return dict(packet=sha(raw),input_tokens='a'*64,length=51,generated=[24],ns=1,
                text='{"tool":"keep"}',prompt=sha(text.encode()),images=list(map(sha,frames)))


class TestParticipant(unittest.TestCase):
    def test_roundtrip(self):
        entries,frames = fake_images()
        with tempfile.TemporaryDirectory() as d,patch.object(host,'roster',return_value=entries):
            root = Path(d)
            plan = host.register('1'*64)
            identity = pin(plan)
            seen,captures = set(),set()
            def admit(policy,k):
                self.assertEqual(policy,'1'*64)
                self.assertNotIn(k,seen)
                seen.add(k)
                return True
            def load(k):
                self.assertNotIn(k,captures)
                captures.add(k)
                return frames[k]
            seal = host.run(plan,identity,root,admit,load,mock_worker)
            self.assertEqual((len(seen),len(captures)),(192,48))
            doc = read(root/('intent-'+identity)/'ledger.json')
            with patch.object(report,'roster',return_value=entries):
                s,rows = report.external(doc,identity,seal)
            self.assertEqual(len(rows),192)
            self.assertEqual(s['results']['visual']['changed_pairs']['both_keep'],32)
            self.assertEqual(s['results']['sensor']['questions']['passed'],64)
            files = report.artifacts(s,rows)
            report.emit(root/'card',files,False)
            report.emit(root/'card',files,True)
            self.assertEqual(len(files['requests.csv'].splitlines()),193)
            with self.assertRaises(FileExistsError):
                host.run(plan,identity,root,admit,load,mock_worker)
            with self.assertRaises(ValueError):
                host.validate(doc,identity,'1'*64)
            for records in [doc['records'][:-1],doc['records'][::-1],[doc['records'][0]]*192]:
                with self.assertRaises(ValueError):
                    host.inspect(plan,records)
            for field,value in [('header','0'*64),('ns',0),('wait_ns',120000000000),('value',0)]:
                bad = deepcopy(doc)
                first = bad['records'][0]
                first['turn'][field] = value
                first['receipt'] = pin([first['key'],first['turn']])
                with self.assertRaises(ValueError):
                    host.validate(bad,identity,pin(bad))
            with self.assertRaises(ValueError):
                host.inspect(host.register('3'*64),doc['records'])

    def test_preflight_and_denial(self):
        plan = host.register('2'*64)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            stop = root/'STOP'
            stop.touch()
            with self.assertRaises(ValueError):
                host.run(plan,pin(plan),root,None,None,None)
            self.assertEqual(list(root.iterdir()),[stop])
            stop.unlink()
            with self.assertRaises(ValueError):
                host.run(plan,pin(plan),root,lambda *_:False,None,None)
            self.assertFalse(any(root.rglob('ledger.json')))
            with self.assertRaises(ValueError):
                host.run(host.register('4'*64),pin(host.register('4'*64)),root,
                         lambda *_:True,lambda _: (b'bad',b'bad'),None)
            self.assertEqual(len(list(root.rglob('spent.json'))),1)
            self.assertFalse(any(root.rglob('ledger.json')))


if __name__=='__main__':
    unittest.main()
