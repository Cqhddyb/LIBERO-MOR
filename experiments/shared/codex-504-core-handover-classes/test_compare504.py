from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import audit504
import recount504 as c
from test_report503 import write_example, v


class Compare(unittest.TestCase):
    def test_report(self):
        data = c.build()
        self.assertEqual(c.pin(data),c.pin(c.decode(c.REFERENCE.read_bytes())))
        audit504.verify(data)
        for k in ('match','clock','reference','membership'):
            d = deepcopy(data)
            if k == 'match':
                d['native']['pairs'][0]['overall']['equal'] -= 1
            elif k == 'clock':
                d['recovery'][1]['events']['hit_and_strict']['only'].reverse()
            elif k == 'reference':
                d['external_only'].pop()
            else:
                d['recovery'][0]['groups'].append('unexpected')
            with self.subTest(field=k), self.assertRaises(ValueError):
                audit504.verify(d)

    def test_joint(self):
        self.assertEqual(c.joint([[True,True],[False,True],[False,False],[False,True]]),
                         dict(each=[1,3], all=1, none=1, only=[0,2]))
        self.assertEqual(c.joint([[True,True,False],[True,True,True],[False,False,True]]),
                         dict(each=[2,2,2], all=1, none=0, only=[0,0,1]))

    def test_cli_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp)/str(i) for i in range(2)]
            for i,path in enumerate(paths):
                path.mkdir()
                write_example(path,i)
            cmd = [sys.executable,'-B','-I',str(c.tool.__file__),'--out',*map(str,paths),'--require-match']
            doc = json.loads(subprocess.check_output(cmd))
            self.assertEqual(doc['all']['overall']['equal'],560)
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                c.tool.read_runs([paths[0],paths[0]])
            path = paths[1]
            ledger = path/'episodes.jsonl'
            rows = [json.loads(b) for b in ledger.read_bytes().splitlines()]
            next(x for x in rows if x['probe']=='C3b_grasp_slip')['handover_state_sha256'] = 'e'*64
            ledger.write_bytes(b''.join(json.dumps(x).encode()+b'\n' for x in rows))
            meta = json.loads((path/'run.json').read_bytes())
            meta['ledger_sha256'] = v.digest(ledger)
            (path/'run.json').write_text(json.dumps(meta), encoding='ascii')
            (path/'card.json').write_text(json.dumps(v.rebuild(path)), encoding='ascii')
            out = subprocess.run(cmd,capture_output=True)
            self.assertEqual(out.returncode, 2, out.stderr)
            report = json.loads(out.stdout)
            self.assertEqual(report['pairs'][0]['overall']['equal'], 559)
            self.assertEqual(sum(len(x['conflicting_positions']) for x in report['within'].values()),1)
