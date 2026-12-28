"""Use the actual trusted writer window with an in-memory plant."""
import unittest
import card216 as c
from vla_diag_rua_deadline import CommandWindow


class TestGuard(unittest.TestCase):
    def window(self):
        obs = dict(robot0_eef_pos=[0.,0.,0.],robot0_eef_quat=[0.,0.,0.,1.],robot0_gripper_qpos=[0.,0.])
        self.applied = []
        def step(u):
            self.applied.append(u.copy())
            return obs
        return CommandWindow('slide',obs,step,budget=4,wall_ns=10000,clock=lambda:1)

    def test_fresh_ticket_is_not_fresh_action(self):
        host = self.window()
        events = [[0,'slide'],[2,'stop']]
        guard = c.lineage.Schedule(host,'case',events)
        events[1][1] = 'ignore'
        action = [0.]*6+[1.]
        text,old,left = guard.current()
        self.assertEqual((text,left),('slide',2))
        with self.assertRaises(ValueError):
            guard.issue('skill',3,frame=0,origin=old)
        ticket = guard.issue('skill',2,frame=0,origin=old)
        self.assertEqual(host.submit(ticket,[action]*2)['executed'],2)
        self.assertTrue(host.grants[0]['returned'])
        text,new,left = guard.current()
        self.assertEqual((text,left),('stop',2))
        for who in ('direct','skill'):
            with self.assertRaises(ValueError):
                guard.issue(who,1,frame=2,origin=old)
        self.assertEqual(len(self.applied),2)
        self.assertTrue(host.availability()['can_issue'])
        next_ticket = guard.issue('direct',2,frame=2,origin=new)
        with self.assertRaises(ValueError):
            host.submit(ticket,[action]*2)
        self.assertEqual(host.submit(next_ticket,[action]*2)['executed'],2)
        self.assertEqual(len(self.applied),4)
        with self.assertRaises(ValueError):
            guard.current()

    def test_invalid_boundaries(self):
        for bad in ([],[[1,'late']],[[0,'a'],[4,'b']],[[0,'a'],[2,'b'],[2,'c']],[[0,'a'],[True,'b']]):
            with self.assertRaises(ValueError):
                c.lineage.Schedule(self.window(),'case',bad)
        s = c.lineage.Schedule(self.window(),'test',[[0,'slide']])
        with self.assertRaises(ValueError):
            s.issue('skill',1,frame=1,origin=s.current()[1])


if __name__=='__main__':
    unittest.main()
