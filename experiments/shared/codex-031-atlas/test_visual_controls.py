import copy
import io
import unittest
from pathlib import Path

import numpy as np

import visual_controls as v
import vla_diag_atlas_table_tool as tool


class TestTool(unittest.TestCase):
    def test_camera_lock(self):
        inputs=v.load_receipt()
        self.assertEqual(len(inputs),5)
        self.assertEqual(len({v.key(v.pc.request(*p)) for p in v.pc.PLAN}),20)
        with self.assertRaisesRegex(ValueError,'must supply targets'):
            v.pc.run_one(None,1,make_key=v.key)
        with self.assertRaisesRegex(ValueError,'no oracle'):
            v.targets({'missing':'basket'},'ap')

    def test_incomplete_and_missing(self):
        rows=[dict(init=i,goal=g,key=v.key(v.pc.request(i,g)),missing='no_plane') for i,g in v.pc.PLAN]
        est=[dict(init=i,frame_pin=v.sha(v.encode(e['views'])),prediction_pin='1'*64,missing='no_plane')
             for i,e in enumerate(v.load_receipt())]
        doc=v.report(est,rows)
        self.assertEqual(doc['summary']['other_starts']['unavailable'],16)
        self.assertIsNone(doc['summary']['all']['strict_rate'])
        for bad in (rows[:18],rows[::-1],rows[:-1]+[rows[2]]):
            with self.assertRaises(ValueError):v.report(est,bad)

    def test_sensor_only(self):
        bad=io.BytesIO()
        np.savez(bad,target=np.zeros(3))
        with self.assertRaisesRegex(ValueError,'sensor'):tool.decode(bad.getvalue())

    def test_shift_and_swap(self):
        # Orthographic-like point grid with synthetic connected components.
        yy,xx=np.indices((256,256)); pts=np.stack([xx*.002,yy*.002,0*xx+.8],axis=2)
        rgb=np.zeros((256,256,3),np.uint8)
        def run(offset):
            view=pts.copy()
            view[50:70,40+offset:80+offset,2]+=.021
            rgb[50:70,40+offset:80+offset]=[190,145,70]
            return list(tool.candidates({'color':rgb},view,.8,(.003,.04),((.055,.105),(.026,.062)),120))[0]
        a,b=run(0),run(50)
        self.assertAlmostEqual(b[0][0]-a[0][0],.1)
        self.assertGreater(a[1],6)
        with self.assertRaises(tool.DetectionError):tool.unique([a,b],'ambiguous')

    def test_forced_selection(self):
        p={'locations':dict(chocolate_pudding=[.1,.2],cream_cheese=[.2,.3],plate=[-.2,-.1],
                            basket=[-.2,.1],plane=.8,orientation=[0.,1.,0.,0.])}
        a,b,c=[v.targets(p,g) for g in ['ap','ar','bp']]
        self.assertEqual(a[:7],b[:7]);self.assertNotEqual(a[7],b[7]);self.assertNotEqual(a[0],c[0])
        pois=copy.deepcopy(p);pois['locations']['target']=[0.,0.]
        with self.assertRaises(ValueError): v.validate(pois)


if __name__=='__main__':unittest.main()
