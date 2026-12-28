import unittest
import run234 as exp


class Roster(unittest.TestCase):
    def test_partition(self):
        ids = [i for part in range(5) for i in exp.ids(part)]
        self.assertEqual(sorted(ids), list(range(330)))
        self.assertEqual(len({exp.ticket(i)['key'] for i in ids}),330)
        self.assertEqual({exp.bank.SCENES[exp.job(i)['scene']].arena for i in exp.ids(0)},set(exp.bank.ARENAS))
        self.assertEqual(ids[8:],sorted(ids[8:]))
        for a,b in zip(ids[::2],ids[1::2]):
            self.assertEqual(a+1,b)
            self.assertEqual(exp.job(a)['start'],exp.job(b)['start'])

    def test_reject_wrong_evidence(self):
        i = exp.ids(0)[0]
        with self.assertRaises(ValueError):
            exp.verify_part(0,[])
        with self.assertRaises(ValueError):
            exp.inspect(i,dict(ticket=exp.ticket(i),trace='0'*64,end='0'*64,physical={},replay='0'*64))
        with self.assertRaises(ValueError):
            exp.ticket(-1)

    def test_criterion(self):
        yes = dict(commands='1'*64,states='2'*64,process='3'*64, events=[[3,5,8],[4,8,9]],
                   window=['3'*10,'0'*10,'0'*10,'3'*10],contact=False,strict=True,strict20=None,
                   tolerant=True,other_run3=False)
        metric = lambda d:exp.w.score('ap-br',d)['witnessed']
        self.assertEqual(metric(yes),1)
        self.assertEqual(metric(dict(yes,events=[[3,5,None],[4,8,9]])),0)
        self.assertEqual(metric(dict(yes,window=['3'*10,'0'*10,'0'*10,'3'*9+'1'])),0)
        self.assertEqual(metric(dict(yes,contact=True,strict=False)),0)
        self.assertEqual(metric(dict(yes,window=['3'*10,'1'*10,'0'*10,'3'*10])),0)
