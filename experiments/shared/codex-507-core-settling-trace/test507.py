"""No simulator: invalid input, transient changes, coordinate and CLI checks."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_reset_witness as w


def seal(p):
    p['handover'] = sha256(w.bits(w.state(p['frames'][-1]))).hexdigest()
    return dict(packet=p,receipt=w.pin(p))


def example():
    frames = [dict(stage=t,time=min(i,10)/20,qpos=[0.]*49,qvel=[0.]*42,eef=[0.,0.,0.],target=[0.,0.,0.],
                   pairs=[[1,2]],goal=False) for i,t in enumerate(w.STAGES)]
    return seal(dict(protocol=deepcopy(w.PROTOCOL),frames=frames,shape=[49,42,4],order='c'*64,jit='on',
                     versions={k:'1.2.3' for k in ['python',*w.PACKAGES]}))


class Witness(unittest.TestCase):
    def test_anchors(self):
        base = w.SHARED
        f = w.read(w.CORE/'feasibility_audit_summary.json')
        self.assertEqual(f['tasks'][0]['s0_init0_handover_sha256'],w.ANCHORS['feasibility'])
        rua = [x for x in w.read(base/'codex-024-rua/pairs.json')['rows'] if x['episode_id']==w.KEY]
        self.assertEqual([x['handover'] for x in rua],[w.ANCHORS['tool']]*2)
        self.assertNotEqual(*w.ANCHORS.values())

    def test_valid(self):
        x = example()
        d = w.compare(x,x)
        self.assertTrue(d['identical_trace'] and d['handover_exact'])
        self.assertNotIn('qpos',d['stages'][0])
        self.assertEqual(d['restored_as_source'],[False,False])
        self.assertEqual(len(d['stages']),12)

    def test_signed_zero(self):
        a,b = example(),example()['packet']
        b['frames'][1]['qvel'][0] = -0.0
        d = w.compare(a,seal(b))
        self.assertFalse(d['identical_trace'])
        self.assertTrue(d['handover_exact'])
        self.assertEqual(d['peak']['qvel_max'],0)
        self.assertEqual(d['first_difference']['state_exact'],'tick_1')

    def test_geometry(self):
        a,b = example(),example()['packet']
        b['frames'][3]['eef'] = [0.,0.003,0.004]
        b['frames'][5]['target'][0] = -.002
        b['frames'][6]['pairs'] = []
        d = w.compare(a,seal(b))
        self.assertEqual((d['peak']['eef_mm'],d['peak']['target_mm']),(5.,2.))
        self.assertIsNone(d['first_difference']['state_exact'])
        self.assertFalse(d['identical_trace'])
        self.assertEqual(d['first_difference']['contacts_equal'],'tick_6')

    def test_binding(self):
        for reason in ('fields','time','order','goal','contacts','source','shape','NaN','remove','hand','receipt'):
            d = example()
            b = d['packet']
            r = b['frames'][3]
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                if reason=='fields': r['extra']=0
                if reason=='time': r['time'] = .01
                if reason=='order': b['order']='f'*64
                if reason=='goal': r['goal']=True
                if reason=='contacts': r['pairs']=[[0,4]]
                if reason=='source': b['protocol']['source']='a'*64
                if reason=='shape': r['qpos'].pop()
                if reason=='NaN': r['qpos'][0]=float('nan')
                if reason=='remove': b['frames'].pop(1)
                if reason=='hand': b['handover']='a'*64
                if reason!='receipt': d['receipt']=w.pin(b)
                else: d['receipt']='b'*64
                w.compare(example(),d)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b = Path(tmp)/'a',Path(tmp)/'b'
            a.write_bytes(w.canonical(example()))
            v = example()['packet']
            v['frames'][-1]['qpos'][1]=1e-13
            b.write_bytes(w.canonical(seal(v)))
            cmd = [sys.executable,'-B','-I','-S',w.__file__,'compare',a,b]
            run = subprocess.run(cmd+['--require-match'],capture_output=True)
            self.assertEqual(run.returncode,2,run.stderr)
            result = json.loads(run.stdout)
            self.assertEqual(result['peak']['qpos_max'],1e-13)
            self.assertFalse(result['handover_exact'])
            self.assertIn(b'First different flat state: handover',subprocess.check_output(cmd+['--text']))


if __name__=='__main__':
    unittest.main()
