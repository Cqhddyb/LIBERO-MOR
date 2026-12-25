import unittest
import numpy as np
import calibrated_views as capture
import vla_diag_atlas_rgbd as sensor


def scene():
    K=np.array([[100.,0.,127.5],[0.,100.,127.5],[0.,0.,1.]])
    return dict(color=np.indices((256,256,3))[0].astype('uint8'),depth=np.ones((256,256),'float32')*2,
                K=K,T=np.eye(4),eef_xyzw=np.array([0.,0,0,0,0,0,1.]),fingers=np.zeros(2))


class PublicView(unittest.TestCase):
    def test_optical(self):
        v=scene()
        v['T'][:3,:3]=np.diag([1,-1,-1])
        v['T'][:3,3]=[.3,-.2,2.9]
        points=sensor.cloud(v)
        np.testing.assert_allclose(points[127,128],[.31,-.19,.9])
        self.assertLess(sensor.measure(v)['roundtrip_px'],1e-8)

    def test_no_segmentation_or_invalid_calibration(self):
        v=scene();v['mask']=np.zeros((256,256))
        with self.assertRaises(ValueError): sensor.cloud(v)
        for key,idx,val in [('T',(0,0),-1.),('K',(0,1),5.),('depth',(2,3),float('nan')),('depth',(4,2),0.)]:
            v=scene();v[key][idx]=val
            with self.assertRaises(ValueError): sensor.measure(v)

    def test_incomplete(self):
        with self.assertRaises(ValueError): capture.report([])


if __name__=='__main__':unittest.main()
