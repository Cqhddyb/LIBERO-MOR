"""Synthetic receiver clocks; no imports of the simulator or policy workers."""
import copy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE)]
import vla_diag_rua_service_queue as q
from vla_diag_rua_service_queue import STEP, bench
import probe497


def fixture(slots=1):
    # The first four upper jobs on each fixture are disjoint. The fifth has a
    # common barrier at 4 s: exactly 3 peer deadlines while lane 0 holds one slot.
    lanes = []
    for i in range(3):
        rows,calls = [],[]
        for j in range(5):
            if j == 4:
                t = 4_000_000_000
                join,leave = t+100,t+200
                queue = t if not i else leave
                enter = queue if not i or slots == 3 else t+180_000_500+200*i
                start = max(enter,leave)
            else:
                t = (3*j+i)*250_000_000
                queue,enter = t,t+10
                start = join = leave = enter
            delay = q.span(i,j)
            call = dict(queued=queue,acquired=enter,join=join,leave=leave,delay=start,resume=start+delay,
                        invoke=start+delay+10,reply=start+delay+40,released=start+delay+50,
                        slot=i%slots,packet=bench.digest([i,j]))
            row = dict(frame=t//STEP, first=(call['released']+10)//STEP, upper=t, answer=call['released']+10,
                       writer='skill',packet=call['packet'],upper_ns=25,render=t,images=t,snapshot=t,frozen=t)
            calls.append(call)
            rows.append(row)
        lanes.append(dict(trace=dict(rows=rows),origin_ns=0,calls=calls))
    return lanes


class Test497(unittest.TestCase):
    def test_prior_replay_contract(self):
        self.assertEqual(bench.digest(bench.contract()),q.BASE)
        self.assertTrue(bench.verify(bench.read(bench.KIT/'parallel.json'))['passed'])
        self.assertIsNone(q.contract()['policy_score'])

    def test_one_versus_three(self):
        for s in (3,1):
            items = fixture(s)
            groups = q.schedule(items,s)
            for i in (1,2):
                held = 3 if s == 1 else 0
                ans = q.attribute(items[i],groups,held+2*(i==1))
                self.assertEqual(ans['burst']['queue_busy'],held)
                self.assertEqual(sum(ans['burst'].values()),held)
            self.assertEqual(q.attribute(items[0],groups,3)['burst']['injected'],3)

    def test_boundary_and_gap(self):
        c = fixture()[1]['calls'][4]
        t = c['queued']
        used = {0:[(t,t+2,0,4)]}
        self.assertEqual(q.category(c,t-1,used),'sync')
        self.assertEqual(q.category(c,t,used),'queue_busy')
        self.assertEqual(q.category(c,t+2,used),'queue_unconfirmed')
        self.assertEqual(q.category(c,c['acquired'],used),'other')
        self.assertEqual(q.category(c,c['invoke'],used),'worker')
        self.assertEqual(q.category(c,c['reply'],used),'other')

    def test_partial_capacity(self):
        c = fixture()[1]['calls'][4]
        t = c['queued']
        self.assertEqual(q.category(c,t,{0:[(t,t+5,0,4)],1:[],2:[]}), 'queue_unconfirmed')

    def test_indexed_contract(self):
        for key,v in [('packet','foreign'),('slot',True),('queued',True),('join',-5),('leave',4_000_000_050),
                      ('reply',4_000_000_000),('acquired',4_000_000_010),('released',8_000_000_000)]:
            with self.subTest(key=key):
                lanes = fixture()
                lanes[1]['calls'][-1][key] = v
                with self.assertRaises(ValueError):
                    q.schedule(lanes,1)

    def test_capacity_violation(self):
        items = fixture(3)
        for i in (1,2):
            for c in items[i]['calls']:
                c['slot'] = 0
        with self.assertRaisesRegex(ValueError,'overlapping'):
            q.schedule(items,1)

    def test_early_release(self):
        items = fixture()
        items[0]['calls'][-1]['resume'] -= 1
        with self.assertRaisesRegex(ValueError,'delay'):
            q.schedule(items,1)

    def test_no_meeting(self):
        items = fixture()
        c = items[2]['calls'][-1]
        c['join'], c['leave'], c['queued'] = 4_000_000_500,4_000_000_550,4_000_000_560
        with self.assertRaisesRegex(ValueError,'never met'):
            q.schedule(items,1)

    def test_unasked_and_missing(self):
        items = fixture()
        items[0]['trace']['rows'].append(dict(writer='unasked'))
        q.schedule(items,1)
        with self.assertRaises(ValueError):
            q.attribute(items[0],q.schedule(items,1),4)
        items[0]['calls'].pop()
        with self.assertRaises(ValueError):
            q.schedule(items,1)

    def test_three_arms_needed(self):
        original = bench.read(bench.KIT/'parallel.json')
        damaged = copy.deepcopy(original)
        damaged['instances'].pop()
        with self.assertRaises(ValueError):
            q.arm(dict(slots=3,**damaged),3)
        with self.assertRaises(ValueError):
            q.arm(dict(slots=3,**original),1)

    def test_incomplete_or_unknown(self):
        with self.assertRaises(ValueError):
            q.verify(dict(plan=q.contract(),arms=[]))
        r = bench.read(bench.KIT/'parallel.json')
        r['instances'][2] = dict(stage='skill',origin_ns=0,error='5'*64)
        with self.assertRaisesRegex(ValueError,'unqualified'):
            q.arm(dict(slots=3,**r),3)


if __name__=='__main__':
    unittest.main()
