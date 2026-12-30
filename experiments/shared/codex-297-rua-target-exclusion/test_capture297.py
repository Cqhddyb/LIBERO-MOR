import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import capture297 as c
from plan297 import pair,plan,roster,pin,scene,subset,SIDES,group


def fake(j):
    return dict(key=j['key'],end=pin([j,0]),trace=pin([j,1]),settle=pin([j,2]),sensor=pin([j,3]),
                hits={n:16 for n in scene(j).objects},reads=1,advanced_us=0,
                sides={n:SIDES[(i+j['layout'])%2] for i,n in enumerate(pair(j))})


class TestCapture(unittest.TestCase):
    def test_design(self):
        self.assertEqual(plan()['order'],'05bf7a552bf4dcc84858157c9bb6f14578d85183ca9e4a8b31cc9fd32655f0d0')
        self.assertEqual(roster(),sum((subset(x) for x in ('pilot','train_rest','test_pilot','test_rest')),[]))
        self.assertTrue(all(group(a)!=group(b) for a,b in map(pair,subset('train'))))
        self.assertEqual(sum(group(a)!=group(b) for a,b in map(pair,subset('test'))),32)

    def test_faults(self):
        jobs = roster()
        rows = [fake(j) for j in jobs]
        c.check_set(jobs,rows)
        for k,v in [('sensor',rows[1]['sensor']),('reads',2),('advanced_us',1),('sides',rows[1]['sides']),
                    ('hits',dict(rows[0]['hits'],butter=11)),('key',rows[3]['key'])]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                bad = copy.deepcopy(rows)
                bad[0][k] = v
                c.check_set(jobs,bad)
        with self.assertRaises(ValueError):
            c.check_set(jobs,rows[:-1])


if __name__=='__main__':
    unittest.main()
