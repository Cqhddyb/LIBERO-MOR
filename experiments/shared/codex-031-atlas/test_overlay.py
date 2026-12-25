import io
from pathlib import Path
import tempfile
import unittest

import stage_overlay as stage


class OverlayTests(unittest.TestCase):
    def test_roles(self):
        rt = stage.rt
        with stage.overlay():
            for name in [stage.SIM+'robosuite/models/assets/base.xml',stage.SIM+'robosuite/models/assets/robots/panda/robot.xml',
                         stage.SIM+'numpy/array.py',stage.SIM+'numba/core/utils.py',
                         stage.SIM+'cv2/core.so',stage.SIM+'skimage/__init__.py',
                         stage.DIST+'lerobot/processor/base.py',stage.DIST+'num2words/__init__.py',stage.DIST+'docopt.py',rt.ASSETS+stage.SCENE[0]]:
                self.assertEqual([g for g in stage.GROUPS if rt.permitted(g,name)],[stage.owner(name)])
            for name in [stage.SIM+'robosuite/models/assets/robots/other/base.xml',stage.SIM+'numba/tests/a.py',
                         stage.DIST+'torch/a.so',rt.ASSETS+'scenes/kitchen/foo.xml',rt.ASSETS+'scenes/a.bddl',
                         'py/lib/'+'.ssh/id_rsa',stage.SIM+'n/../../x']:
                self.assertFalse(any(rt.permitted(g,name) for g in stage.GROUPS))
        self.assertIn('policy',rt.ROOTS)

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp,stage.overlay():
            root=Path(tmp)
            f=root/stage.SIM/'numpy/one'
            f.parent.mkdir(parents=True)
            f.write_bytes(b'abcd')
            buf=io.BytesIO()
            result=stage.rt.package(root,'math',buf)
            buf.seek(0)
            self.assertEqual(result,stage.rt.receive(root/'dest','math',buf))
            buf.seek(0)
            with self.assertRaises(ValueError):stage.rt.receive(root/'mix','vision',buf)
