"""Exercise the same external interface with one archived quorum, never new trials."""
from copy import deepcopy
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from archive495 import roles, encode, read, pin, source


class Inputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        plan,events = source.inputs()
        start = next(r['start_id'] for r in plan['requests'] if len(r['predicates'])==1)
        requests = [r for r in plan['requests'] if r['start_id']==start and len(r['predicates'])==1]
        ids = {r['request_id'] for r in requests}
        cls.plan = dict(plan,requests=requests)
        events = {k:[v for v in group if v['request'] in ids] for k,group in events['observations'].items()}
        cls.log = dict(plan=pin(cls.plan),observations=events)
        keys = {e['key'] for group in events.values() for e in group}
        cls.trials = [r for r in source.singles() if r['key'] in keys]

    def test_partial_or_modified(self):
        a,b = pin(self.plan),pin(self.log)
        for trials in (self.trials[:-1],self.trials+self.trials[:1],[dict(self.trials[0],goal='opposite'),*self.trials[1:]]):
            with self.assertRaises(ValueError):
                roles.score(self.plan,a,self.log,b,trials)
        log = deepcopy(self.log)
        log['observations']['tbd'][0]['reset'] = 'd'*64
        with self.assertRaises(ValueError):
            roles.score(self.plan,a,log,pin(log),self.trials)

    def test_body_substitution_even_when_resealed(self):
        log,trials = deepcopy((self.log,self.trials))
        event = log['observations']['molmo'][0]
        trial = next(t for t in trials if t['key']==event['key'])
        bodies = trial['physical']['process']['collateral']['by_body']
        bodies['not_a_registered_object'] = bodies.pop(next(iter(bodies)))
        trial['replay'] = event['replay'] = pin(trial['physical'])
        event['raw'] = pin(trial)
        with self.assertRaises(ValueError):
            roles.score(self.plan,pin(self.plan),log,pin(log),trials)

    def test_cli(self):
        result = roles.score(self.plan,pin(self.plan),self.log,pin(self.log),self.trials)
        self.assertTrue(all(x['full']['directions']==4 and x['full']['edges']==2 for x in result['peers'].values()))
        with tempfile.TemporaryDirectory() as d:
            paths = [Path(d)/(name+'.json.gz') for name in ('plan','log','trials')]
            for path,value in zip(paths,[self.plan,self.log,self.trials[::-1]],strict=True):
                path.write_bytes(gzip.compress(encode(value)))
            out = Path(d)/'result.json'
            cmd = [sys.executable,'-B','-I','-S',roles.__file__,*map(str,paths),'--plan-pin',pin(self.plan),
                   '--events-pin',pin(self.log),'--out',str(out)]
            subprocess.run(cmd,capture_output=True,check=True)
            self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            self.assertEqual(result,read(out))


if __name__=='__main__':
    unittest.main()
