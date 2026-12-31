from copy import deepcopy
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run383 as r
from run383 import audit, old, sha, pin, wire, enc


class Worker:
    def __init__(self):
        self.stdin = BytesIO()

    def poll(self):
        return None

    @property
    def stdout(self):
        data = self.stdin.getvalue()
        raw,prompt,images = wire.receive(BytesIO(data))
        reply = dict(prompt=sha(prompt.encode()),images=list(map(sha,images)),packet=sha(raw),
                     input_tokens='2'*64,length=12,generated=[5],text='{"tool":"keep"}',ns=1)
        return BytesIO(enc(reply)+b'\n')


def toy():
    entries = []
    rows = []
    for x in audit.roster('pilot'):
        t = dict(header=x['header'],packet=pin(x),response='2'*64,input_tokens='5'*64,output_tokens='1'*64,
                 length=10,generated=4,value='keep',ns=2,wait_ns=3)
        entries.append(x)
        rows.append(dict(key=r.key(x),turn=t))
    return rows,entries


class TestIntent(unittest.TestCase):
    def test_once(self):
        frames = [bytes([k])*wire.SIZE for k in (2,3)]
        x = audit.panel.ticket(dict(index=0,role=1,event='b',key='b'*64,images=list(map(sha,frames))),'visual',0)
        with TemporaryDirectory() as d:
            root = Path(d)
            row = r.ask(root,Worker(),x,frames)
            self.assertEqual(row['turn']['value'],'keep')
            with self.assertRaises(FileExistsError):
                r.ask(root,Worker(),x,frames)
            with self.assertRaises(ValueError):
                r.check_raw(root,x,frames[::-1],row)
            t = root/r.key(x)/'tool.json'
            doc = old.read(t)
            doc['text'] = '{"tool":"redirect"}'
            t.write_bytes(enc(doc)+b'\n')
            with self.assertRaises(ValueError):
                r.check_raw(root,x,frames,row)

    def test_mismatch(self):
        rows,x = toy()
        def validate(rr):
            return audit.summarize(rr,x,(0,14))
        a = validate(rows)
        self.assertEqual(a['questions'],48)
        self.assertEqual(a['results']['visual']['questions'],dict(passed=16,n=24))
        self.assertEqual(a['results']['sensor']['time_ns']['roundtrip'],72)
        for bad in [rows[:-1],rows[::-1],[rows[0]]*len(rows)]:
            with self.assertRaises(ValueError):
                validate(bad)
        for k,v in [('packet',rows[1]['turn']['packet']),('header',rows[1]['turn']['header']),('wait_ns',1),
                    ('generated',25),('value',False)]:
            bad = deepcopy(rows)
            bad[0]['turn'][k] = v
            with self.assertRaises(ValueError):
                validate(bad)

    def test_schedule(self):
        all_rows = audit.roster()
        keys = {r.key(x) for x in all_rows}
        self.assertEqual(len(keys),192)
        self.assertEqual([len(audit.roster(phase)) for phase in ('pilot','tail')],[48,144])
        self.assertFalse(keys.intersection(x['key'] for x in all_rows))
        self.assertEqual(sorted(x['header'] for x in all_rows),[x['header'] for x in all_rows])


if __name__=='__main__':
    unittest.main()
