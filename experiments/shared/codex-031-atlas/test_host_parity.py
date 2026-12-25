import unittest
from host_parity import selection,report


class HostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=[dict(request_id=s.compile(i,'ap-br')[0]['request_id'],trace=r['trace'],end=r['end'],passed=True)
                  for s,i,r in selection()]
        cls.stack=dict(mujoco='3.4.0',robosuite='1.4.1',numpy='1.24.3',bddl='1.0.1',python='3.10.0',system='Linux')

    def test_strict(self):
        a,b,c,*tail=self.rows
        rows=[dict(a,trace='0'*64),dict(b,end='0'*64),dict(c,passed=False),*tail]
        self.assertEqual(report(rows,self.stack)['summary'],dict(starts=18,trace_match=17,end_match=17,
                         host_reset_pass=17,joint=15,exceptions=0,policy_runs=0))
        for bad in (rows[:-1],rows[::-1],[dict(a,path='private')]+rows[1:]):
            with self.assertRaises(ValueError):report(bad,self.stack)
