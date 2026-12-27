"""Synthetic occlusion and protocol regression checks; no sensor request is sent."""
import unittest
from unittest.mock import patch
import numpy as np
import skills130 as s

try:
    import vla_diag_atlas_stereo_tool as tool
except ModuleNotFoundError as exc:
    if exc.name != 'cv2':
        raise
    tool = None


class Protocol(unittest.TestCase):
    def test_roster(self):
        self.assertEqual(s.sha(s.encode(s.locked())), '73d95774cf11f37e06aa21f8d3db2fa4a90886d680efaf5c69f8708308423da0')
        self.assertTrue(set(s.SPLITS['dev']).isdisjoint(s.SPLITS['transfer']))

    def test_partial(self):
        with self.assertRaises(ValueError):
            s.report('transfer',[],[])

    def test_no_control_for_missing(self):
        e = dict(init=0, inputs=s.sha(s.encode(s.proof()['estimates'][0]['views'])), tool_ns=22,
                 missing='brown_box', prediction=s.sha(s.encode(dict(missing='brown_box'))))
        rows = [dict(init=i,goal=g,key=s.key(s.trial(i,g)),missing=e['missing']) for i,g in s.pc.PLAN[:4]]
        d = s.report('dev',[e],rows)['summary']
        self.assertEqual((d['registered'],d['unavailable'],d['cpu_replays'],d['strict_rate']), (4,4,0,None))
        rows[0]['physical'] = {}
        with self.assertRaises(ValueError):
            s.report('dev',[e],rows)


@unittest.skipIf(tool is None,'requires OpenCV')
class Fusion(unittest.TestCase):
    def setUp(self):
        self.a = (np.array([.05,0]),np.array([.13,.022]),17.,.034)
        self.b = (np.array([.1,.014]),np.array([.13,.044]),20.,.033)

    def fuse(self,rows):
        return tool.fuse(rows,[{},{}],.4,1,'brown_box')

    def test_complementary_crops(self):
        for rows in ([[self.a],[self.b]],[[self.b],[self.a]]):
            self.assertTrue(np.allclose(self.fuse(rows),[.09,.022]))

    def test_ambiguous(self):
        for rows in ([[self.a,self.a],[]], [[],[self.b]], [[self.a],[self.b,self.b]]):
            with self.assertRaises(tool.DetectionError):
                self.fuse(rows)

    def test_only_correct_blocked_side(self):
        with patch.object(tool,'occluded',side_effect=lambda v,p:p[1] < 0):
            self.assertTrue(np.allclose(self.fuse([[self.a],[]]),[.09,0.]))
        with patch.object(tool,'occluded',return_value=False):
            self.assertTrue(np.allclose(self.fuse([[self.a],[]]),[.09,.011]))


if __name__ == '__main__':
    unittest.main()
