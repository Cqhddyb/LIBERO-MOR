import unittest
from clean_panel import inputs,report,smoke


class PanelTests(unittest.TestCase):
    def test_scope(self):
        plan,old,new=inputs()
        self.assertEqual(len(set(plan['new'])|set(plan['reused'])),20)
        self.assertEqual(set(old),{smoke.key(t) for t in smoke.jobs() if t.condition=='clean'})
        self.assertEqual([i for i,k,key in new],[i for i in (0,2,3,4) for _ in range(4)])
        self.assertEqual([k for i,k,key in new],[0,2,3,4]*4)
        with self.assertRaises(ValueError):report(plan,old,new,[])
        with self.assertRaises(ValueError):report(plan,old,new,list(old.values())*4)
