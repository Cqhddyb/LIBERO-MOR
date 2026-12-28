from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
from vla_diag_rua_replies import Delivery, Question, ReplyBatch


def q(i=0,limit=99):
    return Question(str(i),'run-'+str(i),240,'release','a'*64,('RETRACT','RETRY'),limit)


class Mailbox(unittest.TestCase):
    def test_reversed_matching_payloads(self):
        a,b = q(),q(1)
        batch = ReplyBatch([a,b],clock=lambda:2)
        x,y = batch.tickets
        batch.receive(y,sent=b,answer='RETRY')
        self.assertRaises(LookupError,batch.take,x,current=a)
        self.assertEqual(batch.take(y,current=b),Delivery(b,'accepted','RETRY'))
        batch.receive(x,sent=a,answer='RETRACT')
        self.assertEqual(batch.take(x,current=a),Delivery(a,'accepted','RETRACT'))
        self.assertRaises(ValueError,batch.take,y,current=b)

    def test_wrong_callback_and_reset(self):
        a,b = q(),q(1)
        batch = ReplyBatch([a,b],clock=lambda:2)
        x,y = batch.tickets
        self.assertRaises(ValueError,batch.receive,x,sent=b,answer='RETRY')
        other = ReplyBatch([a],clock=lambda:2)
        self.assertRaises(ValueError,other.receive,x,sent=a,answer='RETRY')
        batch.receive(x,sent=a,answer='RETRY')
        for wrong in (b,replace(a,episode='reset'),replace(a,slot='next'),replace(a,stage='report'),
                      replace(a,tick=241),replace(a,packet='b'*64),replace(a,deadline_ns=200),
                      replace(a,menu=('RETRY',))):
            self.assertRaises(ValueError,batch.take,x,current=wrong)
        self.assertEqual(batch.take(x,current=a).answer,'RETRY')
        self.assertRaises(ValueError,batch.receive,x,sent=a,answer='RETRY')

    def test_duplicate_and_malformed(self):
        for answer in ('RETRY ','',None,'FAILED',{'slot':'0','value':'RETRY'}):
            batch = ReplyBatch([q()],clock=lambda:0)
            x, = batch.tickets
            batch.receive(x,sent=q(),answer=answer)
            self.assertRaises(ValueError,batch.receive,x,sent=q(),answer='RETRY')
            self.assertEqual(batch.take(x,current=q()),Delivery(q(),'invalid',None))

    def test_one_cutoff_per_robot(self):
        a,b,c,d = q(),q(1,100),q(2),q(3)
        now = 98
        batch = ReplyBatch([a,b,c,d],clock=lambda:now)
        x,y,z,w = batch.tickets
        batch.receive(x,sent=a,answer='RETRY')
        now = 99
        batch.receive(y,sent=b,answer='RETRY')
        batch.receive(z,sent=c,answer='RETRACT')
        self.assertEqual(batch.take(x,current=a),Delivery(a,'late',None))
        self.assertEqual(batch.take(z,current=c),Delivery(c,'late',None))
        self.assertEqual(batch.take(w,current=d),Delivery(d,'missing',None))
        self.assertEqual(batch.take(y,current=b),Delivery(b,'accepted','RETRY'))
        self.assertRaises(ValueError,batch.receive,w,sent=d,answer='RETRY')

    def test_explicit_close_and_replay(self):
        a = q(0,None)
        def never():
            self.fail('no new clock for replay')
        batch = ReplyBatch([a],clock=never,replay=True)
        x, = batch.tickets
        self.assertRaises(LookupError,batch.take,x,current=a)
        self.assertEqual(batch.take(x,current=a,close=True),Delivery(a,'missing',None))
        self.assertRaises(ValueError,batch.receive,x,sent=a,answer='RETRY')

    def test_clock_failure_closes_every_slot(self):
        batch = ReplyBatch([q(),q(1)],clock=iter((10,11,9,12)).__next__)
        x,y = batch.tickets
        batch.receive(x,sent=q(),answer='RETRY')
        self.assertRaises(ValueError,batch.receive,y,sent=q(1),answer='RETRY')
        self.assertRaises(ValueError,batch.take,x,current=q())

    def test_invalid_plan(self):
        for group in ([],[q(),q()],[q(),replace(q(),episode='new')],[q(),replace(q(),slot='other')],
                      [q(0,None)],[q(),q(1,None)]):
            self.assertRaises(ValueError,ReplyBatch,group,clock=lambda:1)
        self.assertRaises(ValueError,ReplyBatch,[q()],replay=True)
        self.assertRaises(ValueError,ReplyBatch,[q()],clock=lambda:99)
        for field,bad in [('tick',True),('episode',''),('packet',''),('menu',('x','x')),('deadline_ns',False)]:
            self.assertRaises(ValueError,replace,q(),**{field:bad})

    def test_concurrent_callbacks(self):
        qs = [q(i) for i in range(32)]
        batch = ReplyBatch(qs,clock=lambda:7)
        def complete(i):
            batch.receive(batch.tickets[i],sent=qs[i],answer=qs[i].menu[i%2])
        with ThreadPoolExecutor(8) as workers:
            list(workers.map(complete,reversed(range(32))))
        for i,item in enumerate(qs):
            self.assertEqual(batch.take(batch.tickets[i],current=item),Delivery(item,'accepted',item.menu[i%2]))
