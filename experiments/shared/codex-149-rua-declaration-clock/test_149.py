import unittest

import numpy as np

from card149 import measured_floor
from vla_diag_rua_declaration import DeclarationWindow
from vla_diag_rua_hybrid import Frames, INPUTS


class Contract(unittest.TestCase):
    def setUp(self):
        self.time = 100
        self.h = self.make()
        self.frames = ('front','wrist')

    def make(self,cameras=('front','wrist')):
        initial = dict(zip(INPUTS[2:],(np.zeros(3),np.array([0.,0.,0.,1.]),np.zeros(2))))
        def sensor(c):
            self.time += 2
            return np.full((256,256,3),1 if c=='front' else 2,np.uint8)
        def step(u):
            self.time += 1
            return initial
        frames = Frames(sensor,lambda t,c,p,rgb:rgb if c=='wrist' else rgb*0,version='test',
                        permissions={'public':['front','wrist']})
        return DeclarationWindow('synthetic',initial,step,budget=2,wall_ns=20,frames=frames,
                                 cameras=cameras,profile='public',clock=lambda:self.time)

    def close(self,role='skill'):
        token = self.h.issue(role,2,frame=0)
        return self.h.submit(token,[[0.]*7]*2)

    def test_one_clock(self):
        self.close()
        self.time += 3
        t,views = self.h.begin_declaration(frame=2)
        self.assertEqual(tuple(views),self.frames)
        self.assertTrue(np.all(views['front']==0) and np.all(views['wrist']==2))
        self.assertEqual(self.h.declaration_status(t)['status'],'waiting')
        self.time += 6
        r = self.h.finish_declaration(t,'DONE')
        self.assertEqual(r,dict(status='received',choice='DONE',frame=2,delivered=2,sensor_ns=4,
                               control_ns=2,elapsed_ns=15,reply_interval_ns=6,other_terminal_ns=3,wall_reached=False))
        r['choice'] = 'FAILED'
        self.assertEqual(self.h.declaration_status(t)['choice'],'DONE')
        self.assertRaises(ValueError,self.h.finish_declaration,t,'FAILED')
        self.assertRaises(ValueError,self.h.begin_declaration,frame=2)
        self.assertRaises(ValueError,self.h.issue,'direct',1,frame=2)
        self.assertFalse(self.h.availability()['can_issue'])

    def test_expiry_during_second_image(self):
        self.close()
        self.time = 116
        t,views = self.h.begin_declaration(frame=2)
        self.assertIsNone(views)
        r = self.h.declaration_status(t)
        self.assertEqual((r['status'],r['delivered'],r['sensor_ns']),('sensor_expired',0,4))
        self.assertRaises(ValueError,self.h.finish_declaration,t,'DONE')
        self.assertRaises(ValueError,self.h.begin_declaration,frame=2)

    def test_late_reply(self):
        self.close('direct')
        t,_ = self.h.begin_declaration(frame=2)
        self.time = 120
        r = self.h.finish_declaration(t,'DONE')
        self.assertEqual((r['status'],r['choice'],r['elapsed_ns']),('reply_expired',None,20))
        self.assertTrue(r['wall_reached'])
        self.assertEqual(self.h.tick,2)

    def test_missing_is_not_failed(self):
        self.close()
        t,_ = self.h.begin_declaration(frame=2)
        r = self.h.finish_declaration(t,None)
        self.assertEqual((r['status'],r['choice']),('not_received',None))
        self.assertRaises(ValueError,self.h.finish_declaration,t,'DONE')

    def test_unknown_and_invalid(self):
        self.close()
        t,_ = self.h.begin_declaration(frame=2)
        self.assertRaises(ValueError,self.h.finish_declaration,t+'x','DONE')
        self.assertEqual(self.h.declaration_status(None)['status'],'unknown')
        r = self.h.finish_declaration(t,'done!')
        self.assertEqual((r['status'],r['choice']),('invalid',None))

    def test_permissions_and_early_call(self):
        self.assertRaises(ValueError,self.make,())
        self.assertRaises(ValueError,self.make,('front','front'))
        self.h = self.make(('front','private'))
        self.assertRaises(ValueError,self.h.begin_declaration,frame=0)
        self.close()
        self.assertRaises(ValueError,self.h.read_final,'front',frame=2,profile='public')
        self.assertRaises(ValueError,self.h.begin_declaration,frame=1)
        self.assertRaisesRegex(ValueError,'camera denied',self.h.begin_declaration,frame=2)
        self.assertRaises(ValueError,self.h.begin_declaration,frame=2)

    def test_clock_failure_stays_closed(self):
        self.close()
        t,_ = self.h.begin_declaration(frame=2)
        self.time = 101
        self.assertRaises(ValueError,self.h.availability)
        self.time = 110
        self.assertEqual(self.h.declaration_status(t)['status'],'clock_error')
        self.assertRaises(ValueError,self.h.finish_declaration,t,'DONE')

    def test_partial_command_expiry(self):
        self.time = 119
        self.assertEqual(self.close()['executed'],1)
        self.assertRaises(ValueError,self.h.begin_declaration,frame=1)


class Historical(unittest.TestCase):
    def test_published_times(self):
        import card149
        x = card149.check()
        self.assertEqual(card149.sha(card149.encode(x)),
                         '00e9b50702a32ef0b4014f7684a20cd30d809ea57b2647760bc333c19c5ea4f1')
        self.assertFalse(x['live_deadline_identified'])
        t = x['transfer']
        self.assertEqual([t[k]['crossing'] for k in ('normal','interrupted','all')],[10,11,21])
        self.assertEqual(t['all']['measured_ns'],t['all']['other_measured_ns']+t['all']['wait_ns'])
        self.assertEqual(t['all']['crossed_by_final_segment']['verified_done'],2)

    def test_wait_not_added_twice(self):
        args = dict(control_ns=9,post_ns=5,waits_ns=[1,2,3,4],reference_ns=14)
        x = measured_floor(**args)
        self.assertEqual((x['wait_ns'],x['measured_ns'],x['other_measured_ns']),(10,14,4))
        self.assertTrue(x['crossing'])
        self.assertFalse(measured_floor(**dict(args,control_ns=14))['crossing'])
        for bad in ([1,2,3,6],[1,2,10,1],[1,2,3],[1,True,3,4]):
            self.assertRaises(ValueError,measured_floor,**dict(args,waits_ns=bad))


if __name__=='__main__':
    unittest.main()
