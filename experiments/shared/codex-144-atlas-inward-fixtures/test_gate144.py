from copy import deepcopy
import unittest

import gate144 as t


def example(i):
    """Deliberately synthetic geometry for the nested admission tests only."""
    s,actions = t.panels()[i]
    proof = deepcopy(t.original()['rows'][i])
    for rows in (proof['cpu']['handover'],proof['gpu']):
        for row,request in zip(rows,t.g.requests(actions),strict=True):
            row['geometry'] = dict(axes=[[0.,float(s.side),0.]]*3,contacts=[])
            row['state'].update(fixtures='e'*64,request_id=s.compile(request)[0]['request_id'])
            if 'view' in row:
                row['handles'] = [3]*3
                row['view']['pixels'] = [4,4,4,5]
    return proof


class InwardTest(unittest.TestCase):
    def test_measured_panel(self):
        doc = t.verify(t.HERE/'admission.json')
        self.assertEqual(t.sha(t.encode(doc)),'de42177b79e21fece8fbcb24f002748d1b8f9838dbbcf4cb33213b527678ffac')
        self.assertEqual(doc['groups'],list(range(12)))
        self.assertEqual(doc['groups'],doc['common'])
        self.assertTrue(all(r['same_q0'] for r in doc['pairs']))
        self.assertTrue(all(set(r['cpu']['passive']['truth'])=={'0'} for r in doc['rows']))
        handles = [r['handle'] for r in doc['pairs']]
        self.assertEqual((min(handles),max(handles)),(142,222))
        for op,n in [('open',6),('close',1)]:
            self.assertEqual(doc['visibility'][op],dict(before=6-n,gained=n,lost=0,now_observed=6,handles=6,n=6,unknown=0))

    def test_identity(self):
        self.assertEqual(t.sha(t.encode(t.locked())),'2f61071baa9576dbfa5011c14e0755d440ed51a36c2d4e207c574f798f773503')
        self.assertEqual(t.original()['groups'],[1,2,6,9,10])
        for start,pair in t.panels():
            for act in t.g.requests(pair):
                prev,old = start.source.compile(act)
                new,text = start.compile(act)
                self.assertEqual(new['seed'],prev['seed'])
                self.assertNotEqual(new['start_id'],prev['start_id'])
                self.assertEqual(old.replace(t.OLD,start.yaw),text)
                self.assertEqual(start.side,1 if start.layout%2 else -1)

    def test_two_layers(self):
        rows = [example(i) for i in range(12)]
        for k in rows[0]['gpu']:
            k['handles'][0] = 0
        for k in rows[1]['gpu']+rows[1]['cpu']['handover']:
            k['geometry']['contacts'] = ['cabinet-stove']
        rows[2]['gpu'][1]['handles'][1] = 0
        doc = t.report(rows)
        self.assertEqual(doc['common'],list(range(12)))
        self.assertEqual(doc['groups'],list(range(3,12)))
        self.assertEqual(doc['rejected'],{'0':['invisible_handle'],'1':['initial_contact'],'2':['handle_mismatch']})
        self.assertEqual(doc['visibility']['open']['gained'],6)

    def test_missing_is_not_lost(self):
        p = example(1)
        p['cpu']['passive']['truth'] = '1'*560
        self.assertRaises(ValueError,t.compare,1,p)
        p['gpu'] = None
        row = t.compare(1,p)
        self.assertIsNone(row['current'])
        self.assertEqual(t.visibility([row]),dict(n=1,unknown=1,before=1,now_observed=0,gained=0,lost=0,handles=0))

    def test_reject_other_configuration(self):
        p = example(0)
        p['gpu'][2]['geometry']['axes'][2][1] *= -1
        self.assertRaises(ValueError,t.compare,0,p)
        q = example(0)
        q['gpu'][2]['handles'][0] = 5
        self.assertRaises(ValueError,t.compare,0,q)
        self.assertRaises(ValueError,t.compare,5,example(2))
        self.assertRaises(ValueError,t.report,[example(0)])

    def test_forward_and_reverse_losses_visible(self):
        pairs = [dict(previous=a,current=b,handle=b) for a,b in [(0,2),(1,0),(2,1),(0,0)]]
        self.assertEqual(t.visibility(pairs),dict(n=4,unknown=0,before=2,now_observed=2,gained=1,lost=1,handles=2))


if __name__=='__main__':
    unittest.main()
