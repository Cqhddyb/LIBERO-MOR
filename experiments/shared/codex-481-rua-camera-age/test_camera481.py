import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import camera481 as c
from vla_diag_rua_camera_age import Stamp, Frame, TickCache, require


class CameraChecks(unittest.TestCase):
    def test_episode_and_camera(self):
        mark = Stamp('run', 'front', 146)
        for bad in (Stamp('other','front',146), Stamp('run','wrist',146), Stamp('run','front',125)):
            with self.assertRaises(ValueError):
                require(mark, bad, 'a'*64, 'a'*64)
        for bad in (True, -1, 1.0, None):
            with self.assertRaises(ValueError):
                Stamp('run','front',bad)

    def test_identical_pixels_are_not_identical_exposures(self):
        cache = TickCache('A')
        calls = []
        def capture(view):
            calls.append((view,cache.tick))
            return Frame(Stamp('A',view,cache.tick), b'same pixels')
        early = cache.get('front',125,capture)
        current = cache.get('front',146,capture)
        wrist = cache.get('wrist',146,capture)
        self.assertIs(cache.get('front',146,capture),current)
        self.assertEqual(current.digest,early.digest)
        self.assertNotEqual(current.stamp,early.stamp)
        self.assertNotEqual(current.stamp,wrist.stamp)
        self.assertEqual((len(calls),cache.reads,cache.hits),(3,3,1))
        require(current.stamp, current.stamp, current.digest, early.digest)
        with self.assertRaises(ValueError):
            cache.get('front',125,capture)

    def test_failed_acquisition_stays_failed(self):
        cache = TickCache('A')
        for i in range(2):
            with self.assertRaises(ValueError):
                cache.get('front',146,lambda v:Frame(Stamp('A',v,125),b'x'))
        self.assertEqual((cache.reads,cache.hits),(1,0))
        with self.assertRaises(ValueError):
            Frame(Stamp('A','front',1),bytearray(b'z'))

    def test_changed_content(self):
        stamp = Stamp('A','front',146)
        with self.assertRaises(ValueError):
            require(stamp,stamp,'0'*64,'1'*64)
        with self.assertRaises(ValueError):
            require(stamp,stamp,'xyz','xyz')

    def test_unprotected_fault_is_only_second_view(self):
        views = [k*64 for k in 'abc']
        job = dict(pair=2,positive=False,images=views,text='estimate',header='d'*64)
        stale = c.intervene(job)
        self.assertEqual(stale['images'],[views[0],views[0],views[2]])
        self.assertEqual(stale['text'],job['text'])
        c.audit_packet('A',views,views,(0,1,2))
        with self.assertRaisesRegex(ValueError,'wrong tick'):
            c.audit_packet('A',views,stale['images'],(0,0,2))
        with self.assertRaisesRegex(ValueError,'injected source'):
            c.audit_packet('A',views,stale['images'],(0,1,2))
        with self.assertRaises(ValueError):
            c.intervene(stale)

    def test_old_input_and_complete_new_grid(self):
        cfg,jobs,_,_ = c.controls()
        self.assertEqual(c.digest(cfg),c.FRESH)
        new = [c.intervene(j) for j in jobs]
        self.assertEqual(len({j['header'] for j in jobs+new}),128)
        self.assertEqual({(j['pair'],j['positive']) for j in new},
                         {(n,x) for n in range(32) for x in (True,False)})


if __name__ == '__main__':
    unittest.main()
