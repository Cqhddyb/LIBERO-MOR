from copy import deepcopy
import unittest

import render211 as run
from render211 import c,old


def example(i):
    if not i:
        return old.rejection()
    meta,job,_,_,motion = old.sources()[i]
    frames = []
    for tick in c.TICKS:
        state = job['initial'] if tick==0 else motion['events']['truth'][tick-1]
        frames.append(dict(tick=tick,alpha=2. if state=='1' else -1.,truth=state,
                           views={cam:dict(pixels=0,rgb=['0'*64]*3) for cam in c.lamp.CAMERAS}))
    if i<3:
        frames[0] = old.rejection()['frames'][0]
    return dict(source=meta,replay=meta['motion'],frames=frames)


class Flags(unittest.TestCase):
    def test_roster(self):
        self.assertEqual(c.locked(),run.PLAN)
        self.assertEqual(c.plan()['pilot']+c.plan()['rest'],list(range(1,12)))
        self.assertRaises(ValueError,c.check,0,example(0),bytes(3538944))
        self.assertRaises(ValueError,old.check,0,example(0))
        c.check(0,example(0))

    def test_flag_does_not_imply_rgb_or_truth(self):
        rows = [example(i) for i in range(12)]
        rows[2]['frames'][2]['alpha'] = 2.
        doc = c.report(rows)
        self.assertEqual(doc['flag_vs_on_mismatch'],[[2,560]])
        self.assertEqual(doc['all_views']['positive']['changed'],0)
        self.assertEqual(doc['all_views']['all']['n'],72)
        self.assertEqual(doc['by_prefix']['all']['n'],48)
        self.assertLess(doc['distinct_camera_rgb'],48)
        self.assertRaises(ValueError,c.report,rows[:-1])

    def test_values(self):
        row = example(1)
        for v in (-1.,0.,1.,2.):
            row['frames'][1]['alpha'] = v
            c.check(1,row)
        for v in (True,0,.5,-2.,3.,float('inf'),float('nan')):
            row['frames'][1]['alpha'] = v
            self.assertRaises(ValueError,c.check,1,row)

    def test_changed_shared_evidence(self):
        rows = [example(i) for i in range(3)]
        self.assertEqual(c.report(rows,True)['by_prefix']['all']['n'],12)
        for j in (0,1):
            changed = deepcopy(rows)
            changed[2]['frames'][j]['alpha'] = 0.
            self.assertRaises(ValueError,c.report,changed,True)
        rows[0]['frames'][0]['alpha'] = 0.
        self.assertRaises(ValueError,c.check,0,rows[0])

    def test_wrong_image_and_changed_tape(self):
        r = example(1)
        self.assertRaises(ValueError,c.check,1,r,bytes(3538944))
        r['replay'] = '0'*64
        self.assertRaises(ValueError,c.check,1,r)
