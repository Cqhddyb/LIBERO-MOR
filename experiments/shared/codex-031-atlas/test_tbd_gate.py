import unittest
from types import SimpleNamespace
import numpy as np
import tbd_gate as g


class Gate(unittest.TestCase):
    def test_perturb_only_one_input(self):
        a = g.inputs('base')
        rows=[]
        for i,name in enumerate(g.TESTS):
            b=g.inputs(name)
            self.assertEqual(sum(not np.array_equal(a[k],b[k]) for k in a),int(i>1))
            rows.append(dict(tag=name,query=g.sha(g.packet(b,g.contract(g.adapter.INTERFACE))),
                             chunk=str(0 if i<2 else i)*64,min=-.2,max=.1))
        self.assertEqual(g.report(rows)['physical_trials'],0)
        for i in range(1,6):
            old=rows[i]['chunk']
            rows[i]['chunk']='7'*64 if i==1 else '0'*64
            with self.assertRaises(ValueError):g.report(rows)
            rows[i]['chunk']=old

    def test_transport_not_identity(self):
        lf=g.ENTRY.read_bytes().replace(b'\r\n',b'\n')
        for blob in (lf,lf.replace(b'\n',b'\r\n')):
            g.handshake(dict(interface=g.adapter.INTERFACE,file_sha256=g.sha(blob)),blob)
            with self.assertRaises(ValueError):g.handshake(dict(interface=g.adapter.INTERFACE,file_sha256='0'*64),blob)
        bad=lf+b'# different code\n'
        with self.assertRaises(ValueError):g.handshake(dict(interface=g.adapter.INTERFACE,file_sha256=g.sha(bad)),bad)

    def test_distinct_pinned_original(self):
        import tbd_original as o
        raw=g.ORIGINAL.entry.read_bytes()
        info=dict(interface=o.INTERFACE,file_sha256=g.sha(raw))
        g.handshake(info,raw,g.ORIGINAL)
        with self.assertRaises(ValueError):g.handshake(info,raw)
        with self.assertRaises(ValueError):g.identity(g.Profile('AT08n',g.ENTRY,g.ADAPTER))
        o.check_runtime(o.RUNTIME,1)
        for k in o.RUNTIME:
            with self.assertRaises(ValueError):o.check_runtime({**o.RUNTIME,k:'wrong'},1)
        with self.assertRaises(ValueError):o.check_runtime(o.RUNTIME,2)
        rows=[dict(tag=n,query=g.sha(g.packet(g.inputs(n),g.contract(o.INTERFACE))),
                   chunk=str(max(1,i))*64,min=-1.,max=1.) for i,n in enumerate(g.TESTS)]
        doc=g.report(rows,g.ORIGINAL)
        self.assertEqual(doc['runtime']['torch'],'2.7.1+cu126')
        self.assertEqual(doc['conversion'],g.identity())
        self.assertNotEqual(doc['adapter'],g.identity())
        self.assertNotIn('runtime',g.report(rows))
        self.assertIs(o.Policy.predict,g.adapter.Policy.predict)
        self.assertIs(o.Policy.reset,g.adapter.Policy.reset)

    def test_54_not_legacy_overlay(self):
        import tbd_native as n, tbd_original as o
        raw=g.NATIVE.entry.read_bytes()
        info=dict(interface=n.INTERFACE,file_sha256=g.sha(raw))
        g.handshake(info,raw,g.NATIVE)
        for profile in (g.DEFAULT,g.ORIGINAL):
            with self.assertRaises(ValueError):g.handshake(info,raw,profile)
        self.assertEqual(n.RUNTIME['transformers'],'5.4.0')
        n.check_runtime(n.RUNTIME,1)
        with self.assertRaises(ValueError):n.check_runtime(o.RUNTIME,1)
        with self.assertRaises(ValueError):n.check_runtime(n.RUNTIME,0)
        self.assertIs(n.Policy.predict,g.adapter.Policy.predict)
        self.assertIs(n.Policy.reset,g.adapter.Policy.reset)

    def test_native_not_execution(self):
        cfg=SimpleNamespace(chunk_size=16,n_action_steps=12,n_diffusion_steps=2,latency_timestep=0,
                            max_task_tokens=64,precision='bfloat16',attn_implementation='sdpa')
        g.adapter.check_config(cfg)
        cfg.n_action_steps=16
        with self.assertRaises(ValueError):g.adapter.check_config(cfg)


if __name__=='__main__':unittest.main()
