from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from test507 import w,example,seal
from pilot507 import MODES,check


def verify(status):
    check(status['schema']=='core-settling-status-v1' and status['authorization']=='0d4494b6' and
          status['state']=='closed_incomplete' and status['comparison'] is None and
          status['matches_historical_reference'] is None and status['retry_allowed'] is False and
          status['policy_trials']==0 and status['stopped_at']=='host_health_guard_unknown_phase','status')
    states = ['confirmed','issued_without_receipt','not_issued','not_issued']
    first = '28977dddb1f53667744dde8ddfaaee3ea540f6afe361e1f0b121dbe4b391900c'
    check(status['runs']==[dict(jit=mode,state=s,receipt=first if i==0 else None)
                           for i,(mode,s) in enumerate(zip(MODES,states,strict=True))],'ticket status')
    check(not (HERE/'pilot.json').exists(), 'unregistered result')


class Status(unittest.TestCase):
    def test_closed(self):
        s=w.read(HERE/'status.json')
        verify(s)
        for key,value in [('retry_allowed',True),('comparison',0),('matches_historical_reference',False)]:
            with self.assertRaises(ValueError):
                verify({**s,key:value})
        s['runs'][1]['state']='confirmed'
        with self.assertRaises(ValueError):
            verify(s)

    def test_malformed_packet(self):
        with self.assertRaises(ValueError):
            w.unique([('jit','off'),('jit','on')])
        d=example()['packet']
        d['frames'][0]['pairs']=[[1,2],[1,2]]
        with self.assertRaises(ValueError):
            w.validate(seal(d))


if __name__=='__main__':
    unittest.main()
