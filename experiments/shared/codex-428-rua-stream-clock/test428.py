"""Clock-only adversarial tests. No benchmark input, worker or simulator is needed."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_stream_clock as m
from vla_diag_rua_stream_clock import N,SPAN,STEP


class Clock:
    def __init__(self,delay=0):
        self.t = 0
        self.delay = delay
        self.queries = 0

    def clock(self):
        return self.t

    def sleep(self,seconds):
        self.t += round(seconds*1e9)+self.delay

    def __enter__(self):
        return self

    def __exit__(self,*args):
        pass

    def submit(self,fn,packet,upper,skill,h,origin):
        self.queries += 1
        self.ready = self.t+(STEP if self.queries!=2 else 3*STEP+1)
        who,block = m.fixture_reply(self.queries,self.t//STEP)
        self.reply = block,dict(start_ns=self.t,upper_ns=100,skill_ns=100 if who=='skill' else 0,
                                skill_at_ns=self.t+200 if who=='skill' else None,writer=who,
                                selected=m.sha(block),ready_ns=self.ready)
        return self

    def wait(self,fs,timeout):
        due = self.t+round(timeout*1e9)
        self.t = min(due,self.ready)
        return (fs,[]) if self.t==self.ready else ([],fs)

    def result(self):
        self.t = max(self.t,self.ready)
        return self.reply


def simulate(delay=0):
    c = Clock(delay)
    with patch.multiple(m,ThreadPoolExecutor=lambda **kw:c,wait=c.wait,clock=c.clock,sleep=c.sleep):
        return m.live(20,None,None)


class Schedule(unittest.TestCase):
    def test_deadline(self):
        for i in range(1,281):
            for d in (-1,0,1):
                first = i-1+(d>0)
                self.assertEqual(m.slot(0,i*STEP+d,20),(first,min(20,N-first)))
        self.assertEqual(m.slot(275,SPAN+1,10),(280,0))
        for args in ((0,-1,20),(0,True,20),(0,1,21),(280,SPAN,1),(1,STEP-1,5),(0,m.LIMIT,5)):
            with self.assertRaises(ValueError):
                m.slot(*args)

    def test_real_grants_virtual_clock(self):
        t,s = simulate()
        r = m.audit(t,20,True,demo=True,samples=s)
        self.assertEqual((r['holds'],r['while_pending'],r['truncated'],r['returns']),(3,3,1,3))
        self.assertEqual(r['next_tick'],dict(skill=1,direct=1,hold=1,terminal=0))
        self.assertEqual(s[20:23],[b'\0'*24+s[19][-4:]]*3)
        self.assertEqual(t['rows'][-1]['count'],17)
        self.assertEqual(r['max_action_age_ns'],23*STEP)

    def test_missed_tick_or_unknown_write(self):
        with self.assertRaisesRegex(ValueError,'host missed'):
            simulate(STEP)
        with patch.object(m.fixture.Sink,'write',side_effect=RuntimeError('uncertain write')) as fn:
            with self.assertRaisesRegex(RuntimeError,'uncertain write'):
                simulate()
            self.assertEqual(fn.call_count,1)

    def test_late_delegation(self):
        c = Clock()
        def upper(packet,deadline):
            c.t = SPAN
            return None,c.t
        with patch.object(m,'clock',c.clock):
            data,r = m.decision(b'one',upper,lambda *a:self.fail('expired skill'),20,0)
        self.assertEqual((data,r['writer'],r['skill_ns']),(b'','expired',0))

    def test_single_packet(self):
        packets = []
        def upper(packet,deadline):
            packets.append(packet)
            return None,1
        def skill(packet,deadline):
            packets.append(packet)
            return np.zeros((20,7),np.float32),1
        m.decision(b'one',upper,skill,20,m.clock())
        self.assertEqual(packets,[b'one',b'one'])
        with self.assertRaises(ValueError):
            m.decision(b'one',upper,None,20,m.clock())
        with self.assertRaises(ValueError):
            m.decision(b'one',upper,upper,20,m.clock())

    def test_corruption(self):
        trace,s = simulate()
        for edit in (lambda q:q['grants'].pop(),lambda q:q['writes_ns'].__setitem__(1,STEP),
                     lambda q:q['rows'][1].update(packet='0'*64),lambda q:q['rows'][1].update(count=19),
                     lambda q:q['rows'][1].update(received_ns=23*STEP),lambda q:q['camera'].update(samples=99),
                     lambda q:q['rows'][-1].update(selected='3'*64)):
            changed = deepcopy(trace)
            edit(changed)
            with self.assertRaises(ValueError):
                m.audit(changed,20,True,demo=True,samples=s)
        s[20] = b'\0'*28
        with self.assertRaises(ValueError):
            m.audit(trace,20,True,demo=True,samples=s)

    def test_no_accepted_output(self):
        raw = b'\0'*24+m.START_GRIP
        t = dict(grants=[],camera=dict(samples=2,service_ns=1,reused_packet_images=0),commands=m.sha(raw*N),
                 writes_ns=[i*STEP for i in range(1,N+1)],loop_ns=SPAN+1,drained_ns=SPAN+8,
                 rows=[dict(frame=0,observation_ns=0,start_ns=1,received_ns=SPAN+5,ready_ns=SPAN+2,
                            first=N,count=0,packet=m.fixture.expected_packet(0),upper_ns=SPAN+1,skill_ns=0,
                            writer='expired',skill_at_ns=None,selected=m.sha(b''),applied=m.sha(b''))])
        r = m.audit(t,20,True,samples=[raw]*N)
        self.assertEqual((r['holds'],r['no_write'],r['returns'],r['max_action_age_ns']),(N,1,0,None))


if __name__=='__main__':
    unittest.main()
