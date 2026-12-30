"""No simulator. Exercise the live scheduler over actual pipes and synthetic responders."""
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import run300 as host
from run300 import p,h,ph,api,pin,wire


class Interface(unittest.TestCase):
    def test_bindings(self):
        need = host.need
        jobs = ph.roster()
        self.assertEqual(pin(jobs),ph.ROSTER)
        keys = set()
        for i,q in enumerate(jobs):
            t = ph.r.roster()[4*(i//2)]
            v = ph.r.original.vocabulary(ph.r.original.api.SCENES[t['scene']],t['branch'])
            for profile in (p.PEER,p.CONTROL):
                reg = p.registration(q,profile,h.pin('initial'))
                need(api.validate(reg)==v.detail(q['goal'])['instruction'],'different instruction')
                keys.add(reg['session'])
        self.assertEqual(len(keys),1200)

    def test_schedule(self):
        self.assertEqual(host.schedule('control')['ids'],list(range(16)))
        with self.assertRaises(ValueError):
            host.schedule('dev')
        with self.assertRaises(ValueError):
            host.schedule('transfer',h.pin('gate'))
        with self.assertRaises(ValueError):
            p.synthetic(16)

    def test_command(self):
        for initial in h.base.GOALS:
            for option in h.OPTIONS:
                arm,commands = h.route(initial,option)
                goals = ph.r.assignment(dict(branch=initial,arm=arm))
                for j,op in enumerate(commands):
                    self.assertEqual(ph.resolve(op),(goals[j],j))
        for op in [('first',None),('second','A'),('wait','p')]:
            with self.assertRaises(ValueError):
                ph.resolve(op)

    def test_relay(self):
        ctx = host.mp.get_context('spawn')
        with ExitStack() as stack:
            sender = host.worker(stack,host.schedule('control'),None)
            def fake(link,index):
                ask = host.relay(link)
                for j,field in enumerate(api.FIELDS):
                    txt = api.prompt('put the demo in the basket',field)
                    views = (bytes([index])*h.SIZE,bytes([j+20])*h.SIZE)
                    value = wire.parse_reply(ask(wire.payload(txt,b''.join(views))),h.question(txt,list(map(h.sha,views))))
                    self.assertEqual(value,p.synthetic(index)[j])
                link.send_bytes(b'')
            with ThreadPoolExecutor(max_workers=4) as pool:
                pipe,work,seen = {},[],set()
                for i in (0,4,8,12):
                    left,right = ctx.Pipe()
                    pipe[i] = stack.enter_context(left)
                    work.append(pool.submit(fake,stack.enter_context(right),i))
                host.bridge(pipe,sender,seen)
                for f in work:
                    f.result()
                self.assertEqual(len(seen),8)

    def test_events(self):
        import numpy as np
        from types import SimpleNamespace as Obj
        s = Obj(a='one',b='two')
        rec = Obj(poses={ph.r.bank.inst(k):np.zeros((841,6)) for k in ('one','two')})
        for v in rec.poses.values():
            v[280,2]=.05
            v[561,0]=.17
        out = ph.displacements(rec,s)
        self.assertEqual([out[0][-1],out[1][0],out[2][0]],[[.05,0],[-.05,0],[0,.17]])


if __name__=='__main__':
    unittest.main()
