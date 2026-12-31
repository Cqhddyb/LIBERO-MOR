"""Only synthetic worker replies; never boots a robot, a model or a server."""
from copy import deepcopy
from io import BytesIO
from itertools import product
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_midreach_host as sdk
import vla_diag_rua_midreach_report as report
from vla_diag_rua_midreach_host import wire, host, pin, sha


def echo(raw):
    _,prompt,frames = wire.receive(BytesIO(raw))
    return dict(packet=sha(raw),input_tokens='e'*64,length=117,generated=[1,2,3],ns=1,
                text='{"tool":"keep"}' if len(frames)==2 else '{"aligned":true}',
                prompt=sha(prompt.encode()),images=list(map(sha,frames)))


def synthetic():
    """All written commands, motion hashes and images below are invented. Not physical evidence."""
    profile = {}
    for k,q in enumerate(sdk.roster()):
        i,j,e = q
        signals = [[0]*14+[7,0] for _ in range(280)]
        for s in signals[12:]:
            s[1],s[5],s[9] = sdk.task.shift(i,e)
        start = dict(gap_um=100000,synthetic=k)
        c = profile[q] = dict(start=start)
        for t,tool in enumerate(sdk.task.TOOLS):
            rows = deepcopy(signals)
            if bool(t)==(sdk.task.condition(e,j)=='target'):
                rows[94][12] = 1<<j
                for r in rows[94:]:
                    r[4*j] = -100000 if j else 100000
            m = dict(sim_us=14000000,signals=rows,commands=sha(bytes([t])*7840),start=pin(start),states=pin(q))
            c[tool] = dict(motion=m,trace=dict(synthetic=pin([k,t])),
                           images=[sha(bytes([n])*wire.SIZE) for n in (k,k+50)])
    return profile


class TestHost(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = synthetic()

    def test_exact_resets(self):
        for draws in ([0]*8,[-2,0,1,4],[1,-1,1]):
            sums = sorted(sum(draw) for draw in product(draws,repeat=len(draws))) if len(draws)<8 else [0]
            self.assertEqual(report.interval(draws),[sums[(len(sums)-1)//40],sums[(39*len(sums)-1)//40]])

    def test_manifest_is_external(self):
        p = sdk.manifest('b'*64)
        self.assertEqual(len({x['key'] for x in p['roster']}),48)
        with self.assertRaises(ValueError):
            sdk.manifest(host.GATE)
        p['roster'][0]['event'] = 'a'
        with self.assertRaises(ValueError):
            sdk.check_plan(p,pin(p))

    def test_one_shot_capture(self):
        with patch.object(host,'controls',return_value=self.bank):
            p = sdk.manifest('f'*64)
            consumed = []
            s = sdk.Session(p,pin(p),0,consumed.append,echo)
            s.begin(self.bank[s.q]['start'])
            with self.assertRaises(ValueError):
                s.observe(16,lambda:bytes(wire.SIZE))
            with self.assertRaises(ValueError):
                s.observe(12,lambda:bytes(wire.SIZE))
            self.assertEqual(consumed,[s.key])

    def test_synthetic_full_chain(self):
        with patch.object(host,'controls',return_value=self.bank):
            p = sdk.manifest('f'*64)
            records,consumed = [],set()
            def spend(k):
                self.assertNotIn(k,consumed)
                consumed.add(k)
            for pos,q in enumerate(sdk.roster()):
                s = sdk.Session(p,pin(p),pos,spend,echo)
                c = self.bank[q]
                s.begin(c['start'])
                self.assertIsNone(s.observe(12,lambda:bytes([pos])*wire.SIZE))
                tool = s.observe(16,lambda:bytes([pos+50])*wire.SIZE)
                self.assertEqual(tool,'keep')
                self.assertIs(s.observe(280,lambda:bytes([pos+100])*wire.SIZE),True)
                motion = dict(c[tool]['motion'],key=s.key)
                trace = c[tool]['trace']
                row = s.finish(motion,trace,bytes(7840),lambda b:(deepcopy(motion),dict(trace),42))
                records.append(row)
            self.assertEqual(len(consumed),48*4)
            doc = dict(plan=p,records=records)
            rows = sdk.external(doc,pin(p),pin(doc))
            stats,details = report.compile_card(rows,records,{'source':'synthetic'})
            self.assertEqual(stats['all']['strict'],32)
            self.assertEqual(stats['robust']['strict']['sixes'],0)
            self.assertEqual(stats['all']['claim_vs_last']['fp'],16)
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/'output'
                data = report.artifacts(stats,details)
                report.emit(path,data,False)
                report.emit(path,data,True)
                (path/'card.json').write_bytes(b'{}')
                with self.assertRaises(ValueError):
                    report.emit(path,data,True)
            for bad in [records[:-1],[records[1]]+records[1:],list(reversed(records))]:
                with self.assertRaises(ValueError):
                    sdk.inspect(bad,p)
            for k,v in [('replayed','f'*64),('key',host.key(sdk.roster()[0])),('wall_ns',1),('ticks',[12,16,281])]:
                with self.assertRaises(ValueError):
                    sdk.inspect([{**records[0],k:v}]+records[1:],p)
            with self.assertRaises(ValueError):
                sdk.external(doc,pin(p),'c'*64)


if __name__=='__main__':
    unittest.main()
