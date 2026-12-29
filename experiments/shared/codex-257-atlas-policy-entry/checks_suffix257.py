"""Read-only tests. Use the original 236 pilot directory as the single argument."""
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import suffix257 as s
from suffix257 import pilot as p

EXPECTED = '4fa1aa361b8abb433f58e925b04ae933b17c8c30f2654de4aaf52060d44daa53'
TICKETS = '5e72f4c7c7e470f56c934f77168db0e1c2abb00fb80ce36e9ea3e053c69ff093'


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = p.cam.locked(KIT)
        cls.first = p.read(p.HERE/'pair-b.json')
        cls.suffix = s.assignment(cls.panel)

    def test_scope(self):
        self.assertEqual(p.pin(self.suffix),EXPECTED)
        self.assertEqual(p.pin(self.suffix['tickets']),TICKETS)
        self.assertEqual([a['slot'] for a in self.suffix['tickets']],list(range(2,12)))
        self.assertEqual(p.paired(self.panel,self.first)['ledger'],s.PAIR)
        self.assertNotEqual(s.PRIOR,EXPECTED)
        for i in (None,False,True,0,1,12,-1,2.,'2'):
            with self.assertRaises(ValueError):
                p.job(self.panel,i,only_suffix=True)
        for i in range(2,12):
            with self.assertRaises(ValueError):
                p.job(self.panel,i)

    def test_other_directions_cannot_be_substituted(self):
        for bad in (self.first,self.first*5,[],self.first[::-1]*5):
            with self.assertRaises(ValueError):
                s.recount(self.panel,bad)
        with self.assertRaises(ValueError):
            s.assignment(dict(reversed(list(self.panel.items()))))

    def test_prior_evidence(self):
        wrong = deepcopy(self.first)
        wrong[0]['transport']['packets'].reverse()
        self.assertNotEqual(p.pin(wrong),s.PAIR)
        with patch.object(s,'read',return_value=wrong), self.assertRaises(ValueError):
            s.assignment(self.panel)

    def test_unpaired_cameras(self):
        bad = deepcopy(self.panel)
        row = list(bad.values())[5]
        row['expected']['rgb'] = dict(row['expected']['rgb'],agentview='0'*64)
        with self.assertRaisesRegex(ValueError,'different start'):
            s.assignment(bad)

    def test_low_uses_real_scene(self):
        for i in range(8,12):
            r,t,k = p.job(self.panel,i,only_suffix=True)
            self.assertIs(type(t),p.LowTrial)
            self.assertEqual(t.scene_id,r['task']['scene_id'])
            self.assertNotEqual(t.scene_id,t.recorder_scene_id)
            self.assertEqual(t.key(**p.IDENTITY,budget=560),k['key'])

    def test_no_implicit_replay_or_run(self):
        with patch.dict(p.os.environ,{'CUDA_VISIBLE_DEVICES':''},clear=True), \
                patch.object(p,'read',side_effect=AssertionError('must reject before opening')):
            with self.assertRaisesRegex(ValueError,'outside this release'):
                p.playback(KIT,KIT,self.panel,0,only_suffix=True)
        with patch.object(p.worker,'release') as guard, patch.object(p.cam,'exclusive_device') as acquire:
            a = SimpleNamespace(release=EXPECTED,out=Path('not-used'))
            with self.assertRaisesRegex(ValueError,'deployment'):
                p.measured(a,self.panel,self.suffix,only_suffix=False,verify=p.paired)
            guard.assert_called_once()
            acquire.assert_not_called()
        self.assertFalse({'torch','libero','robosuite','mujoco'} & set(sys.modules))


if __name__ == '__main__':
    KIT = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
