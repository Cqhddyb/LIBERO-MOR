from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_contact_decision as q


def cases():
    rows = [dict(pair='x',side=side,condition=cond,observation=dict(packets=[side,(side,cond)]))
            for cond in q.CONDITIONS for side in range(2)]
    actions = {((s,c),v,m):((c=='stall')==(m=='true_retry')) for s in range(2) for c in q.CONDITIONS
               for v in q.VIEWS for m in q.MAPS}
    return rows, actions


def score(rows,actions):
    return q.compare(rows,actions,lambda items,flags:sum(flags))


class TestMapping(unittest.TestCase):
    def test_no_condition_labels(self):
        def text(v,x):
            return q.prompt('push',v,q.MAPS[0],x)
        self.assertEqual(text('rgb',12345),text('rgb',2))
        self.assertEqual(text('rgb_dx',12345),text('rgb_dx',-12345))
        self.assertIn('12.345 mm',text('rgb_dx',12345))
        self.assertNotIn('12.345 mm',text('rgb',12345))
        for m in q.MAPS:
            for line in q.prompt('push','rgb',m,0).splitlines():
                if line.startswith('{'):
                    self.assertEqual(q.decode(q.json.loads(line.split(' = ')[0])['feedback'],m),'TAKE OVER' in line)

    def test_constant_code_is_not_skill(self):
        rows,d = cases()
        for k in d:
            if k[1]=='rgb':
                d[k] = True
        a = score(rows,d)
        self.assertEqual(a['views']['rgb']['fixed_true'],4)
        self.assertEqual(a['views']['rgb_dx']['robust_selective'],2)
        self.assertEqual(a['robust_overlap']['only_rgb_dx'],4)
        self.assertEqual(a,score(rows[::-1],dict(reversed(list(d.items())))))

    def test_constant_action_not_selective(self):
        rows,d = cases()
        a = score(rows,{k:k[2]=='true_retry' for k in d})['views']['rgb_dx']
        self.assertEqual([a[k] for k in ('robust_selective','fixed_true','stable_wrong','robust_correct')],[0,0,2,2])

    def test_fail_closed(self):
        rows,d = cases()
        with self.assertRaises(ValueError):
            score(rows+[rows[0]],d)
        with self.assertRaises(ValueError):
            score(rows[:-1],d)
        k = next(iter(d))
        d[k] = 1
        with self.assertRaises(ValueError):
            score(rows,d)
        del d[k]
        with self.assertRaises(ValueError):
            score(rows,d)


if __name__=='__main__':
    unittest.main()
