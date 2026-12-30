"""No live calls. Test the route join with a synthetic pair and the archived qualification."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read309 as r
from read309 import app,skill,worker,pin,sha,wire


class Host(unittest.TestCase):
    def test_batch(self):
        auth = r.order('dev')
        app.check_plan(auth['plan'],pin(auth['plan']))
        ids = auth['plan']['ids']
        self.assertEqual(list(range(16)),ids)
        self.assertEqual(sum(r.host309.batches(ids,4),[]),ids)
        self.assertEqual(list(r.host309.batches(ids[::2],4)),[[0,2,4,6],[8,10,12,14]])
        self.assertEqual(sum(r.host309.batches(list(range(16,600)),8),[]),list(range(16,600)))
        for bad in ([],[2,1],[1,1]):
            with self.assertRaises(ValueError):
                list(r.host309.batches(bad,4))

    def test_join(self):
        rows = app.v1.read(app.HERE/'selftest.json')['records']
        calls,events = [],[]
        # Interleave requests without giving the controller the position, branch or stage number.
        for j in (0,1):
            for row in rows[::-1]:
                decisions = row['receipt']['decisions']
                if j>=len(decisions):
                    continue
                d = decisions[j]
                text = skill.prompt(app.api.validate(row['registration']),d['field'])
                q = skill.key(text,d['rgb'])
                logits = {'true':[0.,1.],'false':[1.,0.],'INVALID':[1.,1.]}[d['value']]
                name = worker.choose(j,logits)
                c = dict(question=q,stage=j,action=name,prompt=sha(text.encode()),packet=pin([q,1]),
                         logits=logits,input_tokens=2,token_digest=pin(text),local_ns=1)
                calls.append(c)
                events.append(dict(index=row['index'],field=d['field'],question=q,packet=c['packet'],action=name,
                                   host=d['question'],original=d['packet'],reply=d['reply']))
        self.assertEqual(r.link(rows,events,calls)['calls'],7)
        for k,x in (('index',True),('original',''),('reply',''),('field','other'),('action','false')):
            bad = copy.deepcopy(events)
            bad[0][k]=x
            with self.assertRaises(ValueError):
                r.link(rows,bad,calls)
        for a,b in ((events,calls[::-1]),(events[:-1],calls[:-1]),(events[::-1],calls[::-1])):
            with self.assertRaises(ValueError):
                r.link(rows,a,b)
        calls[0]['local_ns']=10**18
        with self.assertRaises(ValueError):
            r.link(rows,events,calls)


if __name__=='__main__':
    unittest.main()
