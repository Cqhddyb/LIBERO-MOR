import io
import unittest

import numpy as np

import actions255 as actions
import design255 as d
import independent255 as other
from design255 import audit as a


class Coverage(unittest.TestCase):
    def test_no_draw_is_not_zero_task_success(self):
        x = a.measure(12, 5, 8, [], {'grasp':1})
        self.assertEqual(x['decisions'], 3)
        self.assertEqual(x['exact_ticks'], 0)
        self.assertEqual(x['events']['grasp']['any_label'], 0)

    def test_future_label_not_exact(self):
        x = a.measure(12, 5, 8, [0,3], {'grasp':6})
        self.assertEqual(x['events']['grasp'], dict(onset=5,exact=0,prefix_other=1,distant=1,any_label=1))
        self.assertEqual(a.measure(12,5,8,[0],{'x':6},supervised=5)['events']['x']['any_label'], 0)

    def test_short_last_decision_and_padding(self):
        x = a.measure(12, 5, 8, [5,10], {'x':11})
        self.assertEqual((x['exact_ticks'],x['prefix_slots'],x['supervised_slots']), (7,7,9))
        self.assertEqual(x['events']['x'], dict(onset=10,exact=1,prefix_other=0,distant=1,any_label=1))

    def test_alignment_is_in_draw_order(self):
        self.assertEqual(a.align(12, 5, [7,1,5,3]), [0,10,5,3])
        self.assertEqual(a.align(12, 5, [0,10,5,3]), [0,10,5,3])
        with self.assertRaises(ValueError):
            a.align(12,5,[0,1])

    def test_invalid_schedule(self):
        for offsets in ([0,0],[False,1],[12],[-1],[1.2]):
            with self.assertRaises(ValueError):
                a.measure(12,5,8,offsets, {})
        for limit in [0,9,True,3]:
            with self.assertRaises(ValueError):
                a.measure(12,5,8,[2],{},supervised=limit)
        with self.assertRaises(ValueError):
            a.measure(12,5,8,[2],{'x':12})

    def test_no_incomplete_or_duplicate_roster(self):
        row = dict(id='s',length=12,chunk=8,execute=5,offsets=[0],events={},supervised=5)
        self.assertIsNone(a.report([row],pin=a.digest([row]))['all_events'])
        for rows in ([],[row,row],[row,dict(row,id='b',events={'x':3})]):
            with self.assertRaises(ValueError):
                a.report(rows,pin=a.digest(rows))
        with self.assertRaises(ValueError):
            a.report([row],pin=a.digest([row,row]))

    def test_actual_switch_times_fail_closed(self):
        arr = np.zeros((235,7),dtype='<f8')
        arr[:,6] = -1.
        arr[65:187,6] = 1.
        def payload():
            buf = io.BytesIO()
            np.save(buf,arr,allow_pickle=False)
            return buf.getvalue()
        self.assertEqual(actions.action_check(payload()), [65,187])
        for idx,val in [((65,6),-1.), ((0,2),float('nan')), ((50,0),1.01)]:
            old = arr[idx]
            arr[idx] = val
            with self.assertRaises(ValueError):
                actions.action_check(payload())
            arr[idx] = old

    def test_two_readers(self):
        record = d.read(d.HERE/'design.json')
        self.assertEqual(d.recount(d.read(d.HERE/'commands.json')),record)
        self.assertEqual(other.verify(record),d.digest(record))
        record['arms'][0]['observed']['events']['close']['exact'] += 1
        with self.assertRaises(ValueError):
            other.verify(record)
