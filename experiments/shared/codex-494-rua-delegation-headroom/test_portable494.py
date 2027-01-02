"""Synthetic examples plus round trips through the published CLI, no actuation."""
from pathlib import Path
from hashlib import sha256
import json
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0,str(HERE))
import portable494 as api


def fixture():
    def h(x):
        return sha256(str(x).encode()).hexdigest()
    spec = dict(schema=api.VERSION,judge=h('judge'),requests=['r1','r2'],doses=['light','heavy'],candidate='coarse')
    rows = []
    states = [('10','01'),('01','00'),('11','01'),('00','11')]
    for i,(before,after) in enumerate(states):
        for mode,bits in [('native',before),('coarse',after)]:
            for name,flag in zip(api.OPTIONS,bits,strict=True):
                rows.append(dict(request=spec['requests'][i//2],dose=spec['doses'][i%2],mode=mode,choice=name,
                                 judge=spec['judge'],pre=h(('pre',i)),handoff=h((mode,i)),suffix=h((i,name)),
                                 execution=h((i,mode,name)),passed=flag=='1'))
    return spec,rows


class Portable(unittest.TestCase):
    def test_order_and_tie(self):
        spec,rows = fixture()
        result = api.validated(spec,list(reversed(rows)))
        self.assertEqual(result['support_changed'],4)
        self.assertEqual(result['lost_using_old_choice'],3)
        self.assertEqual(result['lost_but_recoverable'],2)
        self.assertEqual(result['became_impossible'],1)
        self.assertEqual(result['newly_possible'],1)
        self.assertEqual(result['opposite_only'],1)
        self.assertEqual(result['achievable']['by_loss'],[2,1])

    def test_unpaired_or_changed(self):
        spec,rows = fixture()
        for field in ('pre','handoff','judge','suffix','passed','request','dose','mode','choice','execution'):
            with self.subTest(field=field),self.assertRaises(ValueError):
                bad = dict(rows[0])
                bad[field] = {'passed':1,'request':'r9','dose':'r','mode':'native2','choice':'swap',
                              'execution':rows[1]['execution']}.get(field,'0'*64)
                api.validated(spec,[bad]+rows[1:])
        for bad in (rows[:-1],rows*2,rows[1:]+[rows[-1]]):
            with self.assertRaises(ValueError):
                api.validated(spec,bad)
        rows[0]['suffix'] = rows[1]['suffix']
        rows[2]['suffix'] = rows[3]['suffix']
        with self.assertRaises(ValueError):
            api.validated(spec,rows)

    def test_input_contract(self):
        spec,rows = fixture()
        for k,v in [('requests',['r2','r2']),('doses',['heavy']),('judge',True),('candidate','native'),('extra',5)]:
            with self.assertRaises(ValueError):
                api.validated({**spec,k:v},rows)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'invalid.json'
            path.write_bytes(b'{"a":0,"a":1}')
            with self.assertRaises(ValueError):
                api.record(path,sha256(path.read_bytes()).hexdigest())

    def test_cli(self):
        spec,rows = fixture()
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            req = base/'requests.json'
            data = base/'data.json'
            result = base/'card.json'
            req.write_bytes(json.dumps(spec).encode())
            data.write_bytes(json.dumps(rows).encode())
            route = [sys.executable,'-B','-I','-S',str(ROOT/'scripts/vla_diag_rua.py'),'handoff-audit',
                     '--plan',str(req),'--pin',sha256(req.read_bytes()).hexdigest(),'--ledger',str(data),
                     '--seal',sha256(data.read_bytes()).hexdigest()]
            def run(*args):
                return subprocess.run(route+list(args),capture_output=True,check=False)
            call = run('--out',str(result),'--text')
            self.assertEqual(call.returncode,0,call.stderr)
            doc = json.loads(result.read_bytes())
            self.assertEqual(doc['result'],api.validated(spec,rows))
            self.assertEqual(call.stdout.decode().strip().splitlines(),api.text_card(doc).splitlines())
            self.assertEqual(json.loads(run().stdout),doc)
            self.assertNotEqual(run('--out',str(result)).returncode,0)
            data.write_bytes(data.read_bytes()+b' ')
            self.assertNotEqual(run().returncode,0)
            self.assertEqual(json.loads(result.read_bytes()),doc)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--example':
        folder = Path(sys.argv[2])
        folder.mkdir(exist_ok=False)
        for name,data in zip(('plan.json','ledger.json'),fixture(),strict=True):
            payload = (json.dumps(data,indent=2)+'\n').encode('utf-8')
            with (folder/name).open('xb') as stream:
                stream.write(payload)
            print(folder/name,sha256(payload).hexdigest())
    else:
        unittest.main()
