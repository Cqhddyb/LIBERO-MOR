import unittest
from copy import deepcopy

import layouts_agent as panel


class Layouts(unittest.TestCase):
    def test_disjoint(self):
        prior = panel.development()
        self.assertEqual(len({r['key'] for r in prior['rows']} | {c.key for c in panel.PLAN}), 40)
        self.assertEqual([c.init for c in panel.PLAN[::8]], [0,2,3,4])
        for i in range(0,32,8):
            rows = panel.PLAN[i:i+8]
            expected = ['ar','ar','ap','ap','bp','bp','br','br'] if rows[0].init == 3 else [
                'ap','ap','ar','ar','br','br','bp','bp']
            self.assertEqual([c.goal for c in rows], expected)
            self.assertEqual([c.fault for c in rows], [False,True]*4)

    def test_recount(self):
        prior = panel.development()
        table = panel.breakdown(prior['rows'])
        self.assertEqual(table['1']['scores'],prior['summary']['groups']['all'])
        self.assertEqual(table['1']['fault'],{'INVALID':2,'RETRACT':2})
        with self.assertRaisesRegex(ValueError,'incomplete'):
            panel.report(prior['rows'],panel.HERE/'worker_check.json')
        wrong = deepcopy(prior['rows'])
        wrong[1]['online']['decisions'][0]['reused'] = False
        with self.assertRaisesRegex(ValueError,'cache'):
            panel.live.report(wrong,panel.HERE/'worker_check.json')


if __name__ == '__main__': unittest.main()
