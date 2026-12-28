from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
from vla_diag_rua_interleaved import check_interleaved, Frames, RoleFrames, Hybrid


class Hosts(unittest.TestCase):
    def test_matching_services(self):
        separate = check_interleaved(Frames,'separate')
        shared = check_interleaved(RoleFrames,'fanout')
        for report,c in ((separate,80),(shared,40)):
            self.assertEqual(report['totals'],dict(reads=160,captures=c,published=80,commands=92,returned=4,refusals=42))
            self.assertEqual(report['physical_trials'],0)
            self.assertEqual([s['slot'] for s in report['sessions']],list('ABCA'))
            for digest in ('images_sha256','actions_sha256'):
                self.assertEqual(len({s[digest] for s in report['sessions']}),4)
        for x,y in zip(separate['sessions'],shared['sessions'],strict=True):
            self.assertEqual(x,dict(y,captures=20))

    def wrong_cache(self,scope):
        previous = {}
        class Leaky(RoleFrames):
            count = 0
            def __init__(self,*a,**kw):
                super().__init__(*a,**kw)
                self.slot = scope[Leaky.count]
                Leaky.count += 1
            def read(self,t,c,r):
                correct = super().read(t,c,r)  # Even the correct number of expensive reads.
                return previous.setdefault((self.slot,t,c,r),correct).copy()
        return check_interleaved(Leaky,'fanout')

    def test_alias_between_live_hosts(self):
        with self.assertRaisesRegex(ValueError,'wrong pixels at session 2, tick 0, front/planner'):
            self.wrong_cache('XXXX')

    def test_slot_reuse_without_generation(self):
        with self.assertRaisesRegex(ValueError,'wrong pixels at session 3'):
            self.wrong_cache('ABCA')

    def test_laundered_lease(self):
        class Launder(Hybrid):
            def submit(self,actions,*,frame,lease=None):
                return super().submit(actions,frame=frame,lease=self._active)
        with self.assertRaisesRegex(ValueError,'foreign'):
            check_interleaved(RoleFrames,'fanout',Launder)

    def test_wrong_return(self):
        class Release(Hybrid):
            def release(self,lease,reason):
                super().release(self._active,reason)
        with self.assertRaisesRegex(ValueError,'foreign'):
            check_interleaved(RoleFrames,'fanout',Release)

    def test_zero_gripper_sign(self):
        class Zeros(Hybrid):
            def submit(self,actions,*,frame,lease=None):
                for row in actions:
                    if not row[-1]:
                        row[-1] = 0.0
                return super().submit(actions,frame=frame,lease=lease)
        with self.assertRaisesRegex(ValueError,'command drift'):
            check_interleaved(RoleFrames,'fanout',Zeros)

    def test_refusal_with_side_effect(self):
        class ReadAhead(Hybrid):
            def read(self,camera,*,frame,profile):
                if frame!=self.tick:
                    self._frames._capture(camera)
                return super().read(camera,frame=frame,profile=profile)
        with self.assertRaisesRegex(ValueError,'affected'):
            check_interleaved(RoleFrames,'fanout',ReadAhead)


if __name__=='__main__':
    unittest.main()
