from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
S = HERE.parents[2]/'scripts'
sys.path.insert(0,str(S))
import vla_diag_rua_move_budget as v


def counts(n,tool,delay=0,hold=0,stop=0,rejected=0):
    return dict(accepted_moves=n-stop-rejected,stop=stop,rejected=rejected,tool_ticks=tool,motion_ticks=tool,
                hold_ticks=hold,delay_ticks=delay,unique_responses=n,adjacent_repeats=0)


def ledger():
    result = dict(plan='unit-test',manifest_sha256=v.IDENTITY,agent=dict(simulator_imported=False),rows=[])
    for e in v.schedule()[0]:
        for t in (v.LOCK,v.LIVE):
            h = e['max_steps']
            # 100 ms service costs exactly one waiting tick on Pace.
            span = 20 if t==v.LOCK else 21
            n = (h+span-1)//span
            wait = n if t==v.LIVE else 0
            result['rows'].append(dict(episode_id=e['episode_id'],track=t,strict=False,grasped=False,
                counts=counts(n,h-wait,wait),cpu=dict(passed=True,handover_match=True,score_match=True,
                terminal_state_exact=True),handover=v.pin(e['pair_group_id']),terminal='a'*64,
                actions_sha256='b'*64,calls_sha256='c'*64,latency_ms=[100.]*n,wall_ms=100.*n))
    return result


class Tests(unittest.TestCase):
    def test_accept(self):
        for k in range(21):
            d = v.delivery(counts(2,20+k,20-k),2,40)
            self.assertEqual(d,dict(full=1+int(k==20),partial=int(0<k<20),zero=int(k==0),missing_ticks=20-k))
        # STOP absorbs the remaining horizon; a rejection is not a MOVE.
        self.assertEqual(v.delivery(counts(3,20,1,59,1,1),3,80)['full'],1)
        self.assertEqual(v.delivery(counts(2,20,1,19,rejected=1),2,40)['partial'],0)
        self.assertEqual(v.delivery(counts(2,19,1,20,rejected=1),2,40)['partial'],1)
        self.assertEqual(v.delivery(counts(1,0,0,40,stop=1),1,40)['zero'],0)
        self.assertEqual(v.delivery(counts(2,0,20,20,rejected=1),2,40)['zero'],1)

    def test_inconsistent(self):
        for c in [counts(2,19,2,19,rejected=1),counts(2,10,0,30,stop=1),counts(2,40,1),
                  counts(2,0,22,18,rejected=2),dict(counts(2,40),motion_ticks=41),
                  dict(counts(2,40),accepted_moves=True)]:
            with self.assertRaises(ValueError):
                v.delivery(c,2,40)

    def test_boundary(self):
        for us,d in [(49999,(0,0)),(50000,(0,1)),(50001,(1,1)),(100000,(1,2)),(2500000,(49,49)),(9000000,(49,49))]:
            self.assertEqual(v.wait_range(us),d)
        v.check_wait(v.LIVE,[50000],20,1)
        v.check_wait(v.LIVE,[2500000],20,20)
        with self.assertRaises(ValueError):
            v.check_wait(v.LIVE,[2500000,1000],40,20)
        with self.assertRaises(ValueError):
            v.check_wait(v.LOCK,[100000],20,1)
        with self.assertRaises(ValueError):
            v.microseconds(1.0005)

    def test_components(self):
        x,y = dict(calls=5,worker_us=50),dict(calls=3,worker_us=36)
        self.assertEqual(v.split(x,y),(-22,8))
        self.assertEqual(v.split(y,x),(22,-8))
        b = dict(calls=3,worker_us=35)
        self.assertEqual(v.split(x,b),(-Fraction(65,3),Fraction(20,3)))

    def test_coverage_and_order(self):
        d=ledger()
        a=v.build(d,'fixture')
        d['rows'].reverse()
        self.assertEqual(v.build(d,'fixture'),a)
        self.assertEqual(a['all']['mean_component_us'],0.)
        self.assertEqual(a['all']['less_time_not_faster'],a['all']['fewer_calls'])
        self.assertEqual(a['by_probe']['C3a_displacement']['conditions'],15)
        self.assertIsNone(a['whole_episode_wall_s'])

    def test_bad_ledger(self):
        for k in ('handover','duplicate','missing','cpu','time','wait','counts','manifest','same_layout'):
            d=ledger()
            r=d['rows'][1]
            if k=='handover': r['handover']='0'*64
            elif k=='duplicate': d['rows'].append(r)
            elif k=='missing': d['rows'].pop()
            elif k=='cpu': r['cpu']['passed']=1
            elif k=='time': r['wall_ms']-=.5
            elif k=='wait': r['latency_ms']=[1.]*len(r['latency_ms']);r['wall_ms']=len(r['latency_ms'])
            elif k=='counts': r['counts']['motion_ticks']=-1
            elif k=='manifest': d['manifest_sha256']='0'*64
            else:
                for x in d['rows']:
                    if 'C3a_' in x['episode_id']:
                        x['handover']='f'*64
            with self.subTest(k=k),self.assertRaises(ValueError):
                v.build(d,'fixture')

    def test_cli(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'ledger.json'
            path.write_bytes(json.dumps(ledger()).encode())
            cmd=[sys.executable,'-B','-I','-S',str(S/'vla_diag_rua.py'),'move-budget','--ledger',str(path)]
            valid=cmd+['--sha256',sha256(path.read_bytes()).hexdigest()]
            self.assertEqual(json.loads(subprocess.check_output(valid))['all']['conditions'],39)
            self.assertIn(b'MOVE full',subprocess.check_output(valid+['--text']))
            for bad in (cmd,cmd+['--sha256','0'*64]):
                self.assertNotEqual(subprocess.run(bad,capture_output=True).returncode,0)


if __name__=='__main__':
    unittest.main()
