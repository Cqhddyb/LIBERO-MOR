from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import exam150 as e
import live150 as l


class Design(unittest.TestCase):
    def test_order_and_shared_prefix(self):
        specs = e.grid()
        self.assertEqual(Counter(x['camera'] for x in specs[4::2]),dict(cache=4,repeat=4))
        self.assertEqual([x['route'] for x in specs[::4]],['ap','ap','ar','bp','br'])
        for i in range(0,20,2):
            a,b = specs[i:i+2]
            self.assertNotEqual(a['camera'],b['camera'])
            self.assertEqual(a['sources'],b['sources'])
            self.assertEqual(e.context(i,[]),e.context(i+1,[]))
            self.assertEqual(e.context(i,['RETRY']),e.context(i+1,['RETRY']))
            self.assertEqual(a['fault'],bool(i%4))
        for k in (-1,20,True):
            self.assertRaises(ValueError,e.label,k)
        for c in (['INVALID'],['RETRY','DONE']):
            self.assertRaises(ValueError,e.context,1,c)

    def test_metadata_and_views_before_dispatch(self):
        rgb = np.zeros((2,256,256,3),np.uint8)
        meta,_ = e.context(0,[])
        packet = e.live.wire.pack(meta,rgb)
        self.assertRaises(ValueError,e.authorize,0,[],packet)
        with patch.object(e,'context',return_value=(meta,dict(rgb=e.live.rgb_pins(rgb)))):
            self.assertEqual(e.authorize(0,[],packet)[0],2)
            wrong = e.live.wire.pack(dict(meta,opening=0.1),rgb)
            self.assertRaises(ValueError,e.authorize,0,[],wrong)
            self.assertRaises(ValueError,e.authorize,0,[],e.encode(dict(meta=meta,rgb='',fault=False)))
        with patch.object(e,'authorize',side_effect=ValueError('bad query')):
            self.assertRaises(ValueError,e.session,0,lambda _:packet,lambda _:self.fail('leak'),'')

    def test_irreversible_dispatch(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            e.save(root/'0.pending',e.label(0)[0])
            self.assertRaises(FileExistsError,e.run,root,[],[],phase='pilot')
            self.assertRaises(ValueError,e.run,root,[],[],phase='transfer',pilot_pin='0'*64)
            self.assertRaises(FileExistsError,e.save,root/'0.pending',{})

    def test_budget_reached_before_first_delivery(self):
        s = e.label(0)[0]
        p = dict(ticks=0,end='sensor_expired',decision=None,reference=0,wall_ns=e.r.LIMIT,
                 final=None,calls=[],prefix=e.r.prefix([],[],[],0),direct=0,grants=0,returns=0,
                 wait_ns=0,requests=0,captures=0,hits=0,received=0,views=[])
        e.check_motion(s,p)
        e.check_terminal(p)
        for changed in (dict(ticks=1),dict(grants=1),dict(wall_ns=e.r.LIMIT-1),dict(hits=1)):
            self.assertRaises(ValueError,e.check_motion,s,dict(p,**changed))

    def test_expiry_during_terminal_wait(self):
        limit = e.r.LIMIT
        f = dict(frame=280,status='reply_expired',choice=None,delivered=2,elapsed_ns=limit,
                 wall_reached=True,control_ns=limit-10,sensor_ns=2,other_terminal_ns=1,reply_interval_ns=7)
        calls = [dict(returned_ns=limit-30),dict(started_ns=limit-5,reply=dict(choice='DONE'))]
        p = dict(final=f,calls=calls,ticks=280,end='terminal_reply_expired',wall_ns=limit,received=168,requests=170)
        e.check_terminal(p)
        for changed in (dict(choice='DONE'),dict(status='received'),dict(delivered=1),dict(reply_interval_ns=8)):
            self.assertRaises(ValueError,e.check_terminal,dict(p,final=dict(f,**changed)))
        blocked = dict(f,status='sensor_expired',delivered=0,reply_interval_ns=0,sensor_ns=9)
        e.check_terminal(dict(p,final=blocked,calls=calls[:1],end='terminal_sensor_expired',requests=169))
        self.assertRaises(ValueError,e.check_terminal,dict(p,final=blocked,end='terminal_sensor_expired'))

    def test_shared_prefix_only(self):
        def arm(branch,first,terminal):
            return dict(physics=dict(primary=dict(reference=branch,ticks=280,prefix=branch,views=['x']*50+[branch],
                        calls=[dict(reply=dict(query=v)) for v in (first,terminal)])))
        left = arm(0,'a','b')
        e.check_pair(left,arm(1,'a','c'))
        self.assertRaises(ValueError,e.check_pair,left,arm(0,'a','c'))
        self.assertRaises(ValueError,e.check_pair,left,arm(1,'d','b'))


if __name__=='__main__':
    unittest.main()
