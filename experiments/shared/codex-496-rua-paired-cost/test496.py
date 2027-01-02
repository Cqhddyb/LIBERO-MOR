from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path[:0] = [str(SCRIPTS),str(HERE)]
import vla_diag_rua_paired_cost as costs
from vla_diag_pair_host import digest, read, save
from audit496 import audit


def sample(left,skill,cam=1,other=5):
    blocks = [dict(upper_ns=x,skill_ns=y,writer='skill' if y else 'direct') for x,y in zip(left,skill,strict=True)]
    n = sum(bool(x) for x in skill)
    camera = dict(ns=cam,requests=2*(len(left)+n),captures=2*len(left),hits=2*n)
    wait = sum(left)+sum(skill)
    return dict(trace=dict(blocks=blocks,camera=camera,grants=[{}]*n,replay_ns=1000),
                record=dict(wait_ns=wait,wall_ns=wait+cam+other,sim_us=14000000))


class Clocks(unittest.TestCase):
    def test_strict_threshold_and_rank(self):
        self.assertIsNone(costs.distribution([])['p50_ns'])
        d = costs.distribution([50_000_000]*19+[50_000_001])
        self.assertEqual((d['p95_ns'],d['over_50ms']),(50_000_000,1))
        self.assertEqual(costs.distribution([90,10])['p50_ns'],10)
        for k in [True,-1,0,1.0]:
            with self.assertRaises(ValueError):
                costs.distribution([k])

    def test_return_at_budget_end(self):
        a = costs.account(sample([1,2,3,4],[5,6,0,7]))
        s = costs.side([a])
        self.assertEqual((s['total']['returned'],s['total']['actionable']),(3,2))
        self.assertEqual(s['calls']['to_direct']['sum_ns'],3)
        self.assertEqual(s['calls']['redelegate']['sum_ns'],8)
        self.assertEqual(s['calls']['after_return']['sum_ns'],11)
        self.assertEqual(s['total']['wall_ns'],34)

    def test_reversal(self):
        a,_ = costs.account(sample([3],[0],cam=2,other=40))
        b,_ = costs.account(sample([4],[4],cam=3,other=10))
        s = costs.contrast(a,b)
        self.assertEqual(s['direction'],'opposite')
        self.assertEqual(s['delta']['wall_ns'],-24)
        self.assertEqual(s['delta']['wait_ns'],5)
        self.assertEqual(costs.contrast(b,b)['direction'],'tie')
        self.assertEqual(costs.contrast(b,a)['delta']['wall_ns'],24)
        with self.assertRaises(ValueError):
            costs.contrast(a,dict(b,sim_ns=1))

    def test_bounds(self):
        u = sample([2],[0])
        for k,v in [('wall_ns',3),('wait_ns',1)]:
            with self.assertRaises(ValueError):
                costs.account(dict(u,record={**u['record'],k:v}))

    def test_public_recount(self):
        archive = read(HERE/'card.json')
        audit(archive)
        archive['carry']['phases']['pilot']['rows'][0]['left']['wait_ns'] += 1
        with self.assertRaises(ValueError):
            audit(archive)

    def test_native_cli_and_mismatch(self):
        sides = costs.match.archive('441')
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            out = folder/'clock.json'
            args = [sys.executable,'-B','-I','-S',str(SCRIPTS/'vla_diag_rua.py'),'compare','--cost','--out',str(out)]
            for kind,name in [('left','keep'),('right','open')]:
                plan,pin,ev,seal = sides[name]
                x,y = folder/(name+'.json'),folder/(name+'.ev.json')
                save(x,plan)
                save(y,ev)
                args.extend(['--'+kind,str(x),pin,str(y),seal])
            self.assertNotEqual(subprocess.run([*args,'--switch-window'],capture_output=True).returncode,0)
            self.assertNotEqual(subprocess.run([*args,'--expect','0'*64],capture_output=True).returncode,0)
            self.assertFalse(out.exists())
            res = subprocess.run([*args,'--text'],capture_output=True,check=True)
            self.assertIn(b'no equal-path comparisons',res.stdout)
            self.assertEqual(read(out)['submission'],read(HERE/'card.json')['changed_lift'])
            self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0)

    def test_cross_clock_conflict(self):
        sides = costs.match.archive('441')
        plan,pin,ev,_ = deepcopy(sides['open'])
        ev['units'][0]['record']['wait_ns'] += 1
        with self.assertRaises(ValueError):
            costs.evaluate(sides['keep'],(plan,pin,ev,digest(ev)))


if __name__=='__main__':
    unittest.main()
