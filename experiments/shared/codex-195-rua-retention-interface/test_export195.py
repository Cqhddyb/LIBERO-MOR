from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import export195 as bridge
from export195 import api


class PortableAcceptance(unittest.TestCase):
    def test_fresh_python_no_site_packages(self):
        with TemporaryDirectory() as temp:
            target = Path(temp)/'evidence'
            d = bridge.check(target)
            self.assertEqual(api.digest(d),'928b0ba68e2552624a15ea3a60e163190f1e7f06fd101a4a134fd329f1971c4d')
            pin = '2b239503a2205c7fbc18e92492a90209c584363347728365f6cd7dd711ab2f7f'
            cmd = [sys.executable,'-I','-S','-B',str(Path(api.__file__).resolve())]
            self.assertEqual(subprocess.check_output([*cmd,'freeze',str(target)],cwd=temp).decode().strip(),pin)
            output = subprocess.check_output([*cmd,'score',str(target),'--pin',pin],cwd=temp)
            import json
            self.assertEqual(json.loads(output),d['score'])
            self.assertEqual(d['score']['by_order']['all']['lost'],10)
            self.assertEqual(d['score']['paired_strict']['neither'],11)
