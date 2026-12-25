import unittest
from collections import Counter
from test_robot_witness import sample
import dual_census as c


class Coverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = c.schedule()

    def test_balanced_plan(self):
        stack,old,fresh,all_jobs = self.plan
        self.assertEqual(len(all_jobs),360)
        self.assertEqual(Counter(c.bank.SCENES[j['scene']].arena for j,g in fresh),dict.fromkeys(c.bank.ARENAS,80))
        self.assertFalse({c.w.identity(*p) for p in fresh} & {r['key'] for r in old['rows']})

    def test_immutable_reuse(self):
        _,old,fresh,all_jobs = self.plan
        rows=[]
        for job,goal in fresh:
            body=sample(goal)
            body['events'][1]=[10,None,None]
            rows.append(dict(key=c.w.identity(job,goal),physical=body,replay=c.sha(c.encode(body))))
        doc=c.report(rows,self.plan)
        self.assertEqual(doc['summary']['first_missing_check']['both_lifted'],320)
        self.assertEqual(doc['summary']['total']['witnessed'],38)
        self.assertEqual(doc['summary']['semantic_denominator'],180)
        with self.assertRaises(ValueError): c.report([old['rows'][0]]+rows[1:],self.plan)
        with self.assertRaises(ValueError): c.report(rows[:-1],self.plan)


if __name__ == '__main__': unittest.main()
