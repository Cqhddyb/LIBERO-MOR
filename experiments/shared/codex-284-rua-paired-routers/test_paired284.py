from copy import deepcopy
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import exam284 as e
from test_binding283 import samples


class SecondPeer(unittest.TestCase):
    def test_exact_stimuli(self):
        panels = e.panels()
        for k,(p,refs) in e.prior.panels().items():
            q,other = panels[k]
            self.assertEqual(refs,other)
            self.assertEqual(p,dict(q,protocol=p['protocol']))
            self.assertNotEqual(p['protocol'],q['protocol'])
            self.assertEqual(len(q['requests']),72 if k=='dev' else 2672)

    def test_build_isolated(self):
        with TemporaryDirectory() as tmp:
            for k,v in e.SOURCES.items():
                (Path(tmp)/k).write_bytes(v)
            code = ('import sys;sys.path.insert(0,".");import host283 as host;'
                    'print(host.PROFILE,host.pin(host.worker.profile()),host.worker.weights()["revision"])')
            raw = subprocess.check_output([sys.executable,'-B','-I','-S','-c',code],cwd=tmp).decode()
            self.assertEqual(raw.split(),[e.PEER,e.PEER,e.PROFILE['checkpoint']])
            self.assertNotEqual(e.PEER,e.prior.host.PROFILE)

    def test_no_profile_swap(self):
        base = e.read(e.prior.HERE/'gate.json')
        self.assertRaises(ValueError,e.gate,base)
        probe = dict(deepcopy(base),profile=e.PROFILE)
        self.assertEqual(e.gate(probe),base['anchor'])
        probe['checks'][0]['logits'][0] -= .01
        self.assertRaises(ValueError,e.gate,probe)
        a = base['checks'][0]
        e.align(a,dict(a,local_ns=77))
        for k in ('question','prompt','packet','token_digest','input_tokens'):
            self.assertRaises(ValueError,e.align,a,dict(a,**{k:None}))

    def test_both_menus(self):
        refs = samples()
        qs,keys = e.api.design(refs)
        first,second = (dict.fromkeys(qs,'INVALID') for _ in range(2))
        for (slot,g,menu,kind,i),q in keys.items():
            if kind!='real':
                continue
            truth = e.api.swap.route(g,[1,-1][i])
            answer = e.api.LETTERS[e.api.ALIASES[menu].index(truth)]
            if slot==0 or menu=='forward':
                first[q] = answer
            if slot==1 or menu=='reversed':
                second[q] = answer
        result = e.paired.contrast(refs,first,second)
        self.assertEqual(result['real']['both']['eight'],dict(n=2,first_only=1,second_only=1,both=0,neither=0))
        self.assertEqual(result['real']['forward']['split']['first_only'],2)
        self.assertEqual(result['real']['reversed']['shared']['second_only'],2)
        self.assertEqual(result['gray']['both']['eight']['neither'],2)
        second.popitem()
        self.assertRaises(ValueError,e.paired.contrast,refs,first,second)


if __name__=='__main__':
    unittest.main()
