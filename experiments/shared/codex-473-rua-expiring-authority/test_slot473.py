"""No launches. Boundary fixtures, malformed receipts, and static source/alias checks."""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import schedule473 as b
from schedule473 import slot

T = 50_000_000


def row(t,grip):
    return struct.pack('<7f', t/32.,*([.125]*5),grip)


class Deadline(unittest.TestCase):
    def setUp(self):
        self.a = row(0,-0.)
        self.b = row(5,-1.)
        self.left = self.a+b''.join(row(t,-1.) for t in (1,2,3,4))+self.b
        self.right = self.a+b''.join(row(t,1.) for t in (1,2,3,4))+self.b
        self.skill = self.a+row(8,1.)*2+row(8,-1.)*2+self.b
        self.src = (self.left,self.right,self.skill,1,4)

    def test_expiry_inclusive(self):
        for mode,u in [('full',T),('quarter',4*T)]:
            for ns,due in [(1,1),(u,1),(u+1,2),(3*u,3),(3*u+1,4),(4*u,4),(4*u+1,5),(20*u,20)]:
                a = slot.audit(*self.src,'last',ns,mode)
                self.assertEqual(a['required'],due)
                self.assertEqual(a['status'],'active' if due<4 else 'slot_expired' if due==4 else 'task_expired')
                self.assertEqual(a['first_authorized_tick'],2+due if due<4 else None)
                self.assertEqual(a['authority_ticks_left'],max(0,4-due))
                self.assertEqual(a['task_ticks_left'],max(0,5-due))

    def test_no_shift_or_axes_from_demo(self):
        a = slot.tapes(*self.src,'skill',3*T,'full')
        self.assertEqual(a[0], self.a+row(1,1.)+row(2,1.)+row(3,-1.)+row(4,-1.)+self.b)
        self.assertEqual(a[1],a[0])
        self.assertEqual(a[2],a[0][:-56]+row(4,1.)+self.b)
        self.assertEqual(slot.audit(*self.src,'skill',3*T,'full',received=a)['changed_vs_no_reply'],[0,1])

    def test_no_answer_does_not_consume_choice(self):
        for rule in slot.POLICIES:
            base,left,right = slot.tapes(*self.src,rule,100*T,'lockstep')
            self.assertEqual((left,right),(self.left,self.right))
            self.assertEqual(slot.tapes(*self.src,rule,4*T,'full'),(base,)*3)
            self.assertEqual(slot.tapes(*self.src,rule,5*T,'full'),(base,)*3)
            self.assertEqual(slot.tapes(*self.src,rule,T,'full')[0],base)

    def test_negative_zero(self):
        a = slot.tapes(*self.src,'last',T,'full')
        self.assertEqual(a[0],self.a+b''.join(row(t,-0.) for t in (1,2,3,4))+self.b)
        with self.assertRaises(ValueError):
            slot.audit(*self.src,'last',T,'full',received=(self.a+row(1,0.)+a[0][56:],*a[1:]))

    def test_receipt_order_horizon_slot(self):
        args = (*self.src,'last',T,'full')
        a = slot.tapes(*args)
        self.assertTrue(slot.audit(*args)['preview'])
        self.assertFalse(slot.audit(*args,received=a)['preview'])
        for edited in (a[:2],a[::-1],(a[0],self.left,a[2]),(a[0],a[1]+self.b,a[2]),(a[0],a[2],a[1])):
            with self.assertRaises(ValueError):
                slot.audit(*args,received=edited)
        with self.assertRaises(ValueError):
            slot.audit(*self.src,'last',4*T,'full',received=a)

    def test_bad_sources(self):
        for wrong in (self.right[28:],self.a+row(0,1.)+self.right[56:],self.left,
                      self.right[:-28]+self.a,self.right[:-28]+row(5,float('nan'))):
            with self.assertRaises(ValueError):
                slot.tapes(self.left,wrong,self.skill,1,4,'last',1,'full')
        for h,w in ((True,4),(1,False),(1,0),(0,4),(1,6)):
            with self.assertRaises(ValueError):
                slot.tapes(self.left,self.right,self.skill,h,w,'last',1,'full')
        with self.assertRaises(ValueError):
            slot.tapes(*self.src,'best',1,'full')


class Archived(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cells = b.d.originals()
        cls.plan = b.read(HERE/'plan.json')

    def test_plan(self):
        b.verify(self.plan,self.cells)
        self.assertEqual(len({k for r in self.plan['records'] for k in r['keys']}),96)
        self.assertEqual(len(self.plan['unique_treatments']),64)

    def test_bad_deadline(self):
        for attr in ('required','task_ticks_left','authority_ticks_left','first_authorized_tick'):
            x = deepcopy(self.plan)
            x['records'][0]['schedule'][attr] += 1
            with self.assertRaises(ValueError):
                b.verify(x,self.cells)

    def test_bad_alias(self):
        for idx in range(3):
            x = deepcopy(self.plan)
            x['records'][0]['keys'][idx] = x['records'][4]['keys'][idx]
            with self.assertRaises(ValueError):
                b.verify(x,self.cells)
        x = deepcopy(self.plan)
        x['records'][0]['schedule']['changed_vs_no_reply'] = [0,0]
        with self.assertRaises(ValueError):
            b.verify(x,self.cells)


if __name__=='__main__':
    unittest.main()
