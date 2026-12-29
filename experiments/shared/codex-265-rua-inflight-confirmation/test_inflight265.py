from copy import deepcopy
import unittest

import run265 as run
from run265 import fx
import independent265 as other


def fixture():
    ref = dict(states=[run.key(0)['reset']]+[f'{n:064x}' for n in range(20)],
               joints=[f'{n:064x}' for n in range(21)],commands=other.digest(other.tape(20)),arm_delta_rad=[.001]*20)
    rows = []
    for writer,side,k in run.CASES:
        n = 20 if side=='outer' else 3+k+int(side=='after')
        tr = run.prefix(ref,n)
        rows.append(dict(writer=writer,side=side,position=k,host=fx.expected(writer,side,k),
                         witness=dict(ticks=n,commands=tr['commands']),prefix=run.sha(run.encode(tr))))
    return dict(plan=run.locked(),pilot=True,surfaces=[dict(key=run.key(0),native=ref,trials=rows)])


class Inflight(unittest.TestCase):
    def test_all_twelve_boundaries(self):
        check = fx.self_check()
        self.assertEqual(check['synthetic_cases'],50)
        self.assertEqual(check['digest'],'ea461a35394313cf4084bd5d284c13f35399df28f6916160bd40a069590119fa')
        self.assertEqual(other.tape(20),fx.commands().tobytes())
        self.assertEqual(run.locked(),other.PLAN)
        self.assertEqual(len(set(j['request'] for j in run.plan()[0]['starts'])),4)

    def test_unknown_is_not_zero(self):
        class Count(fx.CommandWindow):
            def status(self,ticket):
                data = super().status(ticket)
                if data['status']=='unknown':
                    data['executed'] = data['acknowledged']
                return data
        self.assertRaises(ValueError,fx.self_check,Count)

    def test_uncertain_grant_must_not_return(self):
        class GiveBack(fx.CommandWindow):
            @property
            def grants(self):
                records = super().grants
                for item in records:
                    item['returned'] = True
                return records
        self.assertRaises(ValueError,fx.self_check,GiveBack)

    def test_no_resume_on_uncertainty(self):
        class Reopen(fx.CommandWindow):
            def availability(self):
                data = super().availability()
                data['can_issue'] = True
                return data
        self.assertRaises(ValueError,fx.self_check,Reopen)

    def test_reject_out_of_plan(self):
        for case in [('caller','after',3),('direct','after',True),('direct','before',13),('skill','outer',1)]:
            self.assertRaises(ValueError,fx.expected,*case)
        self.assertRaises(ValueError,run.key,4)
        self.assertRaises(ValueError,run.key,False)

    def test_two_counts(self):
        part = fixture()
        self.assertEqual(run.check(part,True)['observed_ticks'],158)
        result = other.recount(part)
        for w in fx.WRITERS:
            z = result[w]
            self.assertEqual([z[k] for k in ('entered_middle','confirmed_middle','applied_middle')],[38,32,35])
            self.assertEqual(z['same_host_different_execution'],3)
        self.assertRaises(ValueError,run.check,part,False)

    def test_lost_or_reassigned_rows(self):
        for field,value in [('prefix','8'*64),('writer','skill'),('position',6),('side','after')]:
            part = fixture()
            part['surfaces'][0]['trials'][0][field] = value
            self.assertRaises(ValueError,run.check,part,True)
            self.assertRaises(ValueError,other.recount,part)
        part = fixture()
        part['surfaces'][0]['trials'].pop()
        self.assertRaises(ValueError,run.check,part,True)
        self.assertRaises(ValueError,other.recount,part)

    def test_false_certainty_and_same_trace(self):
        for key in ('receipt','witness','native','grant'):
            part = deepcopy(fixture())
            s = part['surfaces'][0]
            a,b = s['trials'][6:8]
            if key=='receipt':
                b['host']['receipt']['executed']=1
            elif key=='witness':
                b['witness']=a['witness']
            elif key=='native':
                s['native']['joints'][5]='e'*64
            else:
                b['host']['grants'][0]['returned']=True
            self.assertRaises(ValueError,run.check,part,True)
            self.assertRaises(ValueError,other.recount,part)


if __name__=='__main__':
    unittest.main()
